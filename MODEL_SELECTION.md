# Model Selection

## The question

The model predicts whether a telecom customer will leave the service (churn). A false prediction may lead to missed customer-retention opportunities or unnecessary retention costs.

## Candidates

| Candidate | Why I tried it | AUC | F1 | Lowest F1 per slice | P95 latency (ms) | Size (KB) | MLflow run ID |
|---|---|---:|---:|---:|---:|---:|---|
| Logistic Regression | Simple, interpretable baseline | 0.8049 | 0.4856 | 0.0000 (two-year) | 7.7 | 3.55 | 1b2c68af52d3445c8508c179bea2f53e |
| Random Forest | Captures nonlinear relationships and feature interactions | 0.7889 | 0.5194 | 0.1667 (two-year) | 28.1629 | 4178.41 | 4da29b15cf004ecea2ec7f9a152d70ac |
| Gradient Boosting | Tests a boosting-based tree ensemble | 0.7889 | 0.5040 | 0.0000 (two-year) | 5.7 | 141.11 | 8a2b1ef6e29c4d909e0159b2e7de201e |

## The champion

Random Forest was selected because it achieved the highest overall F1 score (0.5194), compared with Logistic Regression (0.4856) and Gradient Boosting (0.5040).

All three candidates passed the minimum AUC requirement of 0.70. Random Forest was therefore selected based on F1.

The selected model is registered in MLflow Model Registry:

- Registered model: `telecom-churn-classifier`
- Version: `2`
- Alias: `champion`
- Run ID: `4da29b15cf004ecea2ec7f9a152d70ac`

The trade-off is its larger model size (4178.41 KB) and higher latency than Gradient Boosting (28.1629 ms versus 5.7 ms). It achieved a better minimum contract-slice F1 (0.1667) than the other candidates, although performance on the two-year contract slice remains weak.

## My promotion rules

- Minimum AUC: 0.70. Models below this threshold fail the quality gate.
- Selection rule: Among eligible models, select the model with the highest F1. Break ties using higher AUC, then lower P95 latency.
- P95 latency is measured and logged, but no formal latency rejection threshold has been configured yet.
- Minimum gain to replace the champion: Not configured yet.
- The selected model is registered in MLflow Model Registry, and the `champion` alias is updated to the newly promoted version.

## What I would check next

The two-year contract slice has very low F1, indicating that the model may perform poorly for this customer group. I would investigate the number of samples in this slice, class distribution, and model performance before production deployment.

I would also evaluate the model on new data to check whether performance remains stable over time.