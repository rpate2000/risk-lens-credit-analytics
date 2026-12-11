"""Risk Lens: front end built with Streamlit and Plotly, not hand-coded HTML."""
import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sklearn.metrics import precision_recall_curve
from risk import (run, scenario, queue, policy_card, paired_interval, reliability,
                  drift_index, POLICIES, SCENARIOS, PRODUCTS, CAPACITY)

st.set_page_config(page_title='Risk Lens | Credit Early Warning',page_icon='📉',layout='wide')
from lab import hybrid_queue, SPLITS

INK='#172922'; TEAL='#19776c'; GOLD='#a86718'; MUTED='#506b60'
SERIES=[GOLD,TEAL,'#3c5792']

@st.cache_data(show_spinner='Building the time-split backtest…')
def load():
    return run()

@st.cache_data
def confidence(frame,capacity):
    return paired_interval(frame,capacity)

def money(n):
    if n>=1e7: return f'₹{n/1e7:,.2f} Cr'
    return f'₹{n/1e5:,.2f} L'

def style(fig,height=365):
    fig.update_layout(template='plotly_white',height=height,margin=dict(l=12,r=12,t=25,b=20),
        paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family='Inter, Arial, sans-serif',color=INK,size=13),
        legend=dict(orientation='h',y=-.21,x=0,title=None),
        colorway=SERIES,hoverlabel=dict(bgcolor='#ffffff',font_color=INK))
    fig.update_xaxes(showgrid=False,automargin=True,zeroline=False)
    fig.update_yaxes(gridcolor='#dce7e1',automargin=True,zeroline=False)
    return fig

def chart(fig,key,height=365):
    st.plotly_chart(style(fig,height),use_container_width=True,
                    config={'displaylogo':False,'responsive':True,'modeBarButtonsToRemove':['lasso2d','select2d']},key=key)

def overview(train,base,work,product,stress):
    st.subheader('Deterioration, not just a bigger balance')
    st.caption('Observed points are labeled by snapshot month. The next 90 days determine the outcome.')
    month=work.groupby('snapshot_date').agg(Observed=('event_90d','mean'),
        Calibrated=('pd90','mean'),Scenario=('scenario_pd','mean'))
    fig=go.Figure()
    for label,color in [('Observed',INK),('Calibrated',TEAL),('Scenario',GOLD)]:
        if label=='Scenario' and stress=='Base': continue
        fig.add_scatter(x=month.index,y=month[label],name=label,mode='lines+markers',
                        line=dict(color=color,width=3,dash='dash' if label=='Scenario' else 'solid'),
                        hovertemplate='%{x|%b %Y} · %{y:.1%}<extra>%{fullData.name}</extra>')
    fig.update_yaxes(title='90-day event rate',tickformat='.0%',rangemode='tozero')
    fig.update_xaxes(dtick='M1',tickformat='%b %Y')
    chart(fig,'monthly')
    left,right=st.columns([3,2])
    with left:
        st.subheader('Vintage × months on book')
        st.caption('Observed 90-day serious delinquency by origination vintage and age. Cells below 30 accounts are hidden.')
        data=base.assign(Age=pd.cut(base.tenure,[2,5,11,23,43],labels=['3–5','6–11','12–23','24–43']))
        data=data[data.vintage>=sorted(data.vintage.unique())[-11]]
        cells=data.groupby(['vintage','Age'],observed=True).event_90d.agg(['mean','size']).reset_index()
        cells.loc[cells['size']<30,'mean']=np.nan
        z=cells.pivot(index='vintage',columns='Age',values='mean').sort_index(ascending=False)
        count=cells.pivot(index='vintage',columns='Age',values='size').reindex(index=z.index,columns=z.columns)
        f=go.Figure(go.Heatmap(z=z.to_numpy(),x=z.columns.astype(str),y=z.index,customdata=count.to_numpy(),
          colorscale=[[0,'#e6f0eb'],[.5,'#62a69a'],[1,'#184e46']],hoverongaps=False,
          colorbar=dict(tickformat='.0%',thickness=12),hovertemplate='%{y} · %{x} months<br>Event rate: %{z:.1%}<br>Accounts: %{customdata}<extra></extra>'))
        chart(f,'vintage',368)
    with right:
        st.subheader('Score distribution shift')
        reference=train if product=='All products' else train[train['product']==product]
        st.metric('Population stability index',f'{drift_index(reference,base):.3f}')
        st.caption('Compares holdout score bins with the training distribution. This flags a change in mix, not its cause.')
        g=go.Figure()
        for name,df,color in [('Train',reference,MUTED),('Holdout',base,TEAL)]:
            g.add_histogram(x=df.pd90,name=name,histnorm='probability',opacity=.62,
                            marker_color=color,xbins=dict(start=0,end=1,size=.04))
        g.update_layout(barmode='overlay')
        g.update_xaxes(title='Calibrated 90-day probability',tickformat='.0%')
        g.update_yaxes(title='Share of accounts',tickformat='.0%')
        chart(g,'drift',270)

