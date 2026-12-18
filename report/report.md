# RescueMesh — Final Technical Report

## 1. Problem
Real-world emergency response requires distributed coordination under dynamic road conditions, limited ambulances, and finite hospital capacity. Centralized dispatchers act as a single point of failure, rely on static routes, and ignore hospital capacity and specialty constraints.

## 2. Architecture
RescueMesh is structured in six decoupled layers:
- **Presentation**: Streamlit + Plotly dashboard (`ui/app.py`, `map_view.py`, `controls_view.py`, `log_view.py`, `explain_view.py`, `report_form.py`, `results_view.py`).
- **Simulation**: `RescueModel` (`simulation/model.py`) — a lightweight custom discrete-step simulation engine inspired by AgentPy's model/agent lifecycle — managing the clock, `active_incidents()`, event injection/dispatch, and `check_invariants()`.
- **Agents**: `IncidentAgent`, `AmbulanceAgent` (+ `MotionMixin`), `HospitalAgent`, and `TrafficAgent`.
- **Communication**: FIPA-ACL `MessageBus` (`communication/bus.py`) with strict schema validation (`communication/schemas.py`), local radius broadcast, and `drop_prob`/`delay_steps` simulation.
- **Planning**: A* routing (`nx.astar_path` with Euclidean heuristic on `CityGraph` node coordinates) and event-triggered replanning (`planning/routing.py`).
- **Data**: SQLite (`backend/database.py` with `run_id` isolation and WAL mode) + FastAPI (`backend/main.py`) + CSV/HTML experiment exports.

## 3. Environment
Grid-based `CityGraph` with dynamic edge weights, deterministic `IncidentGenerator` supporting `severity_weights`, `max_victims`, and `bursts` via `spawn_step()`, and `TrafficAgent` driving sinusoidal + random-walk congestion and road closures (notifying on-route ambulances first).

## 4. Agents (PEAS)
- **IncidentAgent**: Goal-based Contract Net Initiator (`New -> Negotiating -> Assigned -> OnScene -> Resolved`), decrementing `victims_left` by `VICTIMS_PER_AMBULANCE = 2` per delivery and monitoring silence/confirm timeouts.
- **AmbulanceAgent**: Utility-based + Model-based contractor (`Idle -> Bidding -> EnRoute -> OnScene -> Transporting -> AtHospital -> Returning -> Idle`) using `MotionMixin`, decentralized `STATUS_BEACON` neighbour tracking, and hospital capacity/specialty negotiation.
- **HospitalAgent**: Rule/Utility-based resource manager maintaining `free + reserved + occupied == capacity`, soft-lock bed reservations (`HOLD_STEPS = 10`), periodic discharge (`discharge_interval = 8`), and `COUNTER_OFFER('critical_only')`.
- **TrafficAgent**: Model-based reflex environment mutator updating edge weights and sending bounded `UPDATE_ROAD` notifications.

## 5. Communication & Negotiation
- **FIPA-ACL Schemas**: Enforced by `bus.strict = True` (`docs/MESSAGE_SCHEMAS.md`, `docs/FLOWS.md`).
- **Utility & Scoring**: `ambulance_utility`, `award_score`, `hospital_score`, `urgency`, and `should_preempt`.

### Message Breakdown by Performative Group (30 Seeds)
| Scenario | Total Messages | UPDATE_ROAD % | STATUS_BEACON % | Negotiation (CNP + Hospital) % |
| --- | --- | --- | --- | --- |
| S1_low_load | 549.9 | 63.8% | 21.8% | 14.4% |
| S2_high_load | 5820.9 | 11.6% | 10.0% | 78.4% |
| S3_road_closures | 1052.1 | 45.7% | 12.0% | 42.3% |
| S4_hospital_full | 1047.9 | 45.6% | 12.1% | 42.3% |
| S5_critical_shortage | 5023.0 | 8.2% | 0.7% | 91.1% |
| S6_unit_failure | 1886.1 | 34.5% | 7.3% | 58.2% |

## 6. Adaptability & Robustness
Event-triggered A* replanning (`threshold=1.0`, `cooldown=3`, max 2 replans per leg), bidding timeouts (`deadline + 2`), delay-padded deadlines (`2 * bus.delay_steps`), bed-request retry timeouts, silence detection (`SILENCE_STEPS = 8`), and hospital fallback on `REJECT_BED`/`COUNTER_OFFER`. Under 10% message drop + 1-step delay, RescueMesh achieves >= 80% scene arrival and hospital delivery on a capacity-feasible load (`6` ambulances, `rate=0.05`, `150` steps), while capacity-saturated `S2` remains invariant-clean (`check_invariants() == []`).

