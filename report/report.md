# RescueMesh — Final Technical Report

## 1. Executive Summary
<!-- BEGIN:exec_summary -->
- **Evaluation Scale**: `360` paired main simulation runs across `6` scenarios (`30` seeds each) comparing decentralized `RescueMesh` against a centralized FIFO `Baseline`.
- **Severe Critical Shortage (`S5_critical_shortage`)**: RescueMesh reduces mean response time on served incidents (`27.65` vs `52.85`, paired Wilcoxon `p = 1.86e-09`) via severity/utility bidding and preemption.
- **Where Centralized Baseline Wins**: Baseline achieves lower mean response time in `S1_low_load, S3_road_closures, S4_hospital_full, S6_unit_failure` (e.g. `S1_low_load`: `9.38` vs `16.90`, `p = 3.78e-06`), higher `Critical SLA` in `6/6` scenarios, and fewer `unserved_incidents` in `6/6` scenarios because it dispatches without a bidding round, ignores hospital capacity/specialty limits, and assumes 1 unit per incident without return-to-base trips.
- **Contract Net Tuning (`ROUND_LENGTH = 1`)**: Sweeping `ROUND_LENGTH` over `{1, 2, 3}` across `30` seeds reduces overall `unserved_incidents` (`18.36` vs `18.73`, `p = 7.99e-06`) and increases overall `critical_sla` (`0.205` vs `0.182`, `p = 0.00553`).
- **Robustness Under Message Loss (`drop=0.1, delay=1`)**: The `>= 80%` scene-arrival and hospital-delivery requirement is met in the lighter capacity-feasible setting (`tests/test_robustness.py`), whereas in capacity-saturated `S2_high_load` (`20` seeds), `at_hospital / created` drops from `0.347` (clean) to `0.234` while all model invariants remain satisfied.
<!-- END:exec_summary -->

## 2. Problem Statement
Urban emergency medical dispatch faces three coupled challenges: dynamic road congestion and sudden closures, scarce ambulance fleets facing spatially and temporally clustered incidents (bursts), and finite hospital bed capacity paired with clinical specialty requirements. Centralized dispatchers represent a single point of failure, typically assume static shortest paths, and often ignore hospital bed contention or specialty matching during dispatch. RescueMesh addresses this by coordinating incidents, ambulances, hospitals, and dynamic traffic purely through decentralized agent communication and local utility evaluation.

## 3. System Architecture
RescueMesh is organized into six decoupled layers:
- **Presentation (`ui/`)**: Streamlit + Plotly dashboard (`app.py`, `map_view.py`, `controls_view.py`, `log_view.py`, `explain_view.py`, `report_form.py`, `results_view.py`) reading exclusively from `model.snapshot()`, `model.messages()`, and `model.explanations()`.
- **Simulation (`simulation/`)**: `RescueModel` (`simulation/model.py`) is a lightweight custom discrete-step simulation engine inspired by AgentPy's model/agent lifecycle (requiring no external `agentpy` package). It advances simulation steps, runs `IncidentGenerator`, dispatches scheduled scenario events (`road_closure`, `ambulance_failure`, congestion shifts), exposes `active_incidents()`, and verifies conservation and state invariants via `check_invariants()`.
- **Agents (`agents/`)**: `IncidentAgent`, `AmbulanceAgent` (composed with `MotionMixin`), `HospitalAgent`, and `TrafficAgent`, all inheriting `BaseAgent` (`perceive -> reason -> decide -> act`).
- **Communication (`communication/`)**: FIPA-ACL `MessageBus` (`bus.py`) with strict runtime schema enforcement (`schemas.py`, `bus.strict = True`), local radius broadcast, stochastic packet loss (`drop_prob`), and delivery latency (`delay_steps`).
- **Planning (`planning/routing.py`)**: Real A* shortest-path planning using `networkx.astar_path` with Euclidean node-coordinate heuristic (`math.hypot`) on `CityGraph`, paired with event-triggered path replanning.
- **Persistence & API (`backend/`, `data/`)**: FastAPI server (`backend/main.py`) backed by SQLite (`backend/database.py` with `run_id` isolation and WAL mode), deterministic seed definitions (`data/seeds.json`), and CSV/HTML experiment outputs (`data/results/`).

## 4. Environment
- **Graph Topology (`environment/city_graph.py`)**: Connected grid graph (`CityGraph`) storing node coordinates, base travel times, dynamic edge weights, and closed-edge states (`close_edge`, `open_edge`, `set_weight`, `nodes_within`).
- **Incident Generation (`environment/incident_generator.py`)**: Deterministic seeded `IncidentGenerator` supporting configurable `incident_rate_per_step`, `severity_weights`, `max_victims`, and timed `bursts` via `spawn_step()`.
- **Traffic Dynamics (`agents/traffic_agent.py`)**: Continuously perturbs edge weights via sinusoidal and random-walk patterns and processes temporary road closures, prioritizing `UPDATE_ROAD` notifications to ambulances currently traversing or routed along affected edges (`on-route-first`).

