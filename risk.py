"""Reproducible credit risk research; no real accounts or lending decisions."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

FEATURES = ['util_now','util_change','current_dpd','paid_share_3m','late_months','tenure','balance']
PRODUCTS = ['Personal loan', 'Credit card', 'Consumer finance']
POLICIES = ['Days past due', 'Probability', 'Loss exposure']
SCENARIOS = {'Base': (1.0, 0.0), 'Moderate': (1.5, .06), 'Severe': (2.1, .12)}
LGD = {'Personal loan': .53, 'Credit card': .72, 'Consumer finance': .60}
AS_OF = pd.Timestamp('2026-04-01')
CAPACITY = 8
SEED = 714

def sigmoid(x):
    return 1 / (1 + np.exp(-x))

def logit(p):
    p = np.clip(np.asarray(p), 1e-7, 1-1e-7)
    return np.log(p / (1-p))

def simulate(seed=SEED, per_month=900):
    rng = np.random.default_rng(seed)
    dates = pd.date_range('2023-01-01', '2025-12-01', freq='MS').repeat(per_month)
    mi = np.repeat(np.arange(36), per_month)
    n = len(dates)
    ids = np.array([f'SYN-{i+1:05}' for i in range(n)])
    product = rng.choice(PRODUCTS,n,p=[.40,.38,.22])
    tenure = rng.integers(3,44,n)
    base = rng.normal(0,1,n)
    frag = rng.normal(0,1,n)
    drift = np.maximum(mi-27,0)*.038
    utilization = np.clip(.51+.13*base+.09*frag+drift+
                          .04*(product=='Credit card')+rng.normal(0,.065,n), .03,.99)
    movement = rng.normal(.035,.112,n)+.09*frag+.18*drift
    dpd = np.clip(np.rint(9+7*frag+5*base+rng.normal(0,10,n)+6*drift),0,59).astype(int)
    paid = np.clip(.91-.095*frag-.075*base-.1*drift+rng.normal(0,.065,n),.22,1)
    balance = np.rint(np.clip(np.exp(11.25+.52*base+.60*(product=='Personal loan')
                                    -.32*(product=='Consumer finance')+rng.normal(0,.7,n)),4e3,1.8e6))
    snapshots = pd.DataFrame(dict(account_id=ids,snapshot_date=dates.strftime('%Y-%m-%d'),
                                  product=product,tenure=tenure,balance=balance))
    snapshots['vintage'] = [(d-pd.DateOffset(months=int(m))).to_period('Q').strftime('%YQ%q')
                            for d,m in zip(dates,tenure)]
    series = []
    for k in [2,1,0]:
        series.append(pd.DataFrame(dict(account_id=ids,
            observed_on=(dates-pd.DateOffset(months=k)).strftime('%Y-%m-%d'),
            utilization=np.clip(utilization-movement*k/2 + (rng.normal(0,.02,n) if k else 0),.01,.99),
            dpd=np.clip(dpd-np.rint(rng.normal(3*k,5,n) if k else np.zeros(n)),0,59),
            paid_share=np.clip(paid+rng.normal(0,.03,n),.1,1))))
    observations = pd.concat(series,ignore_index=True)
    prob = sigmoid(-4.05 + 1.32*base + .41*frag + 1.12*(utilization>.72)*(movement>.14)
                   + .027*dpd + .56*(tenure<10) + 1.25*drift
                   + .22*np.sin(mi*2*np.pi/12))
    onset = rng.random(n)<prob
    event_dates = (dates + pd.to_timedelta(rng.integers(1,91,n),unit='d')).strftime('%Y-%m-%d')
    events = pd.DataFrame(dict(account_id=ids[onset],event_date=event_dates[onset]))
    return snapshots,observations,events

def features(snapshots,observations,events):
    if (pd.to_datetime(snapshots.snapshot_date)+pd.Timedelta(days=90)>AS_OF).any():
        raise ValueError('A snapshot has incomplete label follow-up.')
    query = Path(__file__).with_name('asof_features.sql').read_text()
    with sqlite3.connect(':memory:') as db:
        for name,frame in zip(('snapshots','observations','events'),(snapshots,observations,events)):
            frame.to_sql(name,db,index=False)
        db.executescript('CREATE INDEX idx_obs ON observations(account_id,observed_on);'
                         'CREATE INDEX idx_events ON events(account_id,event_date); CREATE UNIQUE INDEX idx_snap ON snapshots(account_id); ANALYZE;')
        f = pd.read_sql_query(query,db)
    f['snapshot_date'] = pd.to_datetime(f.snapshot_date)
    return f

def split(f):
    train = f[f.snapshot_date<'2025-01-01'].copy()
    calibration = f[f.snapshot_date.between('2025-04-01','2025-05-01')].copy()
    test = f[f.snapshot_date>='2025-08-01'].copy()
    gap = pd.Timedelta(days=90)
    assert train.snapshot_date.max()+gap < calibration.snapshot_date.min()
    assert calibration.snapshot_date.max()+gap < test.snapshot_date.min()
    return train,calibration,test

def model_scores(y,p):
    return {'ROC AUC': roc_auc_score(y,p),'Average precision': average_precision_score(y,p),
            'Brier loss': brier_score_loss(y,p)}

def evaluate(f):
    train,cal,test = split(f)
    X = train[FEATURES]
    y = train.event_90d
    logistic = make_pipeline(StandardScaler(),LogisticRegression(max_iter=400)).fit(X,y)
    trees = HistGradientBoostingClassifier(max_iter=120,learning_rate=.055,max_leaf_nodes=15,
                                         l2_regularization=2,random_state=SEED).fit(X,y)
    platt = LogisticRegression(C=100).fit(
        logit(trees.predict_proba(cal[FEATURES])[:,1]).reshape(-1,1),cal.event_90d)
    def score(frame):
        return platt.predict_proba(logit(trees.predict_proba(frame[FEATURES])[:,1]).reshape(-1,1))[:,1]
    test['pd90'] = score(test)
    train['pd90'] = score(train)
    test['logistic_pd'] = logistic.predict_proba(test[FEATURES])[:,1]
    test['raw_pd'] = trees.predict_proba(test[FEATURES])[:,1]
    metrics = pd.DataFrame({
        'Portfolio base rate': model_scores(test.event_90d,np.full(len(test),y.mean())),
        'Days past due': {'ROC AUC':roc_auc_score(test.event_90d,test.current_dpd),
            'Average precision':average_precision_score(test.event_90d,test.current_dpd),'Brier loss':np.nan},
        'Logistic benchmark': model_scores(test.event_90d,test.logistic_pd),
        'Boosted trees (raw)': model_scores(test.event_90d,test.raw_pd),
        'Boosted trees (calibrated)': model_scores(test.event_90d,test.pd90)
    }).T.rename_axis('Method').reset_index()
    ref = average_precision_score(test.event_90d,test.pd90)
    rng=np.random.default_rng(SEED)
    importance=[]
    for col in FEATURES:
        deltas=[]
        for _ in range(4):
            sample=test[FEATURES].copy()
            sample[col]=rng.permutation(sample[col].to_numpy())
            deltas.append(ref-average_precision_score(test.event_90d,score(sample)))
        importance.append((col,float(np.mean(deltas))))
    return train,test,metrics,pd.DataFrame(importance,columns=['Feature','AP decrease']).sort_values('AP decrease')

def scenario(f,name='Base'):
    odds,extra = SCENARIOS[name]
    data = f.copy()
    data['scenario_pd'] = sigmoid(logit(data.pd90)+np.log(odds))
    data['lgd'] = np.minimum(.95,data['product'].map(LGD)+extra)
    data['estimated_loss'] = data.scenario_pd*data.lgd*data.balance
    return data

def queue(f,share,policy):
    if policy not in POLICIES or not 0<=share<=100:
        raise ValueError('Unknown policy or capacity.')
    by = {'Days past due':['current_dpd','balance'],
          'Probability':['scenario_pd'], 'Loss exposure':['estimated_loss']}[policy]
    flags = pd.Series(False,index=f.index,dtype=bool)
    for _, month in f.groupby('snapshot_date',sort=True):
        n = int(len(month)*share/100)
        idx = month.sort_values(by+['account_id'],ascending=[False]*len(by)+[True]).index[:n]
        flags.loc[idx]=True
    return flags

def policy_card(f,share,policy):
    flags = queue(f,share,policy)
    event=f.event_90d.astype(bool)
    total = int(event.sum())
    caught = int((flags & event).sum())
    return {'Policy':policy,'Reviews':int(flags.sum()),'Events flagged':caught,
            'Recall':caught/max(total,1),'Precision':caught/max(flags.sum(),1),
            'Modeled loss exposure flagged':float(f.loc[flags,'estimated_loss'].sum())}

def paired_interval(f,share,reps=550):
    """Conditional paired bootstrap: fixed queues, account resampling within months."""
    rng = np.random.default_rng(SEED)
    a = queue(f,share,'Loss exposure')
    b = queue(f,share,'Days past due')
    event=f.event_90d.astype(bool).to_numpy()
    dif=(a.astype(int)-b.astype(int)).to_numpy()*event
    num=np.zeros(reps); den=np.zeros(reps)
    for _, positions in f.groupby('snapshot_date').indices.items():
        sampled=rng.choice(positions,(reps,len(positions)),replace=True)
        num += dif[sampled].sum(axis=1)
        den += event[sampled].sum(axis=1)
    return np.quantile(num/np.maximum(den,1),[.025,.975])

def reliability(f):
    bins = pd.qcut(f.pd90,10,duplicates='drop')
    return f.groupby(bins,observed=True).agg(Predicted=('pd90','mean'),
                   Observed=('event_90d','mean'),Accounts=('event_90d','size')).reset_index(drop=True)

def drift_index(train,test):
    cuts=np.unique(np.quantile(train.pd90,np.linspace(0,1,11)))
    cuts=np.r_[-np.inf,cuts[1:-1],np.inf]
    refs=np.histogram(train.pd90,cuts)[0]+.5
    acts=np.histogram(test.pd90,cuts)[0]+.5
    a,b = acts/acts.sum(),refs/refs.sum()
    return float(np.sum((a-b)*np.log(a/b)))

def run(per_month=900):
    return evaluate(features(*simulate(per_month=per_month)))
