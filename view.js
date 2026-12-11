(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const fmt = x => Number(x).toLocaleString('en-IN');
  const pct = x => (100*x).toFixed(1)+'%';
  const money = x => x>=1e7 ? '₹'+(x/1e7).toFixed(2)+' Cr' : '₹'+(x/1e5).toFixed(2)+' L';
  const escape = str => String(str).replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
  const C={baseline:'#9d571e',current:'#304a9e',other:'#8292bb',grid:'#dbe2f4'};
  const table = (cols,rows,caption='',attrs=()=>'',css='') => '<table class="'+css+'">'+
     (caption?'<caption>'+escape(caption)+'</caption>':'')+'<thead><tr>'+
     cols.map(c=>'<th scope="col">'+escape(c)+'</th>').join('')+'</tr></thead><tbody>'+
     rows.map((r,i)=>'<tr'+attrs(i)+'><th scope="row">'+r[0]+'</th>'+
       r.slice(1).map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
  const views=['strategy','diagnostics','method'];
  const get = id => $(id).value;
  let csvBlob=null;
  function drawAxes({width=720,height=325,xLabel,yLabel,maxX,maxY,inside,aria}){
    const l=62,r=26,t=35,b=62, x=n=>l+n/maxX*(width-l-r), y=n=>height-b-n/maxY*(height-t-b);
    let axes='';
    for(let i=0;i<=4;i++){
      const yp=y(i*maxY/4), xp=x(i*maxX/4);
      axes+='<line x1="'+l+'" x2="'+(width-r)+'" y1="'+yp+'" y2="'+yp+'" stroke="'+C.grid+'"/>';
      axes+='<text x="'+(l-9)+'" y="'+(yp+4)+'" text-anchor="end">'+Math.round(i*maxY*25)+'%</text>';
      axes+='<text x="'+xp+'" y="'+(height-b+23)+'" text-anchor="middle">'+Math.round(i*maxX*25)+'%</text>';
    }
    const title='<text x="'+l+'" y="16">'+escape(yLabel)+'</text><text x="'+((l+width-r)/2)+'" y="'+(height-13)+'" text-anchor="middle">'+escape(xLabel)+'</text>';
    return '<svg role="img" aria-label="'+escape(aria)+'" viewBox="0 0 '+width+' '+height+'" style="font:14px system-ui;fill:#465674">'+axes+title+inside(x,y)+'</svg>';
  }
  const bound=x=>Math.min(1,Math.max(.2,Math.ceil(x/.2)*.2));
  function strategy(){
    if(!window.RISK_LAB)return;
    const product=get('product'), level=get('stress'), k=+get('capacity'), mix=+get('mix');
    const group=window.RISK_LAB[product], s=group.cases[level];
    const cases=s.budgets[k], p=cases.find(o=>o.mix===mix), delta=p.found-p.baseline;
    $('split').textContent=mix+'% probability';
    $('mix').setAttribute('aria-valuetext',mix+' percent of review slots reserved for highest probability');
    for(const btn of document.querySelectorAll('[data-mix]'))btn.setAttribute('aria-pressed',Number(btn.dataset.mix)===mix?'true':'false');
    $('layer-total').textContent=fmt(group.accounts);
    $('layer-slots').textContent=fmt(p.slots);
    $('layer-found').textContent=fmt(p.found);
    $('stack').classList.remove('refresh');
    requestAnimationFrame(()=>requestAnimationFrame(()=>$('stack').classList.add('refresh')));
    $('slots').textContent=fmt(p.slots);$('found').textContent=fmt(p.found);
    $('foundText').textContent='of '+fmt(p.events)+' later cases ('+pct(p.found/p.events)+')';
    $('quick').textContent=fmt(p.found)+' vs '+fmt(p.baseline)+' cases found';
    $('precision').textContent=pct(p.found/p.slots);
    $('coverage').textContent=pct(p.loss/s.loss);
    $('coverageText').textContent=money(p.loss)+' on the review list, not savings';
    $('takeaway').textContent='At the same '+fmt(p.slots)+' review slots, this policy flagged '+fmt(p.found)+
      ' of the '+fmt(p.events)+' accounts that later became seriously delinquent, versus '+fmt(p.baseline)+' using days past due'+
      (delta===0?'.':' ('+fmt(Math.abs(delta))+(delta>0?' more':' fewer')+').');
    $('context').textContent=fmt(group.accounts)+' accounts in the test period. '+(level==='Base'?
      'Modeled loss uses base assumptions.':level+' stress changes the assumptions, not the observed outcomes.');
    $('frontier').innerHTML=drawAxes({xLabel:'Share of modeled loss exposure covered',yLabel:'Share of later cases found',
      maxX:bound(Math.max(p.baselineLoss,...cases.map(o=>o.loss))/s.loss),
      maxY:bound(Math.max(p.baseline,...cases.map(o=>o.found))/p.events),
      aria:'Selected '+mix+' percent probability split found '+pct(p.found/p.events)+' of later cases and covered '+pct(p.loss/s.loss)+' of modeled loss. Exact values are below.',
      inside(x,y){
        const open=cases.filter(o=>o.efficient).sort((a,b)=>a.loss-b.loss), line='<polyline fill="none" stroke="#8fa6da" stroke-width="2" points="'+open.map(o=>x(o.loss/s.loss)+','+y(o.found/p.events)).join(' ')+'"/>';
        const dots=cases.filter(o=>o.mix!==mix).concat(p).map(o=>{
          const active=o.mix===mix;
          return '<circle cx="'+x(o.loss/s.loss)+'" cy="'+y(o.found/p.events)+'" r="'+(active?8:5)+'" fill="'+(active?C.current:C.other)+'" stroke="#fff" stroke-width="1.5"><title>'+o.mix+'% probability: '+pct(o.found/p.events)+' cases; '+pct(o.loss/s.loss)+' exposure</title></circle>';
        }).join('');
        const bx=x(p.baselineLoss/s.loss),by=y(p.baseline/p.events);
        return line+dots+'<path d="M '+bx+' '+(by-7)+' l 7 7 -7 7 -7 -7 z" fill="'+C.baseline+'"><title>Days-past-due baseline</title></path>';
      }});
    $('tradeText').textContent=p.efficient?
      'Among the tested splits, none improves both measures (or improves one while tying the other). This is a comparison on past synthetic outcomes, not a recommended setting.':
      'At least one tested split does at least as well on both measures and improves one. Compare the exact values before choosing.';
    $('splitTable').innerHTML=table(['Slots for probability','Cases found','Modeled exposure covered','Trade-off'],
      cases.map(o=>[o.mix+'%',pct(o.found/p.events),pct(o.loss/s.loss),o.efficient?'On trade-off boundary':'Outperformed on one or both measures']),
      'Same product, stress assumption, and monthly budget for every split.',i=>cases[i].mix===mix?' class="active"':'');
    $('overlap').innerHTML=['Both policies','Only your policy','Only baseline','Neither policy'].map((l,i)=>
      '<article><strong>'+fmt(p.overlap[i])+'</strong>'+l+'</article>').join('');
    $('monthly').innerHTML=table(['Month','Review slots','Later cases','Baseline found','Your policy found','Exposure on your list'],
      p.months.map((row,i)=>[s.monthly[i].name,fmt(row[0]),fmt(row[1]),fmt(row[2]),fmt(row[3]),money(row[5])]),
      'Historical holdout, grouped by review month. Exposure is simulated.');
    const csv=[['Product','Stress scenario','Monthly capacity percent','Probability slot share percent','Snapshot month',
          'Review slots','Observed later cases','Baseline found','Custom found','Baseline exposure INR','Custom exposure INR',
          'Found by both','Found only by custom','Found only by baseline','Found by neither'],
      ...p.months.map((row,i)=>[product,level,k,mix,s.monthly[i].name,...row])];
    if(csvBlob)URL.revokeObjectURL(csvBlob);
    csvBlob=URL.createObjectURL(new Blob([csv.map(r=>r.join(',')).join('\n')+'\n'],{type:'text/csv;charset=utf-8'}));
    $('csv').href=csvBlob;
  }
  function diagnostics(){
    if(!window.RISK_LAB)return;
    const scope=window.RISK_LAB[get('diag-product')], d=scope.diagnostics, ordered=d.models.slice().sort((a,b)=>b.ap-a.ap), best=ordered[0];
    $('modelSummary').textContent='On this holdout, '+best.name+' had the strongest ranking ('+
      best.ap.toFixed(3)+' average precision). The event rate was '+pct(scope.events/scope.accounts)+
      ', which is the expected average precision of a no-skill ranking.';
    $('models').innerHTML=table(['Ranking method','Average precision ↑','Brier loss ↓'],
      d.models.map(m=>[escape(m.name),m.ap.toFixed(3),m.brier===null?'Not applicable':m.brier.toFixed(3)]));
    const limit=bound(Math.max(...d.bins.flatMap(b=>[b.pred,b.observed])));
    $('calibration').innerHTML=drawAxes({width:530,height:300,xLabel:'Predicted event rate',yLabel:'Observed event rate',
      maxX:limit,maxY:limit,aria:'Calibration comparison for the selected product; values are available in the table below.',
      inside(x,y){return '<line x1="'+x(0)+'" x2="'+x(limit)+'" y1="'+y(0)+'" y2="'+y(limit)+'" stroke="#8997bb" stroke-dasharray="4 4"/>'+
        d.bins.map(b=>'<circle cx="'+x(b.pred)+'" cy="'+y(b.observed)+'" r="5" fill="'+C.current+'"><title>'+pct(b.pred)+' predicted, '+pct(b.observed)+' observed; '+b.n+' accounts</title></circle>').join('');}});
    $('calibrationTable').innerHTML=table(['Group','Predicted','Observed','Accounts'],
      d.bins.map((b,i)=>[String(i+1),pct(b.pred),pct(b.observed),fmt(b.n)]));
    $('psi').textContent='Stability index: '+d.psi.toFixed(3)+' for '+fmt(scope.accounts)+' held-out accounts.';
    $('forecast').innerHTML=table(['Month','Observed','Base prediction'],scope.cases.Base.monthly.map(m=>[m.name,pct(m.rate),pct(m.base)]));
    $('vintages').innerHTML='<table class="heat"><caption>Origination quarter × age at review</caption><thead><tr><th scope="col">Origination quarter</th>'+
      ['3–5 mo.','6–11 mo.','12–23 mo.','24–43 mo.'].map(m=>'<th scope="col">'+m+'</th>').join('')+
      '</tr></thead><tbody>'+Object.entries(d.vintages).reverse().map(([v,arr])=>'<tr><th scope="row">'+escape(v)+'</th>'+
      arr.map(([n,r])=>r===null?'<td title="Fewer than 30 accounts">—</td>':
      '<td style="background:rgba(48,74,158,'+(Math.min(r/.35,1)*.32+.035).toFixed(2)+')" title="'+n+' accounts">'+pct(r)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
  }
  function route(){
    const h=location.hash.slice(1), key=views.includes(h)?h:'strategy';
    for(const id of views)$(id).hidden=id!==key;
    for(const a of document.querySelectorAll('.nav a')){
      if(a.hash==='#'+key)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
    }
    if(key==='diagnostics')diagnostics();
  }
  for(const id of ['product','capacity','stress'])$(id).addEventListener('change',()=>{
    if(id==='product')$('diag-product').value=get('product');strategy();
  });
  $('mix').addEventListener('input',strategy);
  for(const b of document.querySelectorAll('[data-mix]'))b.addEventListener('click',()=>{$('mix').value=b.dataset.mix;strategy();});
  $('diag-product').addEventListener('change',diagnostics);
  $('depth').addEventListener('click',()=>{
    const isOpen=$('scene').classList.toggle('expanded');
    $('depth').setAttribute('aria-pressed',String(isOpen));
    $('depth').textContent=isOpen?'Reset depth':'Explore depth';
  });
  window.addEventListener('hashchange',route);
  for(const a of document.querySelectorAll('.nav a'))a.addEventListener('click',()=>{if(a.hash===location.hash)route();});
  strategy();route();
})();