def strategy(base,work,capacity,product,stress):
    st.subheader('One budget, three ways to build the queue')
    results=pd.DataFrame([policy_card(work,capacity,p) for p in POLICIES])
    d=results.iloc[2]['Recall']-results.iloc[0]['Recall']
    b=results.iloc[2]['Modeled loss exposure flagged']-results.iloc[0]['Modeled loss exposure flagged']
    lower,upper=confidence(work,capacity)
    x,y,z=st.columns(3)
    x.metric('Loss exposure vs DPD: recall',f'{d*100:+.1f} pp')
    y.metric('Additional modeled exposure flagged',('+' if b>=0 else '−')+money(abs(b)))
    z.metric('95% recall difference interval',f'{lower*100:+.1f} to {upper*100:+.1f} pp')
    st.caption('Interval resamples accounts within each month with queues fixed. It excludes model retraining and future shifts. Exposure flagged is not savings.')
    st.dataframe(results,hide_index=True,use_container_width=True,column_config={
        'Recall':st.column_config.NumberColumn(format='percent'),
        'Precision':st.column_config.NumberColumn(format='percent'),
        'Modeled loss exposure flagged':st.column_config.NumberColumn('Modeled exposure flagged (₹)',format='localized')
    })
    sweep=pd.DataFrame([dict(policy_card(work,k,p),Capacity=k)
                        for k in [2,4,6,8,10,12,15,20] for p in POLICIES])
    fig=px.line(sweep,x='Capacity',y='Recall',color='Policy',markers=True,color_discrete_sequence=SERIES,
                labels={'Capacity':'Accounts reviewed each month (%)','Recall':'Holdout events flagged'})
    fig.add_vline(x=capacity,line_dash='dash',line_color='#74897e')
    fig.update_yaxes(tickformat='.0%',rangemode='tozero')
    chart(fig,'frontier')
    st.subheader('Build a blended queue')
    st.caption('Reserve a share of monthly review slots for highest probability, then fill the rest by modeled loss without duplicates.')
    mix=st.select_slider('Slots reserved for highest probability first (%)', options=list(SPLITS),value=50)
    hybrid=hybrid_queue(work,capacity,mix)
    baseline=queue(work,capacity,'Days past due')
    event=work.event_90d.astype(bool)
    new_only=int((event & hybrid & ~baseline).sum())
    old_only=int((event & baseline & ~hybrid).sum())
    selected_count=int((event & hybrid).sum())
    st.info(f'At the same {hybrid.sum():,} slots, your policy flagged {selected_count:,} of {event.sum():,} later cases versus {(event & baseline).sum():,} for days past due. It found {new_only:,} cases the baseline missed, and missed {old_only:,} that the baseline found.')
    base_count=int((event & baseline).sum())
    st.markdown('**How your policy gets to its total**')
    waterfall=go.Figure(go.Waterfall(
        x=['Days past due','Baseline-only cases missed','New cases found','Your policy'],
        measure=['absolute','relative','relative','total'],y=[base_count,-old_only,new_only,0],
        text=[str(base_count),f'−{old_only}' if old_only else '0',f'+{new_only}' if new_only else '0',str(selected_count)],
        textposition='outside', connector=dict(line=dict(color='#8796b5',dash='dash')),
        decreasing=dict(marker=dict(color='#a35b27')), increasing=dict(marker=dict(color='#177267')),
        totals=dict(marker=dict(color='#304a9e')),
        hovertemplate='%{x}: %{text}<extra></extra>'))
    waterfall.update_yaxes(title='Later delinquency cases',range=[0,max(base_count,selected_count)*1.18+2])
    chart(waterfall,'hybrid-waterfall',322)
    st.markdown('**Baseline vs. your policy, by month**')
    evidence=pd.DataFrame({'Month':work.snapshot_date,
        'Days past due':(event & baseline).astype(int),'Your policy':(event & hybrid).astype(int)})
    monthly=evidence.groupby('Month').sum().sort_index(ascending=False)
    month_labels=monthly.index.strftime('%b %Y')
    f=go.Figure()
    for month, row in zip(month_labels, monthly.itertuples(index=False,name=None)):
        f.add_scatter(x=list(row),y=[month,month],mode='lines',line=dict(color='#bcc8da',width=3),
                      showlegend=False,hoverinfo='skip')
    for name,color,symbol in [('Days past due','#66758c','circle-open'),('Your policy','#304a9e','circle')]:
        f.add_scatter(x=monthly[name],y=month_labels,mode='markers',name=name,
            marker=dict(color=color,symbol=symbol,size=11, line=dict(width=2)),
            hovertemplate='%{y}: %{x} cases<extra>%{fullData.name}</extra>')
    f.update_xaxes(rangemode='tozero',title='Later cases flagged')
    f.update_yaxes(type='category')
    chart(f,'hybrid-monthly',292)
    dots=[]
    for share in SPLITS:
        selected=hybrid_queue(work,capacity,share)
        dots.append({'Probability slots':share,'Cases found':float((event & selected).sum()/event.sum()),
                     'Exposure covered':float(work.loc[selected,'estimated_loss'].sum()/work.estimated_loss.sum())})
    comparison=pd.DataFrame(dots)
    fig=px.scatter(comparison,x='Exposure covered',y='Cases found',hover_data=['Probability slots'],
                   color=comparison['Probability slots'].eq(mix).map({True:'Your split',False:'Other splits'}),
                   color_discrete_map={'Your split':TEAL,'Other splits':MUTED})
    fig.add_scatter(x=[work.loc[baseline,'estimated_loss'].sum()/work.estimated_loss.sum()],
                    y=[(event & baseline).sum()/event.sum()],mode='markers',name='Days past due',
                    marker=dict(color=GOLD,symbol='diamond',size=10))
    fig.update_xaxes(tickformat='.0%')
    fig.update_yaxes(tickformat='.0%')
    chart(fig,'hybrid-frontier')
    st.caption('Each point uses the same monthly budget. The frontier is descriptive, not a proven optimal policy.')
    st.subheader('Review shortlist')
    mode=st.radio('Ranking rule',['Your blended policy',*POLICIES],horizontal=True)
    chosen=hybrid if mode=='Your blended policy' else queue(work,capacity,mode)
    q=work.loc[chosen,['account_id','snapshot_date','product','current_dpd',
                                        'scenario_pd','balance','estimated_loss']].copy()
    q=q.sort_values(['snapshot_date',{'Days past due':'current_dpd','Probability':'scenario_pd',
                                      'Loss exposure':'estimated_loss','Your blended policy':'estimated_loss'}[mode]],ascending=False)
    q.columns=['Synthetic account','Snapshot','Product','Days past due','90-day probability','Balance (₹)','Modeled loss (₹)']
    st.dataframe(q,hide_index=True,use_container_width=True,height=276,column_config={
        'Snapshot':st.column_config.DateColumn(format='MMM YYYY'),
        '90-day probability':st.column_config.NumberColumn(format='percent')})
    st.download_button('Download review shortlist (CSV)',q.to_csv(index=False).encode(),'risk-lens-review-queue.csv','text/csv')
    if stress!='Base':
        st.info('Changing stress assumptions recomputes modeled exposure and ranking. Observed holdout events remain unchanged; the stress scenario was not observed.')