## 7. Experiments (30 Seeds, RescueMesh vs. Fair Baseline)
Reproduced via `python scripts/run_experiments.py --scenario all --seeds 30` (`360` rows in `data/results/summary.csv`, charts in `data/results/*.html`). Seeds with 0 served incidents yield `NaN` rather than `0.0` and are excluded from mean response times and paired Wilcoxon tests:

| Scenario | RM Resp (n) | BL Resp | p (Resp) | RM SLA | BL SLA | p (SLA) | RM Unserved | BL Unserved | p (Unserved) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1_low_load | 19.57±6.49 (28) | 9.38±3.17 | 3.77e-06 | 0.57 | 0.82 | 0.00609 | 1.47 | 0.73 | 0.000131 |
| S2_high_load | 21.21±3.99 (30) | 20.61±4.80 | 0.685 | 0.08 | 0.15 | 0.00857 | 28.43 | 20.33 | 1.65e-06 |
| S3_road_closures | 20.10±6.48 (30) | 11.41±4.73 | 3.73e-09 | 0.21 | 0.43 | 0.00124 | 6.13 | 3.27 | 2.22e-06 |
| S4_hospital_full | 19.50±6.47 (30) | 11.37±4.72 | 3.73e-09 | 0.17 | 0.43 | 0.000544 | 6.20 | 3.27 | 2.2e-06 |
| S5_critical_shortage | 29.59±10.93 (30) | 52.85±7.60 | 1.86e-09 | 0.01 | 0.02 | 0.0106 | 59.37 | 55.57 | 2.38e-06 |
| S6_unit_failure | 24.66±8.26 (30) | 21.66±8.59 | 0.124 | 0.08 | 0.21 | 0.00288 | 10.97 | 6.30 | 3.48e-06 |

### Ablation Study (10 Seeds)
| Experiment | Variant | Avg Response | Critical SLA | Arrived | Replans | Preemptions |
| --- | --- | --- | --- | --- | --- | --- |
| Preemption (S5) | OFF | 29.05 | 0.01 | 3.90 | 0.80 | 0.00 |
| Preemption (S5) | ON | 28.77 | 0.01 | 3.90 | 1.00 | 0.90 |
| Replanning (S3) | OFF | 19.96 | 0.23 | 5.50 | 0.00 | 0.00 |
| Replanning (S3) | ON | 20.08 | 0.24 | 5.40 | 1.20 | 0.00 |

- **Empirical Ablation Findings**: `Preemption (S5)` averages `0.90` preemptions per run, slightly improving response time (`28.77` vs `29.05`) with identical `Arrived` (`3.90`) because `S5` units spend most time `OnScene`/`Transporting`/`Returning`. `Replanning (S3)` executes `1.20` replans per run with nearly identical response (`20.08` vs `19.96`) and SLA (`0.24` vs `0.23`).

### Messages vs Broadcast Radius (30 Seeds)
| Scenario | Radius | Total Messages | Messages / Incident | Avg Response | Arrived | Unserved |
| --- | --- | --- | --- | --- | --- | --- |
| S1_low_load | 4 | 538.7 | 216.81 | 22.96 | 2.40 | 1.60 |
| S1_low_load | 8 | 549.9 | 221.93 | 19.57 | 2.50 | 1.47 |
| S1_low_load | 12 | 552.8 | 221.05 | 18.74 | 2.60 | 1.53 |
| S2_high_load | 4 | 5322.0 | 129.49 | 23.04 | 15.47 | 28.50 |
| S2_high_load | 8 | 5820.9 | 141.51 | 21.21 | 15.50 | 28.43 |
| S2_high_load | 12 | 6080.0 | 147.79 | 21.19 | 15.70 | 28.43 |

- Larger initial broadcast radii (`8`, `12`) reduce `Avg Response` in `S1` (`22.96 -> 18.74`) and increase `Arrived` (`2.40 -> 2.60`) by avoiding extra 3-step re-announcement rounds when no ambulance lies inside `radius=4`, at a modest increase in messages per incident.

## 8. Conclusion (Honest Summary)
- **Core Trade-off**: Under severe critical shortage with bursts (`S5`), RescueMesh responds nearly twice as fast on served incidents (`29.59` vs `52.85`, `p = 1.86e-09`) because utility/severity bidding prioritizes urgent incidents instead of FIFO queuing. However, **Baseline achieves lower response time in `S1`, `S3`, and `S4` (`p < 4e-6`), higher Critical SLA in `S1`–`S6`, and fewer `unserved_incidents` across all six scenarios**.
- **Why**: The centralized baseline dispatches immediately (no 3-step Contract Net round), assigns 1 ambulance per incident regardless of victim count, and frees the unit upon hospital arrival. RescueMesh enforces a 3-step bidding round, multi-unit dispatch (`min(3, ceil(victims/2))`), hospital capacity/specialty negotiation, and return-to-base trips, trading raw throughput for decentralized constraint satisfaction.
