/* analytics.js: dashboard (live data only), explainable AI and forecast. */
let charts=[],dashAll=null,lastDash=null;
const PAL=['#0f9d9a','#0b2545','#38bdf8','#f59e0b','#6366f1','#ec4899','#22c55e','#dc2626'];
const sd=()=>$('#dd').value||'all';
function mk(id,type,labels,data,label,colors){if(typeof Chart=='undefined'||!$(id))return;charts.push(new Chart($(id),{type,data:{labels,datasets:[{label,data,backgroundColor:colors||PAL,borderColor:'#0f9d9a',tension:.3}]},options:{responsive:true,plugins:{title:{display:true,text:label},legend:{display:type=='doughnut'}}}}))}
async function renderDash(){const sel=sd(),n=+$('#dr').value||12;charts.forEach(c=>c.destroy());charts=[];
const r=await apiGet(`/api/dashboard?destination=${sel}&months=${n}`);
if(!r){$('#dstatus').textContent=t('offline_banner');['#dstats','#recs','#xai'].forEach(s=>$(s).innerHTML='');return}
if(sel!=sd())return;lastDash=r;
const pd=r.per_destination,avg=k=>Math.round(pd.reduce((s,a)=>s+a[k],0)/pd.length),fm=x=>x.toLocaleString('en-IN'),
worst=['High','Medium','Low'].find(x=>pd.some(a=>a.risk_level==x))||'Low',total=r.arrivals.reduce((a,b)=>a+b,0),last=r.months[r.months.length-1];
$('#dstatus').textContent=`Live from the server. Arrivals come from the anonymised Kaggle dataset profiles (not counts of the real places). Demand, readiness, sustainability and risk are AI model outputs. The destination list and categories are real.`;
$('#dstats').innerHTML=[[fm(total),`Total arrivals (dataset ${r.year}, profiles)`],[fm(pd.reduce((s,a)=>s+a.predicted_arrivals,0)),`AI-predicted demand (${last})`],[fm(pd.reduce((s,a)=>s+a.available_hotel_rooms,0))+' rooms','Accommodation capacity (profile)'],
[avg('readiness_score')+'/100','Infrastructure readiness'],[avg('transport_reliability_score')+'/100','Transport reliability'],[avg('sustainability_score')+'/100','Sustainability'],[riskTag(worst),'Overcrowding risk (AI estimate)']].map(x=>`<div class="stat"><b>${x[0]}</b>${esc(x[1])}</div>`).join('');
mk('#c1','line',r.months,r.arrivals,`Monthly tourist arrivals (dataset ${r.year})`);
if(!dashAll)dashAll=await apiGet('/api/dashboard?destination=all&months=1');
if(dashAll)mk('#c2','bar',dashAll.per_destination.map(a=>(dest(a.destination)||{name:a.destination}).name),dashAll.per_destination.map(a=>a.predicted_arrivals),'AI-predicted visitors by destination (profile data)');
const cats={};DEST.forEach(d=>d.categories.forEach(c=>cats[c]=(cats[c]||0)+1));mk('#c3','doughnut',Object.keys(cats).map(c=>t(c)),Object.values(cats),'Destinations by category');
mk('#c4','bar',['Infrastructure','Transport','Sustainability'],[avg('readiness_score'),avg('transport_reliability_score'),avg('sustainability_score')],'Readiness indicators (AI / dataset)');
if(typeof Chart=='undefined')$('#dstatus').textContent+=' (Charts need internet to load Chart.js.)';
const rec=[];if(worst=='High')rec.push(['👥','Manage overcrowding with timed entry and alternative attractions.']);if(avg('readiness_score')<75)rec.push(['🏗️','Improve infrastructure readiness where the model scores it low.']);
if(avg('transport_reliability_score')<75)rec.push(['🚌','Improve public-transport reliability.']);if(avg('sustainability_score')<60)rec.push(['♻️','Improve waste, water and sustainability practices.']);
if(!rec.length)rec.push(['✅','The model outputs flag no urgent issue for this selection.']);
$('#recs').innerHTML=rec.map(x=>`<li>${x[0]} ${esc(x[1])}</li>`).join('')+`<li class="small">Suggestions are generated from the model outputs above.</li>`;
renderXai(sel=='all'?DEST[0]:dest(sel),sel=='all')}
function exportCSV(){if(!lastDash)return toast(t('unavailable'));const r=lastDash,rows=[['Source','Anonymised Kaggle tourism dataset profiles + AI model outputs; not real destination counts'],[],['Month','Tourist arrivals (dataset profile)'],...r.months.map((m,i)=>[m,r.arrivals[i]]),[],['Destination','AI-predicted arrivals','Readiness','Risk (AI estimate)','Sustainability'],
...r.per_destination.map(a=>[(dest(a.destination)||{name:a.destination}).name,a.predicted_arrivals,a.readiness_score,a.risk_level,a.sustainability_score])];
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.map(x=>x.map(c=>'"'+String(c).replace(/"/g,'""')+'"').join(',')).join('\n')],{type:'text/csv'}));a.download='tourismsense_dashboard.csv';a.click()}
/* ---------- Explainable AI (real: /api/explain) ---------- */
const xaiCache={},xaiTried={};
const sgn=(v,u)=>{const t=u(Math.abs(v));return(/^0(\.0)?( pts)?$/.test(t)?'':v>=0?'+':'−')+t},upC=v=>v>=0?'#0f9d9a':'#dc2626';
function xRows(items,fmt){const mx=Math.max(...items.map(i=>Math.abs(i.v)))||1;
return items.map(i=>`<div class="xrow"><span class="xn">${i.n}</span><span class="xb"><i style="width:${Math.max(3,Math.abs(i.v)/mx*100)}%;background:${upC(i.v)}"></i></span><span class="xv">${fmt(i.v)}</span>${i.d?`<span class="xd">${i.d}</span>`:''}</div>`).join('')}
function xaiHtml(e,d,example){const nf=n=>Math.round(n).toLocaleString('en-IN'),dm=e.demand,rk=e.risk,rd=e.readiness,g=e.global,
gRows=k=>{const it=Object.entries(g[k].permutation).sort((a,b)=>b[1].share-a[1].share),mx=it[0][1].share||1;
return it.map(([n,v])=>`<div class="xrow"><span class="xn">${n}</span><span class="xb"><i style="width:${Math.max(2,v.share/mx*100)}%;background:#0b2545"></i></span><span class="xv">${Math.round(v.share*100)}%</span><span class="xd">${g[k].builtin_share[n]==null?'':'the model’s own internal count: '+Math.round(g[k].builtin_share[n]*100)+'%'}</span></div>`).join('')};
return`<p><b>${example?'Example: ':''}${esc(d.name)}</b>, ${e.period} (dataset profile “${e.dataset_destination}”). ${example?'Pick a destination above to explain another one.':''}</p>
<h4>Why ${nf(dm.prediction)} predicted arrivals?</h4><p class="small">The average prediction is ${nf(dm.average)} (actual ${e.period} in the dataset: ${nf(dm.actual)}). Each factor moves the prediction away from that average:</p>${xRows(dm.contributions.map(c=>({n:c.factor,v:c.effect,d:c.detail})),v=>sgn(v,nf))}
<h4>Why “${rk.level}” overcrowding risk?</h4><p class="small">The model is ${Math.round(rk.probability*100)}% confident in this level (the average is ${Math.round(rk.average_probability*100)}%). Each factor adds or removes confidence:</p>${xRows(rk.contributions.map(c=>({n:c.factor,v:c.effect,d:c.detail})),v=>sgn(v*100,x=>Math.round(x)+' pts'))}
<h4>Why readiness ${rd.score}/100?</h4><p class="small">The readiness model gives all six indicators equal weight, so the score is simply their average (typical score: ${rd.typical}). Compared with a typical month:</p>${xRows(rd.indicators.map(i=>({n:i.name,v:i.effect,d:'score '+i.value+' vs typical '+i.typical})),v=>sgn(v,x=>x.toFixed(1)+' pts'))}
<h4>What the models rely on overall</h4><p class="small">Measured on unseen ${g.test_years} data: the share of accuracy that depends on each factor (accuracy lost when that factor is scrambled).</p><p><b>Demand model</b></p>${gRows('demand')}<p><b>Overcrowding-risk model</b></p>${gRows('risk')}
<p class="small"><i>These come from the trained models. “+” pushes the number up, “−” pushes it down. The dataset profile stands in for ${esc(d.name)}.</i></p>`}
function renderXai(d,example){const e=xaiCache[d.id];
if(e){$('#xai').innerHTML=xaiHtml(e,d,example);return}
$('#xai').innerHTML=`<p>${esc(apiUp===false?t('offline_banner'):t('loading'))}</p>`;
if(xaiTried[d.id])return;xaiTried[d.id]=1;
apiGet('/api/explain?destination='+d.id+'&month=12').then(r=>{if(!r){xaiTried[d.id]=0;$('#xai').innerHTML=`<p>${esc(t('unavailable'))}</p>`;return}xaiCache[d.id]=r;
const c=sd()=='all'?DEST[0]:dest(sd());if(c&&c.id==d.id&&$('#xai'))renderXai(d,example)})}
/* ---------- Forecast ---------- */
let fcChart=null;
const pct=x=>Math.round(x*1000)/10+'%';
async function renderForecast(){const sel=$('#fd').value||'all',n=+$('#fh').value||12,r=await apiGet('/api/forecast?destination='+sel+'&months='+n);
if(!r){$('#fnote').textContent='AI API not reachable — the forecast needs it. Start it with: python api.py, then open http://127.0.0.1:5000';
['#fstats','#ftable','#facc'].forEach(s=>$(s).innerHTML='');if(fcChart){fcChart.destroy();fcChart=null}return}
const f=r.forecast,up=f.filter(x=>x.upcoming),one=sel!='all',a=r.accuracy,s=r.summary,fm=x=>x.toLocaleString('en-IN');
$('#fnote').textContent='AI forecast from the project dataset, which ends '+r.data_ends+'. Months between the data end and today are forecast too, because the dataset has no actual figures for them. Future events are unknown, so typical event patterns are assumed.'+(one?' “'+dest(sel).name+'” uses the dataset profile “'+r.dataset_destination+'”.':'')+(r.note?' '+r.note:'');
$('#fstats').innerHTML=[[fm(s.total),'Forecast visitors, next '+n+' months'],[s.peak.label,'Busiest month ('+fm(s.peak.predicted_arrivals)+')'],[s.quietest.label,'Quietest month ('+fm(s.quietest.predicted_arrivals)+')'],
one?[s.high_risk_months.length?s.high_risk_months.length+' month'+(s.high_risk_months.length>1?'s':''):'None','High crowd risk'+(s.high_risk_months.length?': '+s.high_risk_months.slice(0,3).join(', ')+(s.high_risk_months.length>3?'…':''):'')]:[s.most_high_risk.label,'Most crowd risk ('+s.most_high_risk.count+' of '+s.most_high_risk.of+' destinations High)']].map(x=>`<div class="stat"><b>${x[0]}</b>${x[1]}</div>`).join('');
const hl=r.history.labels,hv=r.history.values,fl=f.map(x=>x.label),gap=Array(hl.length-1).fill(null),last=hv.at(-1),noC='rgba(15,157,154,0)';
if(fcChart){fcChart.destroy();fcChart=null}
if(typeof Chart=='undefined'){$('#fchartbox').innerHTML='<div class="empty">The chart library could not load (internet is needed for it). The table below has the same forecast.</div>'}
else{if(!$('#fchart'))$('#fchartbox').innerHTML='<canvas id="fchart" aria-label="Forecast chart" role="img"></canvas>';
fcChart=new Chart($('#fchart'),{type:'line',data:{labels:hl.concat(fl),datasets:[
{label:'Actual (dataset)',data:hv.concat(Array(fl.length).fill(null)),borderColor:'#0b2545',backgroundColor:'#0b2545',tension:.3,pointRadius:2},
{label:'Forecast',data:gap.concat([last],f.map(x=>x.predicted_arrivals)),borderColor:'#0f9d9a',backgroundColor:'#0f9d9a',borderDash:[6,4],tension:.3,pointRadius:2},
{label:'Likely range (80%)',data:gap.concat([last],f.map(x=>x.low)),borderColor:noC,backgroundColor:'rgba(15,157,154,.15)',pointRadius:0,tension:.3,fill:'+1'},
{label:'_high',data:gap.concat([last],f.map(x=>x.high)),borderColor:noC,pointRadius:0,tension:.3,fill:false}]},
options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},plugins:{title:{display:true,text:(one?dest(sel).name:'All destinations')+' — monthly tourist arrivals'},legend:{labels:{filter:i=>i.text!='_high'}}},scales:{y:{ticks:{callback:v=>v.toLocaleString('en-IN')}}}}})}
$('#ftable').innerHTML=`<table class="ftab"><thead><tr><th>Month</th><th>Forecast arrivals</th><th>Likely range</th><th>${one?'Crowd risk (confidence)':'Destinations at High risk'}</th></tr></thead><tbody>${up.map(x=>`<tr><td>${x.label}</td><td><b>${fm(x.predicted_arrivals)}</b></td><td>${fm(x.low)} – ${fm(x.high)}</td><td>${one?`<b style="color:${RISKC[x.risk_level]}">${x.risk_level}</b> (${Math.round(Math.max(...Object.values(x.risk_probabilities))*100)}%)`:x.high_risk_destinations+' of '+x.destination_count}</td></tr>`).join('')}</tbody></table>`;
const a1=a['1'],a2=a['2'];
$('#facc').innerHTML=`<h3>How reliable is this forecast?</h3><p>Tested on past years (forecasting 2023–2025 from earlier data): one destination’s monthly forecast was off by about <b>${pct(a1.mape)}</b> on average in the first year ahead${a2?' and '+pct(a2.mape)+' in the second':''}. That is only slightly better than simply repeating last year’s figure (${pct(a1.mape_baseline)}), because monthly tourism in this dataset is noisy. All destinations added together are much steadier (about ${pct(a1.mape_total)} off). The shaded area and the “likely range” column cover about 80% of past errors. The crowd-risk forecast matched the real level about ${Math.round(a1.risk_accuracy*100)}% of the time and caught roughly ${Math.round((a1.high_recall||0)*100)}% of High months.</p>`}
HOOKS.dash=renderDash;HOOKS.forecast=renderForecast;