## 5. Agents (PEAS)
| Agent | Performance Measure | Environment | Actuators | Sensors |
| --- | --- | --- | --- | --- |
| **IncidentAgent** | Response time, critical SLA, resolved ratio | Incident lifecycle, nearby ambulance availability | `CFP`, `ACCEPT_PROPOSAL`, `REJECT_PROPOSAL`, radius expansion | Incoming `PROPOSE`, `REFUSE`, `CONFIRM`, `CANCEL`, `FAILURE` |
| **AmbulanceAgent** | Fast scene arrival, safe victim delivery, low fuel/travel overhead | `CityGraph`, road updates, peer beacons, hospitals | `PROPOSE`, `REFUSE`, `CONFIRM`, `CANCEL`, `REQUEST_BED`, `ARRIVE_SCENE`, `ARRIVE_HOSPITAL`, `STATUS_BEACON`, `move()` | `CFP`, `ACCEPT_PROPOSAL`, `UPDATE_ROAD`, `AGREE_BED`, `REJECT_BED`, `COUNTER_OFFER` |
| **HospitalAgent** | Utilization balance, zero bed over-allocation, specialty fit | Bed pools (`free`, `reserved`, `occupied`), discharge schedule | `AGREE_BED`, `REJECT_BED`, `COUNTER_OFFER('critical_only')` | `REQUEST_BED`, ambulance arrival/discharge events |
| **TrafficAgent** | Faithful congestion & closure propagation | Road edges & active route telemetry | `set_weight()`, `close_edge()`, `open_edge()`, `UPDATE_ROAD` | Simulation clock, edge state, active ambulance routes |

## 6. Communication & Negotiation
- **FIPA-ACL Schema Compliance**: Every message passes `schemas.validate_message` when `bus.strict = True`. Communication log integrity is verified by `tools/log_report.py::check_cfp_outcomes(log)` (checking CFP resolution via `ACCEPT_PROPOSAL`/`CONFIRM` or re-announced `CFP`, plus zero orphan messages).
- **Contract Net Protocol & Conflict Resolution**:
  - `IncidentAgent` ranks received proposals using `award_score` (`communication/negotiation.py`) and enforces `ROUND_LENGTH = 1` (selected empirically via 30-seed sweep over `{1, 2, 3}`), `CONFIRM_TIMEOUT`, and `SILENCE_STEPS`.
  - `AmbulanceAgent` orders simultaneous `CFP`s by severity/urgency (`order_by_urgency`), computes expected utility (`ambulance_utility`), and handles conflicting simultaneous awards deterministically via `resolve_double_award` (picking the highest-urgency/highest-utility award and emitting `CANCEL` for competing awards).
- **Hospital Negotiation & Specialty Matching**: After picking up victims (`VICTIMS_PER_AMBULANCE`), `AmbulanceAgent` scores candidate hospitals (`hospital_score`) factoring travel ETA, occupancy congestion, and specialty alignment (e.g., `cardiac`, `trauma`, `burn`, `general`), falling back to alternate hospitals on `REJECT_BED` or `COUNTER_OFFER`.

## 7. Adaptability & Robustness
- **Dynamic Replanning**: `MotionMixin` (`agents/ambulance_motion.py`) re-evaluates remaining A* cost upon road closures or weight changes, triggering rerouting when relative detour savings exceed the configured threshold (guarded by cooldown and per-leg replan limits).
- **Fault Tolerance**:
  - Delayed replies are accommodated by padding deadlines with `2 * bus.delay_steps` and retrying bed requests on timeout.
  - Silent or failed units trigger `FAILURE` handling or silence timeout (`SILENCE_STEPS`), prompting `IncidentAgent` to re-open a wider `CFP`.
- **Robustness Scope**: Under `drop_prob = 0.1` and `delay_steps = 1`, RescueMesh satisfies the `>= 80%` arrival and hospital-delivery threshold in the **lighter capacity-feasible setting** (`tests/test_robustness.py`: `6` ambulances, `incident_rate_per_step = 0.05`, `150` steps). Under standard capacity-saturated `S2_high_load`, arrival and delivery rates drop substantially because the fleet is already saturated even with zero packet loss (quantified in Section 8), while all structural/conservation invariants (`model.check_invariants() == []`) remain intact across all `S1`–`S6` runs.

