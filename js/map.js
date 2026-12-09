/* map.js: Leaflet map with real places from OpenStreetMap and a driving route (OSRM). */
const VALID_MAP_DESTS=['mahabaleshwar','lonavala','pune','mumbai','goa','jaipur','manali','kerala'];
let MAP=null,MLAYERS={},MROUTE=null,MACTIVE=new Set(['attractions']),MITEMS={},MERR={};
const MCOL={attractions:'#0f9d9a',hotels:'#6366f1',restaurants:'#f59e0b',hospitals:'#dc2626',police:'#0b2545',pharmacies:'#22c55e',transport:'#38bdf8'};

function resolveDestId(){
  const raw=($('#mdest')&&$('#mdest').value?$('#mdest').value.trim().toLowerCase():'');
  if(raw&&VALID_MAP_DESTS.includes(raw))return raw;
  const fallback='pune';
  if($('#mdest')&&!$('#mdest').value)$('#mdest').value=fallback;
  return fallback;
}

function buildChips(){$('#mchips').innerHTML=Object.keys(MCOL).map(k=>`<button class="chip${MACTIVE.has(k)?' on':''}" onclick="toggleLayer('${k}')" style="border-color:${MCOL[k]}">${esc(t('layer_'+k))}</button>`).join('')}

function initMap(){
  buildChips();
  const id=resolveDestId();
  const d=dest(id)||{lat:18.5204,lon:73.8567};
  if(typeof L=='undefined'){$('#map').innerHTML=`<div class="empty">The map library could not load (internet needed). Places are listed below.</div>`}
  else{
    if(!MAP){
      MAP=L.map('map');
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
        maxZoom: 19,
        attribution: 'Tiles &copy; Esri &mdash; Source: Esri, DeLorme, NAVTEQ, USGS, Intermap, iPC, NRCAN, Esri Japan, METI, Esri China (Hong Kong), Esri (Thailand), TomTom, 2012'
      }).addTo(MAP);
    }
    MAP.setView([d.lat,d.lon],12);
    setTimeout(()=>MAP.invalidateSize(),100);
  }
  Object.values(MLAYERS).forEach(g=>g.remove&&g.remove());
  MLAYERS={};MITEMS={};MERR={};
  if(MROUTE){MROUTE.remove();MROUTE=null}
  $('#mroute').innerHTML='';
  Promise.all([...MACTIVE].map(cat=>loadLayer(cat,false,id))).then(renderMapList);
}

async function loadLayer(cat,refresh,forcedId){
  const id=forcedId||resolveDestId();
  const rr=await call('GET',`/api/places?destination=${encodeURIComponent(id)}&category=${encodeURIComponent(cat)}&limit=40&wiki=0${refresh?'&refresh=1':''}`);
  const r=rr.ok?rr.data:null;
  if(resolveDestId()!=id)return;
  MITEMS[cat]=r&&Array.isArray(r.items)?r.items:null;
  MERR[cat]=r?null:((rr.data&&rr.data.detail)||(rr.data&&rr.data.error)||rr.error||'');
  if(!r||!Array.isArray(r.items)||typeof L=='undefined'||!MAP)return;
  const g=L.layerGroup(r.items.map(it=>L.circleMarker([it.lat,it.lon],{radius:7,color:MCOL[cat],fillColor:MCOL[cat],fillOpacity:.8}).bindPopup(`<b>${esc(it.name||t('unavailable'))}</b><br>${esc(kindLbl(it.kind))}<br><a href="${esc(it.osm_url)}" target="_blank" rel="noopener">${esc(t('open_osm'))}</a>`)));
  MLAYERS[cat]=g;
  if(MACTIVE.has(cat))g.addTo(MAP);
}

async function toggleLayer(cat){
  if(MACTIVE.has(cat)){MACTIVE.delete(cat);MLAYERS[cat]&&MLAYERS[cat].remove()}
  else{MACTIVE.add(cat);await loadLayer(cat);MLAYERS[cat]&&MAP&&MLAYERS[cat].addTo(MAP)}
  buildChips();renderMapList();
}

function renderMapList(){
  $('#mlist').innerHTML=[...MACTIVE].map(cat=>{
    const it=MITEMS[cat];
    return`<div class="panel"><h4 style="color:${MCOL[cat]}">${esc(t('layer_'+cat))}${it?' ('+it.length+')':''}</h4>`+(it===null||it===undefined?`<p class="small">${esc(t('unavailable'))}: OpenStreetMap. ${esc(MERR[cat]||'')} <button class="btn alt sm" onclick="retryLayer('${cat}')">${esc(t('retry'))}</button></p>`:it.length?`<ul class="facts">${it.slice(0,12).map(x=>`<li>${esc(x.name||t('unavailable'))} <span class="small">${x.distance_km} ${esc(t('km_from_centre'))}</span> <a href="${esc(x.osm_url)}" target="_blank" rel="noopener">OSM</a></li>`).join('')}</ul>`:`<p class="small">${esc(t('unavailable'))}</p>`)+`</div>`;
  }).join('')+`<p class="small">${esc(t('osm_note'))}</p>`;
}

async function showRoute(){
  const id=resolveDestId(),from=$('#mfrom').value.trim();
  if(!from)return;
  $('#mroute').innerHTML=`<p class="small">${esc(t('loading'))}</p>`;
  const r=await call('GET',`/api/route?destination=${encodeURIComponent(id)}&from_q=${encodeURIComponent(from)}`);
  if(!r.ok){$('#mroute').innerHTML=`<div class="demo">${esc(r.status==404?r.error:t('unavailable')+': routing')}</div>`;return}
  const x=r.data,time=x.duration_min?` · ${Math.floor(x.duration_min/60)} h ${x.duration_min%60} min`:'';
  $('#mroute').innerHTML=`<div class="panel"><b>${esc(from)} → ${esc(x.to.name)}</b>: ${x.distance_km} km${time}${x.approximate?`<p class="err">${esc(x.source)}</p>`:''}${srcLine(x.source,x.fetched_at)}</div>`;
  if(typeof L=='undefined'||!MAP)return;
  if(MROUTE)MROUTE.remove();
  const pts=x.approximate||!x.geometry?[[x.from.lat,x.from.lon],[x.to.lat,x.to.lon]]:x.geometry.coordinates.map(c=>[c[1],c[0]]);
  MROUTE=L.polyline(pts,{color:'#0f9d9a',weight:4,dashArray:x.approximate?'8 8':null}).addTo(MAP);
  MAP.fitBounds(MROUTE.getBounds(),{padding:[30,30]});
}

async function retryLayer(cat){
  await loadLayer(cat,true);
  if(MLAYERS[cat]&&MAP&&MACTIVE.has(cat))MLAYERS[cat].addTo(MAP);
  renderMapList();
}

HOOKS.map=initMap;