def validation(base,metrics,importance):
    st.subheader('Validation: does the ranking work, and are probabilities usable?')
    st.caption('Model comparisons and feature reliance use the full held-out portfolio. Charts below follow the selected product.')
    st.dataframe(metrics,hide_index=True,use_container_width=True,column_config={
        c:st.column_config.NumberColumn(format='%.4f') for c in metrics.columns[1:]})
    a,b=st.columns(2)
    with a:
        st.markdown('**Reliability by predicted-risk decile**')
        r=reliability(base)
        high=max(r.Predicted.max(),r.Observed.max())*1.08
        f=go.Figure()
        f.add_scatter(x=[0,high],y=[0,high],name='Perfect calibration',mode='lines',
                      line=dict(color=MUTED,dash='dash'))
        f.add_scatter(x=r.Predicted,y=r.Observed,name='Holdout deciles',mode='markers+lines',
                      marker=dict(size=10,color=TEAL),customdata=r.Accounts,
                      hovertemplate='Predicted %{x:.1%}<br>Observed %{y:.1%}<br>%{customdata} accounts<extra></extra>')
        f.update_xaxes(title='Mean predicted risk',tickformat='.0%',range=[0,high])
        f.update_yaxes(title='Observed rate',tickformat='.0%',range=[0,high])
        chart(f,'calibration')
    with b:
        st.markdown('**Precision–recall by ranking method**')
        f=go.Figure()
        for p,l,c in [('pd90','Boosted trees',TEAL),('logistic_pd','Logistic', '#3c5792'),
                       ('current_dpd','Days past due',GOLD)]:
            precision,recall,_=precision_recall_curve(base.event_90d,base[p])
            f.add_scatter(x=recall,y=precision,name=l,line=dict(color=c,width=2),
                          hovertemplate='Recall %{x:.1%}<br>Precision %{y:.1%}<extra>%{fullData.name}</extra>')
        f.add_hline(y=base.event_90d.mean(),line_dash='dot',line_color=MUTED)
        f.update_xaxes(title='Recall',tickformat='.0%')
        f.update_yaxes(title='Precision',tickformat='.0%')
        chart(f,'precision-recall')
    st.info('On the full holdout the logistic benchmark ranked better than boosted trees. The calibrated tree is the demonstration policy, not a production recommendation. Calibration also failed to improve holdout Brier loss.')
    st.markdown('**Feature reliance: drop in average precision after shuffling**')
    names={'util_now':'Utilization','util_change':'Utilization change','current_dpd':'Days past due',
           'paid_share_3m':'Payment share (3m)','late_months':'Late months','tenure':'Months on book','balance':'Balance'}
    f=px.bar(importance,x='AP decrease',y=importance.Feature.map(names),orientation='h',
             color_discrete_sequence=[TEAL])
    f.update_yaxes(title=None)
    chart(f,'reliance',310)
    st.caption('Four permutations per feature. Correlated features can share signal. This is not causal or an account-level explanation.')

