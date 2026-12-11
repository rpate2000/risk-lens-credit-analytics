# Risk memo | Test a two-stage review queue

**Decision:** For a fixed 8% monthly review budget, pilot a probability-ranked queue for broad detection and test a separate lane for high exposure. Do not automate servicing actions from this study.

## What the holdout showed

The August–December 2025 holdout has 4,500 synthetic accounts and 515 observed simulated events (11.4%). All three policies have 360 review slots.

| Queue | Events flagged | Recall | Precision | Modeled loss exposure flagged |
|---|---:|---:|---:|---:|
| Days past due | 122 | 23.7% | 33.9% | ₹27,895,688 |
| Probability | 177 | 34.4% | 49.2% | ₹50,486,308 |
| Loss exposure | 145 | 28.2% | 40.3% | ₹62,187,216 |

- **Detection:** The calibrated boosted model's average precision is 0.435; the DPD benchmark is 0.299. Compare this with the class prevalence, not with 1.0 alone.
- **Model challenge:** Logistic average precision (0.464) exceeded the boosted model on this holdout. The latter is the pre-specified demo scoring policy, not a declared production winner. The calibration step marginally worsened out-of-time Brier loss. Re-test logistic regression and recalibration on a fresh period before model selection.
- **Trade-off:** Loss ranking changes recall versus DPD by +4.5 percentage points, with a conditional, paired 95% interval of -0.2 to +9.3 pp. The interval holds the two queues fixed and resamples accounts within months; it does not establish impact under deployment.
- **Interpretation:** More modeled loss in a review queue is not money recovered or loss avoided. Ranking by modeled exposure can deprioritize lower-balance accounts with a high event probability. The proposed two-stage queue is a follow-on experiment, not a measured result.

## How to evaluate the pilot

1. Establish minimum detection and review turnaround targets with servicing.
2. Log review time, overrides and outcomes; compare detection, high-exposure coverage and downstream costs against the incumbent workflow.
3. Confirm that any change benefits customers and operations on representative data. Perform appropriate fairness, explanation and governance reviews before use.