## 8. Experiments & Ablation
<!-- BEGIN:results -->
Generated from `data/results/*.csv` (`360` main runs across `30` seeds). Plotly HTML charts (`data/results/*.html`, ignored by git) are generated alongside CSVs by `python scripts/run_experiments.py --scenario all --seeds 30`. Seeds with 0 served incidents yield `NaN` (excluded from mean and paired Wilcoxon).

### RescueMesh vs Fair Baseline (30 Seeds)
| Scenario | RM Resp (n) | BL Resp | p (Resp) | RM SLA | BL SLA | p (SLA) | RM Unserved | BL Unserved | p (Unserved) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1_low_load | 16.90±5.83 (29) | 9.38±3.17 | 3.78e-06 | 0.59 | 0.82 | 0.00934 | 1.47 | 0.73 | 0.000216 |
| S2_high_load | 18.34±3.20 (30) | 20.61±4.80 | 0.031 | 0.13 | 0.15 | 0.785 | 27.37 | 20.33 | 1.65e-06 |
| S3_road_closures | 17.88±5.96 (30) | 11.41±4.73 | 3.15e-07 | 0.20 | 0.43 | 0.000961 | 5.90 | 3.27 | 2.26e-06 |
| S4_hospital_full | 18.02±6.16 (30) | 11.37±4.72 | 3.54e-08 | 0.20 | 0.43 | 0.000961 | 5.90 | 3.27 | 2.22e-06 |
| S5_critical_shortage | 27.65±9.52 (30) | 52.85±7.60 | 1.86e-09 | 0.01 | 0.02 | 0.0141 | 58.77 | 55.57 | 3.51e-06 |
| S6_unit_failure | 23.45±9.33 (30) | 21.66±8.59 | 0.465 | 0.09 | 0.21 | 0.0132 | 10.77 | 6.30 | 2.33e-06 |

### ROUND_LENGTH Sweep (30 Seeds, RescueMesh Only)
| Scenario | ROUND_LENGTH | Avg Response | Critical SLA | Unserved | Resolved | Messages / Incident |
| --- | --- | --- | --- | --- | --- | --- |
| S1_low_load | 1 | 16.90 | 0.594 | 1.47 | 1.63 | 248.68 |
| S1_low_load | 2 | 18.05 | 0.600 | 1.47 | 1.57 | 225.17 |
| S1_low_load | 3 | 19.77 | 0.567 | 1.47 | 1.57 | 221.38 |
| S2_high_load | 1 | 18.34 | 0.128 | 27.37 | 12.53 | 342.98 |
| S2_high_load | 2 | 19.77 | 0.108 | 27.40 | 12.37 | 189.24 |
| S2_high_load | 3 | 21.67 | 0.091 | 28.30 | 11.47 | 141.14 |
| S3_road_closures | 1 | 17.88 | 0.202 | 5.90 | 3.97 | 168.63 |
| S3_road_closures | 2 | 18.51 | 0.198 | 5.90 | 3.60 | 122.64 |
| S3_road_closures | 3 | 19.53 | 0.173 | 6.23 | 3.47 | 104.77 |
| S4_hospital_full | 1 | 18.02 | 0.202 | 5.90 | 3.87 | 167.94 |
| S4_hospital_full | 2 | 18.67 | 0.253 | 6.03 | 3.67 | 119.92 |
| S4_hospital_full | 3 | 19.61 | 0.173 | 6.20 | 3.53 | 103.89 |
| S5_critical_shortage | 1 | 27.65 | 0.010 | 58.77 | 3.57 | 226.34 |
| S5_critical_shortage | 2 | 29.12 | 0.010 | 59.17 | 3.13 | 117.06 |
| S5_critical_shortage | 3 | 29.20 | 0.008 | 59.27 | 3.07 | 80.74 |
| S6_unit_failure | 1 | 23.45 | 0.095 | 10.77 | 3.90 | 244.72 |
| S6_unit_failure | 2 | 24.52 | 0.107 | 10.80 | 3.90 | 152.82 |
| S6_unit_failure | 3 | 26.55 | 0.077 | 10.90 | 3.87 | 120.24 |

- **ROUND_LENGTH decision**: Adopting `ROUND_LENGTH = 1` vs `3` reduces overall `unserved_incidents` (`18.36` vs `18.73`, Wilcoxon `p = 7.99e-06`) and increases overall `critical_sla` (`0.205` vs `0.182`, Wilcoxon `p = 0.00553`).

### Ablation Study (10 Seeds)
| Experiment | Variant | Avg Response | Critical SLA | Arrived | Replans | Preemptions |
| --- | --- | --- | --- | --- | --- | --- |
| Preemption (S5) | OFF | 23.90 | 0.01 | 3.90 | 0.70 | 0.00 |
| Preemption (S5) | ON | 28.32 | 0.01 | 4.60 | 1.00 | 1.20 |
| Replanning (S3) | OFF | 16.52 | 0.27 | 6.10 | 0.00 | 0.00 |
| Replanning (S3) | ON | 16.77 | 0.27 | 6.10 | 1.10 | 0.00 |