def methodology():
    st.subheader('What this demonstration can and cannot support')
    st.markdown("""
**Decision.** A servicing team can manually review only a fixed percentage of eligible accounts per month.
The study compares sorting by days past due, predicted event probability, or modeled loss exposure.
The queue is a review aid, never an approval, denial, or automated collection decision.

**Data and labels.** 32,400 unique synthetic accounts, one snapshot per account. Three monthly observations
precede or coincide with the snapshot. A synthetic first serious-delinquency event is counted only in the next 90 days.
This is a cross-sectional simulation, not a longitudinal borrower panel. No customer data or employer metrics are used.

**Validation design.** Train January 2023–December 2024, calibrate April–May 2025, and test August–December 2025.
Two gaps prevent 90-day training and calibration labels crossing the next segment. Outcome records are isolated from the features.
Calibration uses a sigmoid fitted on the calibration period only. Brier loss assesses probability error; average precision evaluates rankings for an uncommon event.

**Stress design.** Moderate stress multiplies probability odds by 1.5 and adds 6 percentage points to loss-given-event;
severe stress uses 2.1 and 12 points. Current balance is an exposure proxy. This is a sensitivity analysis,
not an estimate of realized loss, capital, provision, recoveries or the causal benefit of outreach.

**Next step before production.** Validate on representative real data, strengthen out-of-time and policy validation,
add fairness and explanation reviews appropriate to the product and jurisdiction, and pilot with human oversight.
""")

def main():
    train,test,metrics,importance=load()
    st.caption('PORTFOLIO RESEARCH    /    CREDIT OPERATIONS    /    SYNTHETIC DATA')
    st.title('Risk Lens')
    st.markdown('**Which accounts should a servicing team review first when capacity is limited?**')
    st.caption('An early-warning case study · 90-day outcome · August–December 2025 holdout')
    a,b,c=st.columns(3)
    product=a.selectbox('Product', ['All products']+PRODUCTS)
    capacity=b.slider('Monthly review capacity (%)',2,20,CAPACITY)
    stress=c.selectbox('Stress scenario',list(SCENARIOS))
    base = test if product=='All products' else test[test['product']==product]
    work=scenario(base,stress)
    a,b,c,d=st.columns(4)
    a.metric('Holdout accounts',f'{len(base):,}')
    b.metric('Observed event rate',f'{base.event_90d.mean():.1%}')
    c.metric('Modeled loss exposure',money(work.estimated_loss.sum()))
    d.metric('Review slots',f'{queue(work,capacity,"Loss exposure").sum():,}')
    st.divider()
    tab=st.radio('Explore dashboard',['Portfolio pulse','Review strategy','Model validation','Methodology'],
                 horizontal=True,label_visibility='collapsed')
    if tab=='Portfolio pulse': overview(train,base,work,product,stress)
    elif tab=='Review strategy': strategy(base,work,capacity,product,stress)
    elif tab=='Model validation': validation(base,metrics,importance)
    else: methodology()

if __name__=='__main__':
    main()
