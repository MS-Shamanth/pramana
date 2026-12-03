Held-out sessions (leave-one-session-out): 20261203-194608-s2, 20261203-195207-s3
Training only, never scored: 20261201-210819-s1 (the rules were tuned on it)

### Normal

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.97 / 0.02 | 1.00 / 0.00 | 0.95 / 0.04 | 1.00 / 0.00 | 0.92 / 0.06 | 0.90 / 0.14 |
| last_observation | 0.97 / 0.07 | 1.00 / 0.00 | 0.84 / 0.15 | 1.00 / 0.00 | 0.89 / 0.07 | 0.84 / 0.26 |
| equal_weight | 0.97 / 0.07 | 1.00 / 0.00 | 0.84 / 0.15 | 1.00 / 0.00 | 0.89 / 0.07 | 0.84 / 0.26 |
| full_input | 0.95 / 0.05 | 1.00 / 0.00 | 0.73 / 0.18 | 1.00 / 0.01 | 0.95 / 0.06 | 0.87 / 0.21 |

Status errors (observed without a healthy direct sensor): 0

### Camera failure

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.95 / 0.05 | 1.00 / 0.00 | 0.88 / 0.23 | 1.00 / 0.00 | 0.92 / 0.08 | 0.95 / 0.09 |
| last_observation | 0.62 / 0.14 | 1.00 / 0.00 | 0.54 / 0.20 | 1.00 / 0.00 | 0.89 / 0.10 | 0.84 / 0.28 |
| equal_weight | 0.96 / 0.09 | 1.00 / 0.00 | 0.89 / 0.20 | 1.00 / 0.01 | 0.89 / 0.10 | 0.85 / 0.22 |
| full_input | 0.60 / 0.27 | 1.00 / 0.00 | 0.57 / 0.33 | 1.00 / 0.01 | 0.94 / 0.08 | 0.86 / 0.21 |

Status errors (observed without a healthy direct sensor): 0

### Audio failure

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.97 / 0.03 | 1.00 / 0.00 | 0.97 / 0.03 | 1.00 / 0.00 | 0.50 / 0.42 | 0.66 / 0.49 |
| last_observation | 0.94 / 0.08 | 1.00 / 0.00 | 0.75 / 0.13 | 1.00 / 0.00 | 0.50 / 0.55 | 0.59 / 0.51 |
| equal_weight | 0.98 / 0.03 | 1.00 / 0.00 | 0.96 / 0.11 | 1.00 / 0.00 | 0.50 / 0.42 | 0.48 / 0.46 |
| full_input | 0.93 / 0.05 | 1.00 / 0.00 | 0.74 / 0.20 | 1.00 / 0.01 | 0.50 / 0.40 | 0.69 / 0.44 |

Status errors (observed without a healthy direct sensor): 0

### Motion failure

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.97 / 0.03 | 1.00 / 0.00 | 0.73 / 0.20 | 1.00 / 0.00 | 0.92 / 0.08 | 0.90 / 0.12 |
| last_observation | 0.62 / 0.17 | 1.00 / 0.00 | 0.60 / 0.25 | 1.00 / 0.00 | 0.89 / 0.10 | 0.84 / 0.27 |
| equal_weight | 0.81 / 0.12 | 1.00 / 0.00 | 0.71 / 0.18 | 1.00 / 0.00 | 0.89 / 0.10 | 0.84 / 0.27 |
| full_input | 0.82 / 0.11 | 1.00 / 0.00 | 0.75 / 0.21 | 1.00 / 0.01 | 0.95 / 0.07 | 0.88 / 0.18 |

Status errors (observed without a healthy direct sensor): 0

Cells: balanced accuracy / Brier score.

### Confident mistakes

Share of steps wrong while claiming 80% or more, mean over the states (lower is better).

| Method | normal | camera failure | audio failure | motion failure |
|---|---|---|---|---|
| pramana | 1.3% | 2.7% | 5.4% | 2.8% |
| last_observation | 0.5% | 0.5% | 5.7% | 0.8% |
| equal_weight | 0.5% | 1.4% | 5.3% | 0.6% |
| full_input | 2.8% | 5.4% | 6.3% | 3.3% |

### Calibration of Pramana's probabilities

| Condition | Predictions | ECE | ECE after scaling | Brier | Brier after scaling | Temperature |
|---|---|---|---|---|---|---|
| normal | 7680 | 0.008 | 0.004 | 0.043 | 0.044 | 0.93 |
| camera failure | 5382 | 0.015 | 0.006 | 0.076 | 0.077 | 0.93 |
| audio failure | 5382 | 0.040 | 0.033 | 0.161 | 0.154 | 1.27 |
| motion failure | 5382 | 0.012 | 0.012 | 0.072 | 0.076 | 1.13 |

ECE: expected calibration error (lower is better). Scaling uses a temperature fitted on the other held-out sessions (cross-fitted).
