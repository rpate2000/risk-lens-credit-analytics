"""Generate the public, backend-free decision demo and the reproducible analysis outputs."""
import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
import json
from pathlib import Path
from risk import run,scenario,policy_card,paired_interval,POLICIES,PRODUCTS,SCENARIOS

ROOT=Path(__file__).parent
def export():
    _,test,metrics,importance=run()
    print('Model evaluation complete',flush=True)
    products={}
    for product in ['All products',*PRODUCTS]:
        f=test if product=='All products' else test[test['product']==product]
        cases={}
        for preset in SCENARIOS:
            g=scenario(f,preset)
            curves={k:[policy_card(g,k,p) for p in POLICIES] for k in [4,8,12,16,20]}
            cases[preset]={'loss':float(g.estimated_loss.sum()),'curves':curves,
                           'interval': [float(x) for x in paired_interval(g,8)]}
        products[product]={'count':int(len(f)), 'rate':float(f.event_90d.mean()),'cases':cases}
    target=(ROOT/'metrics.js')
    target.write_text('window.RISK_DATA = '+json.dumps(products,separators=(',',':'))+';\n')
    metrics.to_csv(ROOT/'model_comparison.csv',index=False,float_format='%.7f')
    importance.to_csv(ROOT/'feature_reliance.csv',index=False,float_format='%.7f')

    main=products['All products']['cases']['Base']
    a,b,c=main['curves'][8]
    ci=main['interval']
    ap=metrics.set_index('Method')['Average precision']
    report=f"""# Risk memo | Test a two-stage review queue

**Decision:** For a fixed 8% monthly review budget, pilot a probability-ranked queue for broad detection and test a separate lane for high exposure. Do not automate servicing actions from this study.

## What the holdout showed

The August–December 2025 holdout has {len(test):,} synthetic accounts and {int(test.event_90d.sum()):,} observed simulated events ({test.event_90d.mean():.1%}). All three policies have {a['Reviews']:,} review slots.

| Queue | Events flagged | Recall | Precision | Modeled loss exposure flagged |
|---|---:|---:|---:|---:|
"""
    for p in [a,b,c]:
        report+=f"| {p['Policy']} | {p['Events flagged']} | {p['Recall']:.1%} | {p['Precision']:.1%} | ₹{p['Modeled loss exposure flagged']:,.0f} |\n"
    report+=f"""
- **Detection:** The calibrated boosted model's average precision is {ap['Boosted trees (calibrated)']:.3f}; the DPD benchmark is {ap['Days past due']:.3f}. Compare this with the class prevalence, not with 1.0 alone.
- **Model challenge:** Logistic average precision ({ap['Logistic benchmark']:.3f}) exceeded the boosted model on this holdout. The latter is the pre-specified demo scoring policy, not a declared production winner. The calibration step marginally worsened out-of-time Brier loss. Re-test logistic regression and recalibration on a fresh period before model selection.
- **Trade-off:** Loss ranking changes recall versus DPD by {(c['Recall']-a['Recall'])*100:+.1f} percentage points, with a conditional, paired 95% interval of {ci[0]*100:+.1f} to {ci[1]*100:+.1f} pp. The interval holds the two queues fixed and resamples accounts within months; it does not establish impact under deployment.
- **Interpretation:** More modeled loss in a review queue is not money recovered or loss avoided. Ranking by modeled exposure can deprioritize lower-balance accounts with a high event probability. The proposed two-stage queue is a follow-on experiment, not a measured result.

## How to evaluate the pilot

1. Establish minimum detection and review turnaround targets with servicing.
2. Log review time, overrides and outcomes; compare detection, high-exposure coverage and downstream costs against the incumbent workflow.
3. Confirm that any change benefits customers and operations on representative data. Perform appropriate fairness, explanation and governance reviews before use.
"""
    (ROOT/'risk_memo.md').write_text(report)
    print(report,flush=True)

if __name__=='__main__': export()
