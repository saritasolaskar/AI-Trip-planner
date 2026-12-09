/* hospitality.js: REAL hotels from OpenStreetMap. No prices, ratings or availability are shown because no source for them is connected. */
let HOT=[],hotMeta=null;
async function loadHotels(refresh){const id=$('#hd').value;if(!id)return;$('#hlist').innerHTML=`<div class="empty">${esc(t('loading_places'))}</div>`;
const r=await call('GET',`/api/places?destination=${id}&category=hotels&limit=100${refresh===true?'&refresh=1':''}`);
if(!r.ok){HOT=[];hotMeta=null;$('#hnote').innerHTML='';$('#hlist').innerHTML=failBox(r,'loadHotels(true)');return}
HOT=r.data.items;hotMeta=r.data;
const kinds=[...new Set(HOT.map(h=>h.kind).filter(Boolean))];$('#htype').innerHTML=`<option value="">${esc(t('all'))}</option>`+kinds.map(k=>`<option value="${esc(k)}">${esc(kindLbl(k))}</option>`).join('');
$('#hnote').innerHTML=`${esc(t('osm_note'))} ${esc(t('price_unavailable'))}.`+srcLine(hotMeta.source,hotMeta.fetched_at,'https://www.openstreetmap.org/copyright');renderHotels()}
function renderHotels(){const q=($('#hq2').value||'').toLowerCase(),ty=$('#htype').value,st=+$('#hstars').value||0,s=$('#hs').value;
let l=HOT.map((h,i)=>({h,i})).filter(x=>(!q||(x.h.name||'').toLowerCase().includes(q))&&(!ty||x.h.kind==ty)&&(!st||parseFloat(x.h.stars)>=st));
l.sort((a,b)=>s=='n'?(a.h.name||'').localeCompare(b.h.name||''):s=='s'?(parseFloat(b.h.stars)||0)-(parseFloat(a.h.stars)||0):a.h.distance_km-b.h.distance_km);
$('#hlist').innerHTML=l.map(({h,i})=>hcard(h,i)).join('')||(HOT.length?`<div class="empty">${esc(t('saved_none'))}</div>`:hotMeta?`<div class="empty">OpenStreetMap lists no hotels here. <button class="btn alt sm" onclick="loadHotels(true)">${esc(t('retry'))}</button></div>`:'')}
function hcard(h,i){const key='osm:'+h.id;
return`<article class="card"><div class="img hotelimg"><span class="emo">🏨</span></div><div class="bd"><h3>${esc(h.name)}</h3>
<div><span class="tag">${esc(kindLbl(h.kind))}</span>${h.stars?`<span class="tag">${esc(h.stars)} ★</span>`:''} <span class="small">${h.distance_km} ${esc(t('km_from_centre'))}</span></div>
${h.address?`<div class="small">📍 ${esc(h.address)}</div>`:''}<div>${h.amenities.map(a=>`<span class="tag">${esc(a)}</span>`).join('')}</div>
<div class="small">${esc(t('price_unavailable'))}</div>
<div style="margin-top:auto"><button class="btn sm" onclick="hotelDetail(${i})">${esc(t('details'))}</button> <button class="btn alt sm" onclick="favHotel(${i})">${Store.isPlace(key)?'♥ '+esc(t('saved')):'♡ '+esc(t('save'))}</button></div></div></article>`}
function favHotel(i){const h=HOT[i];Store.togglePlace({place_key:'osm:'+h.id,name:h.name,category:'hotels',dest_id:$('#hd').value})}
function hotelDetail(i){const h=HOT[i];
modal(`<h2>${esc(h.name)}</h2><p><span class="tag">${esc(kindLbl(h.kind))}</span>${h.stars?`<span class="tag">${esc(h.stars)} ★ (OpenStreetMap)</span>`:''}</p>${h.address?`<p>📍 ${esc(h.address)}</p>`:''}
<p>${h.amenities.length?h.amenities.map(a=>`<span class="tag">${esc(a)}</span>`).join(''):`<span class="small">Amenities: ${unav()}</span>`}</p>
<p>${esc(t('price_unavailable'))}</p>${accHtml(h)}${contactHtml(h)}${hotMeta?srcLine(hotMeta.source,hotMeta.fetched_at,'https://www.openstreetmap.org/copyright'):''}<div class="rvbox" id="hrv"></div>`);
loadReviews('osm:'+h.id,'#hrv')}
HOOKS.hotels=()=>{if(!HOT.length||hotMeta&&hotMeta.destination!=$('#hd').value)loadHotels();else renderHotels()};
