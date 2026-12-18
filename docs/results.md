# Experiment Results & Reproduction

## Reproduction Command
```bash
python scripts/run_experiments.py --scenario all --seeds 30
```

## Executive Summary
- **Evaluation Scale**: `360` paired main simulation runs across `6` scenarios (`30` seeds each) comparing decentralized `RescueMesh` against a centralized FIFO `Baseline`.
- **Severe Critical Shortage (`S5_critical_shortage`)**: RescueMesh reduces mean response time on served incidents (`27.65` vs `52.85`, paired Wilcoxon `p = 1.86e-09`) via severity/utility bidding and preemption.
- **Where Centralized Baseline Wins**: Baseline achieves lower mean response time in `S1_low_load, S3_road_closures, S4_hospital_full, S6_unit_failure` (e.g. `S1_low_load`: `9.38` vs `16.90`, `p = 3.78e-06`), higher `Critical SLA` in `6/6` scenarios, and fewer `unserved_incidents` in `6/6` scenarios because it dispatches without a bidding round, ignores hospital capacity/specialty limits, and assumes 1 unit per incident without return-to-base trips.
- **Contract Net Tuning (`ROUND_LENGTH = 1`)**: Sweeping `ROUND_LENGTH` over `{1, 2, 3}` across `30` seeds reduces overall `unserved_incidents` (`18.36` vs `18.73`, `p = 7.99e-06`) and increases overall `critical_sla` (`0.205` vs `0.182`, `p = 0.00553`).
- **Robustness Under Message Loss (`drop=0.1, delay=1`)**: The `>= 80%` scene-arrival and hospital-delivery requirement is met in the lighter capacity-feasible setting (`tests/test_robustness.py`), whereas in capacity-saturated `S2_high_load` (`20` seeds), `at_hospital / created` drops from `0.347` (clean) to `0.234` while all model invariants remain satisfied.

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
