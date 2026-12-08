# Model Selection

## The question

The model predicts whether a telecom customer will leave the service (churn). A false prediction may lead to missed customer-retention opportunities or unnecessary retention costs.

## Candidates

| Candidate | Why I tried it | AUC | F1 | Lowest F1 per slice | P95 latency (ms) | Size (KB) | MLflow run ID |
|---|---|---:|---:|---:|---:|---:|---|
| Logistic Regression | Simple, fast, interpretable baseline | 0.8049 | 0.4856 | 0.0000 (two-year) | 6.5748 | 3.55 | 67d5a28a8f1b4b6f962a5d8c73f41af9 |
| Random Forest | Captures nonlinear relationships and feature interactions | 0.7889 | 0.5194 | 0.1667 (two-year) | 35.1380 | 4178.41 | 420304d5f85c484c9de40fc2710fbf32 |
| Gradient Boosting | Tests a boosting-based tree ensemble | 0.7889 | 0.5040 | 0.0000 (two-year) | 6.0997 | 141.11 | 7869f3206c674929a4734931a6bce6cf |

## The champion

Random Forest was selected because it achieved the highest overall F1 score (0.5194), compared with Logistic Regression (0.4856) and Gradient Boosting (0.5040).

All three candidates passed the minimum AUC requirement of 0.70. Random Forest was therefore selected based on F1.

The trade-off is its higher prediction latency (35.138 ms) and larger model size (4178.41 KB). It also achieved a better minimum contract-slice F1 (0.1667) than the other candidates, although performance on the two-year contract slice remains weak.

## My promotion rules

- Minimum AUC: 0.70. Models below this threshold fail the quality gate.
- Selection rule: Among eligible models, select the model with the highest F1. Break ties using higher AUC, then lower P95 latency.
- P95 latency is measured and logged, but no formal latency rejection threshold has been configured yet.
- Minimum gain to replace the champion: Not configured yet.

## What I would check next

The two-year contract slice has very low F1, indicating that the model may perform poorly for this customer group. I would investigate the number of samples in this slice, class distribution, and model performance before production deployment.

I would also evaluate the model on new data to check whether performance remains stable over time.