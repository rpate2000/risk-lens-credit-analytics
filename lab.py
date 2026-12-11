"""Hybrid review policies and compact evidence for the browser dashboard.

Synthetic aggregate output only. Nothing in this module changes or authorizes
servicing decisions. All splits are retrospective experiments.
"""
import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
import json
from pathlib import Path
import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss
from risk import run,scenario,drift_index,reliability,PRODUCTS,SCENARIOS

CAPACITIES=(4,8,12,16,20)
SPLITS=tuple(range(0,101,10))
MONTHS=('Aug 2025','Sep 2025','Oct 2025','Nov 2025','Dec 2025')
MODEL_NAMES=('Days past due','Logistic regression','Boosted trees (raw)','Boosted trees (calibrated)')

def ordered(month,column,secondary=None):
    keys=[column]+([secondary] if secondary else [])+['account_id']
    return month.sort_values(keys,ascending=[False]*(len(keys)-1)+[True]).index.to_list()

def hybrid_ids(risk_order,loss_order,slots,probability_share):
    if not 0 <= probability_share <= 100 or not 0 <= slots <= len(risk_order):
        raise ValueError('Invalid allocation or budget')
    risk_slots=int(slots*probability_share/100+.5)
    result=list(risk_order[:risk_slots]); selected=set(result)
    for i in loss_order:
        if len(result)>=slots:
            break
        if i not in selected:
            result.append(i)
            selected.add(i)
    return result

def hybrid_queue(frame,capacity,probability_share):
    flags=frame.index.to_series().map(lambda _:False).astype(bool)
    for _,month in frame.groupby('snapshot_date',sort=True):
        ids=hybrid_ids(ordered(month,'scenario_pd'),ordered(month,'estimated_loss'),
                       len(month)*capacity//100,probability_share)
        flags.loc[ids]=True
    return flags

def nondominated(points):
    return [p for p in points if not any(
        other['found']>=p['found'] and other['loss']>=p['loss']
        and (other['found']>p['found'] or other['loss']>p['loss'])
        for other in points)]

def case_data(frame, name):
    work=scenario(frame,name).reset_index(drop=True)
    losses=work.estimated_loss.to_numpy(); outcomes=work.event_90d.to_numpy(dtype=bool)
    months=[]
    for date,f in work.groupby('snapshot_date',sort=True):
        months.append(dict(n=len(f),name=date.strftime('%b %Y'),total=int(f.event_90d.sum()),
            loss=float(f.estimated_loss.sum()),rate=float(f.event_90d.mean()),
            base=float(f.pd90.mean()),stress=float(f.scenario_pd.mean()),
            dpd=ordered(f,'current_dpd','balance'),prob=ordered(f,'scenario_pd'),lossrank=ordered(f,'estimated_loss')))
    results={}
    for k in CAPACITIES:
        splits=[]
        for share in SPLITS:
            trail=[]; totals=[0]*10
            for m in months:
                n=m['n']*k//100
                old=m['dpd'][:n]; new=hybrid_ids(m['prob'],m['lossrank'],n,share)
                actual_old=set(i for i in old if outcomes[i]); actual_new=set(i for i in new if outcomes[i])
                same=len(actual_old & actual_new)
                row=[n,m['total'],len(actual_old),len(actual_new),
                     round(float(losses[old].sum())),round(float(losses[new].sum())),
                     same,len(actual_new)-same,len(actual_old)-same,
                     m['total']-len(actual_old | actual_new)]
                trail.append(row)
                totals=[a+b for a,b in zip(totals,row)]
            splits.append(dict(mix=share,slots=totals[0],events=totals[1],baseline=totals[2],
              found=totals[3],baselineLoss=totals[4],loss=totals[5],overlap=totals[6:10],months=trail))
        winners={p['mix'] for p in nondominated(splits)}
        for p in splits: p['efficient']=p['mix'] in winners
        results[k]=splits
    return dict(loss=round(sum(m['loss'] for m in months)),
                monthly=[dict(**{k:m[k] for k in ('n','name','total','rate','base','stress')},
                              loss=round(m['loss'])) for m in months],
                budgets=results)

def diagnostics(frame,reference):
    y=frame.event_90d
    model_scores=[dict(name=n,ap=round(float(average_precision_score(y,frame[col])),4),
                  brier=None if col=='current_dpd' else round(float(brier_score_loss(y,frame[col])),4))
                  for n,col in zip(MODEL_NAMES,('current_dpd','logistic_pd','raw_pd','pd90'))]
    calibration=[dict(pred=round(r.Predicted,5),observed=round(r.Observed,5),n=int(r.Accounts))
                 for r in reliability(frame).itertuples()]
    tmp=frame.assign(age=np.select([frame.tenure<6,frame.tenure<12,frame.tenure<24],
                                    ['3–5','6–11','12–23'],default='24–43'))
    vintages=sorted(tmp.vintage.unique())[-8:]
    heat={}
    for v in vintages:
        heat[v]=[]
        for age in ('3–5','6–11','12–23','24–43'):
            s=tmp[(tmp.vintage==v)&(tmp.age==age)]
            heat[v].append([int(len(s)),None if len(s)<30 else round(float(s.event_90d.mean()),4)])
    return dict(psi=round(drift_index(reference,frame),3), models=model_scores, bins=calibration, vintages=heat)

def export_lab():
    train,test,*_=run()
    data={}
    for product in ('All products',*PRODUCTS):
        f=test if product=='All products' else test[test['product']==product]
        ref=train if product=='All products' else train[train['product']==product]
        data[product]=dict(accounts=len(f),events=int(f.event_90d.sum()),
            cases={name:case_data(f,name) for name in SCENARIOS},diagnostics=diagnostics(f,ref))
    out=Path(__file__).with_name('lab-data.js')
    out.write_text('window.RISK_LAB='+json.dumps(data,separators=(',',':'),ensure_ascii=False)+';\n',encoding='utf-8')
    for p in data['All products']['cases']['Base']['budgets'][8][::5]:
        print('Default budget example:',p['mix'],p['found'],p['baseline'],p['slots'],p['loss'],p['overlap'])
if __name__=='__main__':
    export_lab()
