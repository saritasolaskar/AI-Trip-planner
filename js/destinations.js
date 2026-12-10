
/* destinations.js: the real destination list, Home and Explore pages, and the destination details window. */
let DEST=[],CROWD={};
const dest=id=>DEST.find(d=>d.id==id);
const CATEMO={nature:'🌿',adventure:'🧗',heritage:'🏛️',relaxation:'🏖️',food:'🍛'};

async function loadDestinations(){
    const r=await apiGet('/api/destinations');
    DEST=r?r.destinations:[];
    fillDestSelects();
    const cs=[...new Set(DEST.flatMap(d=>d.categories))];
    $('#cat').innerHTML=`<option value="All">${esc(t('all'))}</option>`+cs.map(c=>`<option value="${c}">${esc(t(c))}</option>`).join('');
    renderHome();
    loadCrowd();
    loadHomeWeather();
}

function fillDestSelects(){
    const opts=DEST.map(d=>`<option value="${esc(d.id)}">${esc(d.name)}</option>`).join('');
    ['#pdest','#hd','#mdest','#id','#sdest'].forEach(s=>{
        const e=$(s);
        if(e){
            const v=e.value;
            e.innerHTML=opts;
            if(v&&dest(v))e.value=v;
        }
    });
    ['#dd','#fd'].forEach(s=>{
        const e=$(s);
        if(e){
            const v=e.value;
            e.innerHTML=`<option value="all">${esc(t('all'))}</option>`+opts;
            if(v)e.value=v;
        }
    });
}

async function loadCrowd(){
    const monthSelect=$('#xm');
    const m=+((monthSelect&&monthSelect.value)||0)||new Date().getMonth()+1;
    const r=await apiGet('/api/explore?month='+m);
    CROWD={};

    if(r&&Array.isArray(r.destinations)){
        r.destinations.forEach(x=>{
            CROWD[x.destination]=x;
        });
    }

    const note=$('#xnote');
    if(note){
        note.textContent='';
    }

    renderExplore();

    if(curPage==='home'){
        renderHome();
    }
}

function dcard(d){
    const c=CROWD[d.id];
    const desc=d.description?esc(d.description.length>170?d.description.slice(0,167).replace(/\s+\S*$/,'')+'…':d.description):unav();

    return `<article class="card">
        <div class="img">
            ${imgTag(d.image&&d.image.url,d.name)}
            <span class="emo">${CATEMO[d.categories[0]]||'📍'}</span>
            ${d.image?'<span class="credit">Wikimedia Commons</span>':''}
        </div>
        <div class="bd">
            <h3>${esc(d.name)}, ${esc(d.state)}</h3>
            <div class="small">${desc}</div>
            <div>${d.categories.map(k=>`<span class="tag">${esc(t(k))}</span>`).join('')}</div>
            <div>${esc(t('crowd_ai'))}: ${c?riskTag(c.risk_level,' · '+esc(c.period)):unav()}</div>
            ${c?`<div class="bar"><i style="width:${c.crowd_index}%;background:${RISKC[c.risk_level]}"></i></div>`:''}
            <div style="margin-top:auto">
                <button class="btn sm" onclick="detail('${d.id}')">${esc(t('details'))}</button>
                <button class="btn alt sm" onclick="Store.toggleDest('${d.id}')">${Store.isDest(d.id)?'♥ '+esc(t('saved')):'♡ '+esc(t('save'))}</button>
            </div>
        </div>
    </article>`;
}

function renderExplore(){
    const q=($('#q').value||'').toLowerCase(),c=$('#cat').value,s=$('#srt').value;
    let l=DEST.filter(d=>(!q||(d.name+' '+d.state).toLowerCase().includes(q))&&(c==='All'||d.categories.includes(c)));
    l.sort((a,b)=>s==='c'?((CROWD[a.id]?CROWD[a.id].crowd_index:101)-(CROWD[b.id]?CROWD[b.id].crowd_index:101)):a.name.localeCompare(b.name));
    $('#dgrid').innerHTML=l.map(dcard).join('')||`<div class="empty">${esc(DEST.length?t('saved_none'):t('unavailable'))}</div>`;
}

function renderHome(){
    $('#popular').innerHTML=DEST.slice(0,4).map(dcard).join('');
}

async function loadHomeWeather(){
    const box=$('#wxnow');
    box.innerHTML=DEST.map(d=>`<div class="stat" id="wx-${d.id}"><b>…</b>${esc(d.name)}</div>`).join('');
    DEST.forEach(async d=>{
        const w=await apiGet('/api/weather?destination='+d.id),e=$('#wx-'+d.id);
        if(!e)return;
        e.innerHTML=w?`<b>${w.current.temperature_c}°C</b>${esc(d.name)} · ${esc(w.current.summary||'')}<span class="small"> ${esc(fmtT(w.fetched_at))}</span>`:`<b>–</b>${esc(d.name)} · ${esc(t('unavailable'))}`;
    });
}

function heroSearch(){
    $('#q').value=$('#hq').value;
    go('explore');
    renderExplore();
}

async function detail(id){
    const d=dest(id);
    if(!d)return;

    modal(`<h2>${esc(d.name)}, ${esc(d.state)}</h2>
        ${d.image?`<div class="dhero">${imgTag(d.image.url,d.name,'dimg')}</div><p class="src">${esc(t('image_credit'))}: ${esc(d.image.credit)} · <a href="${esc(safeUrl(d.image.page))}" target="_blank" rel="noopener">Wikipedia</a></p>`:''}
        <p>${d.description?esc(d.description):unav()}</p>
        ${d.description_source?srcLine('Wikipedia · '+d.description_source.license,null,d.description_source.url):''}
        <p>${d.categories.map(k=>`<span class="tag">${esc(t(k))}</span>`).join('')}</p>
        <h4>${esc(t('insights_weather'))}</h4><div id="dw"></div>
        <h4>${esc(t('insights_crowd'))}</h4><div id="dc"></div>
        <h4>${esc(t('layer_attractions'))}</h4><div id="da"></div>
        <h4>${esc(t('alerts_title'))}</h4><div id="dal"></div>
        <div class="rvbox" id="drv"></div>
        <p><button class="btn" onclick="dlg.close();$('#pdest').value='${d.id}';go('planner')">${esc(t('plan_for'))}</button>
        <button class="btn alt" onclick="Store.toggleDest('${d.id}')">${Store.isDest(d.id)?'♥':'♡'} ${esc(t('save'))}</button></p>`);

    weatherInto('#dw',id);
    crowdInto('#dc',id);
    placesInto('#da',id,'attractions',6);
    alertsInto('#dal',id);
    loadReviews('dest:'+id,'#drv');
}

HOOKS.home=()=>{
    renderHome();
    $('#wxnow').children.length||loadHomeWeather();
};

HOOKS.explore=renderExplore;
