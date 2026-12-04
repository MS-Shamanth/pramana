Held-out sessions (leave-one-session-out): 20261203-194608-s2, 20261203-195207-s3
Training only, never scored: 20261201-210819-s1 (the rules were tuned on it)

### Normal

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.98 / 0.02 | 1.00 / 0.00 | 0.95 / 0.04 | 1.00 / 0.00 | 0.93 / 0.05 | 0.90 / 0.14 |
| last_observation | 0.99 / 0.06 | 1.00 / 0.00 | 0.84 / 0.17 | 1.00 / 0.00 | 0.89 / 0.07 | 0.84 / 0.26 |
| equal_weight | 0.99 / 0.06 | 1.00 / 0.00 | 0.84 / 0.17 | 1.00 / 0.00 | 0.89 / 0.07 | 0.84 / 0.26 |
| full_input | 0.94 / 0.04 | 1.00 / 0.00 | 0.73 / 0.19 | 1.00 / 0.01 | 0.95 / 0.06 | 0.86 / 0.21 |

Status errors (observed without a healthy direct sensor): 0

### Camera failure

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.95 / 0.06 | 1.00 / 0.00 | 0.86 / 0.28 | 1.00 / 0.00 | 0.93 / 0.07 | 0.95 / 0.09 |
| last_observation | 0.59 / 0.15 | 1.00 / 0.00 | 0.53 / 0.22 | 1.00 / 0.00 | 0.89 / 0.10 | 0.84 / 0.29 |
| equal_weight | 0.95 / 0.10 | 1.00 / 0.00 | 0.78 / 0.24 | 1.00 / 0.01 | 0.89 / 0.10 | 0.85 / 0.22 |
| full_input | 0.57 / 0.28 | 1.00 / 0.00 | 0.54 / 0.34 | 1.00 / 0.01 | 0.94 / 0.08 | 0.86 / 0.21 |

Status errors (observed without a healthy direct sensor): 0

### Audio failure

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.97 / 0.03 | 1.00 / 0.00 | 0.97 / 0.03 | 1.00 / 0.00 | 0.50 / 0.42 | 0.66 / 0.49 |
| last_observation | 0.96 / 0.07 | 1.00 / 0.00 | 0.73 / 0.14 | 1.00 / 0.00 | 0.50 / 0.55 | 0.59 / 0.50 |
| equal_weight | 0.99 / 0.02 | 1.00 / 0.00 | 0.97 / 0.14 | 1.00 / 0.00 | 0.50 / 0.42 | 0.48 / 0.46 |
| full_input | 0.88 / 0.06 | 1.00 / 0.00 | 0.74 / 0.20 | 1.00 / 0.01 | 0.50 / 0.41 | 0.69 / 0.45 |

Status errors (observed without a healthy direct sensor): 0

### Motion failure

| Method | at_desk | door | movement | other_person | speaking | typing |
|---|---|---|---|---|---|---|
| pramana | 0.97 / 0.02 | 1.00 / 0.00 | 0.73 / 0.13 | 1.00 / 0.00 | 0.93 / 0.07 | 0.91 / 0.13 |
| last_observation | 0.62 / 0.15 | 1.00 / 0.00 | 0.58 / 0.26 | 1.00 / 0.00 | 0.89 / 0.10 | 0.84 / 0.27 |
| equal_weight | 0.87 / 0.10 | 1.00 / 0.00 | 0.70 / 0.16 | 1.00 / 0.00 | 0.89 / 0.10 | 0.84 / 0.27 |
| full_input | 0.82 / 0.10 | 1.00 / 0.00 | 0.75 / 0.20 | 1.00 / 0.01 | 0.95 / 0.07 | 0.89 / 0.16 |

Status errors (observed without a healthy direct sensor): 0

Cells: balanced accuracy / Brier score.

### Confident mistakes

Share of steps wrong while claiming 80% or more, mean over the states (lower is better).

| Method | normal | camera failure | audio failure | motion failure |
|---|---|---|---|---|
| pramana | 1.3% | 3.1% | 5.3% | 1.7% |
| last_observation | 0.5% | 0.5% | 5.7% | 0.6% |
| equal_weight | 0.5% | 1.4% | 5.3% | 0.6% |
| full_input | 2.7% | 5.1% | 6.5% | 3.3% |

### Calibration of Pramana's probabilities

| Condition | Predictions | ECE | ECE after scaling | Brier | Brier after scaling | Temperature |
|---|---|---|---|---|---|---|
| normal | 7680 | 0.006 | 0.004 | 0.040 | 0.041 | 0.97 |
| camera failure | 5382 | 0.011 | 0.008 | 0.083 | 0.084 | 1.00 |
| audio failure | 5382 | 0.040 | 0.034 | 0.160 | 0.154 | 1.27 |
| motion failure | 5382 | 0.016 | 0.015 | 0.058 | 0.060 | 1.04 |

ECE: expected calibration error (lower is better). Scaling uses a temperature fitted on the other held-out sessions (cross-fitted).
