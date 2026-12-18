# Experiment Results & Reproduction

## Reproduction Command
```bash
python scripts/run_experiments.py --scenario all --seeds 30
```

Saved `360` rows to `data/results/summary.csv`, ablation to `data/results/ablation.csv`, 30-seed radius study to `data/results/radius_study.csv`, and Plotly charts to `data/results/*.html`. Seeds with 0 served incidents yield `NaN` (excluded from mean and paired Wilcoxon).

## RescueMesh vs Fair Baseline (30 Seeds)
| Scenario | RM Resp (n) | BL Resp | p (Resp) | RM SLA | BL SLA | p (SLA) | RM Unserved | BL Unserved | p (Unserved) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1_low_load | 19.57±6.49 (28) | 9.38±3.17 | 3.77e-06 | 0.57 | 0.82 | 0.00609 | 1.47 | 0.73 | 0.000131 |
| S2_high_load | 21.21±3.99 (30) | 20.61±4.80 | 0.685 | 0.08 | 0.15 | 0.00857 | 28.43 | 20.33 | 1.65e-06 |
| S3_road_closures | 20.10±6.48 (30) | 11.41±4.73 | 3.73e-09 | 0.21 | 0.43 | 0.00124 | 6.13 | 3.27 | 2.22e-06 |
| S4_hospital_full | 19.50±6.47 (30) | 11.37±4.72 | 3.73e-09 | 0.17 | 0.43 | 0.000544 | 6.20 | 3.27 | 2.2e-06 |
| S5_critical_shortage | 29.59±10.93 (30) | 52.85±7.60 | 1.86e-09 | 0.01 | 0.02 | 0.0106 | 59.37 | 55.57 | 2.38e-06 |
| S6_unit_failure | 24.66±8.26 (30) | 21.66±8.59 | 0.124 | 0.08 | 0.21 | 0.00288 | 10.97 | 6.30 | 3.48e-06 |

## Ablation Study (10 Seeds)
| Experiment | Variant | Avg Response | Critical SLA | Arrived | Replans | Preemptions |
| --- | --- | --- | --- | --- | --- | --- |
| Preemption (S5) | OFF | 29.05 | 0.01 | 3.90 | 0.80 | 0.00 |
| Preemption (S5) | ON | 28.77 | 0.01 | 3.90 | 1.00 | 0.90 |
| Replanning (S3) | OFF | 19.96 | 0.23 | 5.50 | 0.00 | 0.00 |
| Replanning (S3) | ON | 20.08 | 0.24 | 5.40 | 1.20 | 0.00 |

## Messages vs Broadcast Radius (30 Seeds)
| Scenario | Radius | Total Messages | Messages / Incident | Avg Response | Arrived | Unserved |
| --- | --- | --- | --- | --- | --- | --- |
| S1_low_load | 4 | 538.7 | 216.81 | 22.96 | 2.40 | 1.60 |
| S1_low_load | 8 | 549.9 | 221.93 | 19.57 | 2.50 | 1.47 |
| S1_low_load | 12 | 552.8 | 221.05 | 18.74 | 2.60 | 1.53 |
| S2_high_load | 4 | 5322.0 | 129.49 | 23.04 | 15.47 | 28.50 |
| S2_high_load | 8 | 5820.9 | 141.51 | 21.21 | 15.50 | 28.43 |
| S2_high_load | 12 | 6080.0 | 147.79 | 21.19 | 15.70 | 28.43 |

## Message Breakdown by Performative Group (30 Seeds)
| Scenario | Total Messages | UPDATE_ROAD % | STATUS_BEACON % | Negotiation (CNP + Hospital) % |
| --- | --- | --- | --- | --- |
| S1_low_load | 549.9 | 63.8% | 21.8% | 14.4% |
| S2_high_load | 5820.9 | 11.6% | 10.0% | 78.4% |
| S3_road_closures | 1052.1 | 45.7% | 12.0% | 42.3% |
| S4_hospital_full | 1047.9 | 45.6% | 12.1% | 42.3% |
| S5_critical_shortage | 5023.0 | 8.2% | 0.7% | 91.1% |
| S6_unit_failure | 1886.1 | 34.5% | 7.3% | 58.2% |
