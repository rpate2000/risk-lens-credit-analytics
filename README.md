# Risk Lens | Credit Early Warning

**A credit operations case study in Python, SQL, scikit-learn, Streamlit and Plotly.** A servicing team has a limited monthly review budget. Which accounts should it review first: those already late, those most likely to deteriorate, or those with greater modeled exposure?

**[Open the interactive decision brief](https://rpate2000.github.io/risk-lens-credit-analytics/)** · **[Read the decision memo](risk_memo.md)** · **[Run the full dashboard](#run-locally)**

> All 32,400 account observations and all outcomes are synthetic. This is a portfolio study, not an underwriting, collections, provisioning or automated decision system.

![Risk Lens decision brief preview](preview.webp)

## The finding

At an **8% monthly review budget** on an untouched August–December 2025 holdout (4,500 accounts; 515 events):

| Review policy | Eventually delinquent accounts flagged | Recall | Precision |
|---|---:|---:|---:|
| Days past due | 122 / 360 reviewed | 23.7% | 33.9% |
| Predicted probability | 177 / 360 reviewed | 34.4% | 49.2% |
| Modeled loss exposure | 145 / 360 reviewed | 28.2% | 40.3% |

The exposure-ranked queue identified **₹6.22 crore of modeled loss exposure**, versus **₹2.79 crore** for days past due. That is exposure covered by the queue, **not money recovered or saved**. Its recall improvement over days past due is **+4.5 percentage points**, with a conditional bootstrap interval of approximately **−0.2 to +9.3 pp**. More modeled exposure and more events flagged are different objectives.

The simpler logistic benchmark reached **0.464 average precision**, ahead of **0.435** for boosted trees. Post-hoc calibration also failed to improve the boosted model's holdout Brier loss. Those are reasons to validate both candidates on a fresh period, not to declare the more complex model the winner.

## Interactive Strategy Lab

Start with **Find more cases**, **Balance both**, or **Cover larger losses**. Change the monthly capacity, scenario or product, then compare the selected policy at an identical budget against days past due. A waterfall shows how the new policy gains and loses cases. A connected-dot chart compares both policies month by month, and the selectable trade-off chart lets you try any of the 11 tested mixes. Exact values and the downloadable evidence CSV remain available. **Model evidence** adds calibration, cohort heatmaps, drift and model benchmarks; **How it works** explains the terms and limitations in plain English.

The blend reserves a rounded share of each month’s slots for the highest probabilities, then ranks remaining accounts by modeled loss. It never selects an account twice. The frontier uses the same historical holdout for every policy: use it to explore, not to claim a proven optimal split.

## Explore the analysis

| View | What to look for |
|---|---|
| **Portfolio pulse** | Compare observed delinquency and predicted probabilities by month; see which origination vintages and ages show deterioration. Inspect distribution drift rather than assuming a stable population. |
| **Review strategy** | Keep the capacity fixed across comparison groups, change the budget or stress assumption, inspect the paired uncertainty interval, and export a review shortlist. |
| **Model validation** | Compare logistic regression, boosted trees, raw and calibrated probabilities, and the days-past-due ranking. Read precision–recall, reliability and feature-reliance views. |
| **Methodology** | Inspect point-in-time cutoffs, train–calibrate–test dates, the synthetic event definition and limitations. |

The live Strategy Lab uses precomputed **Python-generated** results for five review budgets, 11 slot splits, four product scopes, and three stress settings. The full app runs the pipeline, permits every integer capacity from 2% to 20%, and can export the synthetic account-level shortlist.

## Run locally

Python 3.12 recommended.

```bash
git clone https://github.com/rpate2000/risk-lens-credit-analytics.git
cd risk-lens-credit-analytics
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Generate the decision brief and reports, then serve the public brief locally:

```bash
python export.py
python lab.py
python -m http.server 8080
# Open http://localhost:8080
```

Run the checks: `python -m unittest -v test_risk test_lab`.

## Technical design and limitations

1. **Data model.** `risk.py` generates synthetic snapshots, dated observations, and a separate dated event table. Every account receives one snapshot and three monthly observations. `asof_features.sql` uses a window function to calculate utilization change, recent payment share and delinquency measures. It excludes post-snapshot features and derives the 90-day label separately. No future behavior, outcome dates or IDs are model inputs.
2. **Out-of-time evaluation.** Training uses January 2023–December 2024, calibration uses April–May 2025, and the test uses August–December 2025. Purged months ensure every preceding label can mature before the next partition. April 2026 is the synthetic observation cutoff.
3. **Review policy.** Each strategy selects the same integer number of reviews in each product-filtered monthly population; ties are deterministic. Probability ranks by calibrated boosted-tree risk. Modeled loss ranks by probability × current balance × assumed loss-given-event. The moderate/severe scenarios raise odds and loss severity; the historical labels do not change. The paired interval resamples holdout accounts within month with queues fixed; it is not a causal interval or deployment uncertainty.
4. **Limitations.** This is a simulated cross-section, not an actual borrower panel. Account balance is an exposure proxy and loss severity is assumed. The generator embeds known risk relationships and drift. A real pilot requires representative data, a fresh validation period, process and fairness reviews, and collection of actual intervention outcomes.

**Data, analysis, delivery:** [SQL features](asof_features.sql) · [Python pipeline](risk.py) · [Hybrid policy engine](lab.py) · [Streamlit dashboard](app.py) · [model comparison](model_comparison.csv) · [test contracts](test_risk.py)
