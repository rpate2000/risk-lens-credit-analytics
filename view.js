(() => {
  const $ = id => document.getElementById(id);
  const pct = x => (100*x).toFixed(1)+'%';
  const num = x => x.toLocaleString('en-IN');
  const money = x => x >= 1e7 ? '₹'+(x/1e7).toFixed(2)+' Cr' : '₹'+(x/1e5).toFixed(2)+' L';
  const colors = ['#8f5512','#176b5a','#3e5494'];
  const cap = [4,8,12,16,20];
  function render(){
    const segment=window.RISK_DATA[$('product').value];
    const level=$('case').value;
    const data=segment.cases[level];
    const k=parseInt($('capacity').value,10);
    const now=data.curves[k];
    $('accounts').textContent=num(segment.count); $('rate').textContent=pct(segment.rate);
    $('loss').textContent=money(data.loss); $('slots').textContent=num(now[0].Reviews);
    $('policies').innerHTML=now.map((p,i)=>'<article class="policy" style="--c:'+colors[i]+'"><h3>'+p.Policy+'</h3><strong>'+pct(p.Recall)+'</strong><p>of events flagged · '+p['Events flagged']+' accounts</p><p>'+pct(p.Precision)+' review precision</p><p>'+money(p['Modeled loss exposure flagged'])+' modeled exposure flagged</p></article>').join('');
    const delta=100*(now[2].Recall-now[0].Recall);
    const ci=data.interval.map(x=>(x*100).toFixed(1));
    $('interpretation').textContent='Loss-ranked recall vs. days past due: '+(delta>=0?'+':'')+delta.toFixed(1)+' percentage points.'+
      (k===8?' Fixed-queue 95% interval: '+ci.join(' to ')+' pp.':'')+
      (level==='Base'?'':' Observed events stay fixed under stress.');
    const X=n=>62+(n-4)*34, Y=n=>180-n*146;
    const rule='<line x1="'+X(k)+'" x2="'+X(k)+'" y1="24" y2="180" stroke="#80948a" stroke-dasharray="4 4"/>';
    const grid=[0,.25,.5,.75,1].map(y=>'<line x1="58" x2="612" y1="'+Y(y)+'" y2="'+Y(y)+'" stroke="#d6e0d9"/><text x="53" y="'+(Y(y)+4)+'" text-anchor="end">'+(100*y)+'%</text>').join('');
    const ticks=cap.map(x=>'<text x="'+X(x)+'" y="203" text-anchor="middle">'+x+'%</text>').join('');
    const curves=now.map((p,i)=>'<polyline fill="none" stroke="'+colors[i]+'" stroke-width="3" points="'+cap.map(x=>X(x)+','+Y(data.curves[x][i].Recall)).join(' ')+'"/>'+
      cap.map(x=>'<circle fill="'+colors[i]+'" cx="'+X(x)+'" cy="'+Y(data.curves[x][i].Recall)+'" r="'+(k===x?5:3)+'"><title>'+p.Policy+': '+pct(data.curves[x][i].Recall)+' recall at '+x+'% capacity</title></circle>').join('')).join('');
    $('plot').innerHTML='<svg viewBox="0 0 625 232" aria-hidden="true" style="font:13px system-ui;fill:#435951">'+grid+ticks+rule+curves+'<text x="328" y="226" text-anchor="middle">Monthly review capacity</text></svg>';
    $('plot').setAttribute('aria-label', 'Event recall at '+k+' percent capacity: '+now.map(p=>p.Policy+' '+pct(p.Recall)).join(', ')+'.');
    $('legend').innerHTML=now.map((p,i)=>'<span class="legend-item"><i style="--c:'+colors[i]+'"></i>'+p.Policy+'</span>').join('');
  }
  for(const id of ['product','case','capacity']) $(id).addEventListener('change',render);
  render();
})();