- **Ablation analysis**: Enabling `Preemption (S5)` triggers `1.20` preemptions/run (`avg_response_time`: `28.32` ON vs `23.90` OFF; `arrived`: `4.60` vs `3.90`). Enabling `Replanning (S3)` triggers `1.10` replans/run (`avg_response_time`: `16.77` ON vs `16.52` OFF; `critical_sla`: `0.27` vs `0.27`).

### Messages vs Broadcast Radius (30 Seeds)
| Scenario | Radius | Total Messages | Messages / Incident | Avg Response | Arrived | Unserved |
| --- | --- | --- | --- | --- | --- | --- |
| S1_low_load | 4 | 613.4 | 237.37 | 17.43 | 2.60 | 1.40 |
| S1_low_load | 8 | 660.3 | 248.68 | 16.90 | 2.80 | 1.47 |
| S1_low_load | 12 | 655.1 | 248.33 | 15.91 | 2.70 | 1.43 |
| S2_high_load | 4 | 13557.5 | 328.62 | 18.63 | 17.13 | 27.10 |
| S2_high_load | 8 | 14154.8 | 342.98 | 18.34 | 16.90 | 27.37 |
| S2_high_load | 12 | 14353.4 | 347.45 | 18.75 | 17.17 | 27.23 |

### Message Breakdown by Performative Group (30 Seeds)
| Scenario | Total Messages | UPDATE_ROAD % | STATUS_BEACON % | Negotiation (CNP + Hospital) % |
| --- | --- | --- | --- | --- |
| S1_low_load | 660.3 | 57.6% | 19.5% | 22.9% |
| S2_high_load | 14154.8 | 4.8% | 4.2% | 91.0% |
| S3_road_closures | 1800.2 | 32.4% | 8.4% | 59.3% |
| S4_hospital_full | 1792.0 | 32.3% | 8.4% | 59.3% |
| S5_critical_shortage | 14090.3 | 3.0% | 0.2% | 96.8% |
| S6_unit_failure | 3939.9 | 18.7% | 3.8% | 77.5% |

### Standard S2 Robustness (20 Seeds, Capacity-Saturated)
| Variant | Created | Arrived | At Hospital | Arrived / Created | Hospital / Created |
| --- | --- | --- | --- | --- | --- |
| clean | 41.35 | 17.35 | 14.25 | 0.422 | 0.347 |
| drop_0.1_delay_1 | 41.35 | 12.30 | 9.60 | 0.299 | 0.234 |
<!-- END:results -->

## 9. Explicit Limitations
1. **Coordination Overhead vs. Instant Centralized Dispatch**: Even with `ROUND_LENGTH = 1`, distributed Contract Net handshakes (`CFP -> PROPOSE -> ACCEPT -> CONFIRM`), multi-unit assignments (`units_needed`), hospital bed negotiation, and return-to-base trips take more simulation steps than the centralized FIFO baseline, which dispatches immediately in the same step and assumes a single unit completes every incident upon hospital arrival.
2. **Capacity-Saturated `S2` Under Packet Loss**: The `>= 80%` robustness target holds only when fleet/hospital capacity exceeds demand (`tests/test_robustness.py`). Under high arrival rates (`S2_high_load`), dropped negotiation packets directly compound queuing backlog.
3. **Edge-Weight Update Traffic (`UPDATE_ROAD`)**: In low-load scenarios (`S1_low_load`), periodic `UPDATE_ROAD` broadcasts dominate total message volume compared to negotiation performatives, even though `TrafficAgent` targets on-route ambulances first.
4. **No Persistent Cross-Hospital Queueing**: When all hospitals reject or counter-offer `critical_only`, non-critical transports retry after timeout rather than entering a shared hospital waiting queue.

## 10. Honest Conclusion
RescueMesh demonstrates a complete, invariant-verified, FIPA-ACL decentralized emergency response architecture with A* routing, dynamic replanning, double-award conflict resolution, and hospital specialty negotiation. Empirically across 30 paired seeds per scenario, **RescueMesh excels in severe critical-shortage bursts (`S5_critical_shortage`)**, cutting response time on served incidents roughly in half relative to FIFO dispatch because utility/urgency bidding prioritizes high-severity calls. Conversely, **the centralized baseline outperforms RescueMesh on response time in low-to-moderate load scenarios, achieves higher overall `Critical SLA`, and leaves fewer `unserved_incidents` across all six scenarios**, reflecting the real throughput cost of multi-step decentralized negotiation, multi-victim transport realism, and hospital capacity constraints.
