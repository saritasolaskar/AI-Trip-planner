
/* core.js: helpers, API calls, navigation and saved-items store. */

const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const inr=n=>'₹'+Math.round(n).toLocaleString('en-IN');
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const RISKC={High:'#dc2626',Medium:'#f59e0b',Low:'#16a34a'};

const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function md(s){
    const out=[];
    let list=false;
    esc(s).replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').split('\n').forEach(l=>{
        const m=l.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)/);
        if(m){
            if(!list){out.push('<ul>');list=true}
            out.push('<li>'+m[1]+'</li>');
        }else{
            if(list){out.push('</ul>');list=false}
            out.push(l.trim()?'<p>'+l+'</p>':'');
        }
    });
    if(list)out.push('</ul>');
    return out.join('');
}

function fmtT(iso){
    try{
        const d=new Date(iso);
        return isNaN(d)?String(iso).replace('T',' '):d.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'});
    }catch{return iso}
}

const srcLine=(label,at,url)=>`<p class="src">${esc(t('source'))}: ${url?`<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`:esc(label)}${at?' · '+esc(t('updated'))+' '+esc(fmtT(at)):''}</p>`;
const unav=()=>`<i>${esc(t('unavailable'))}</i>`;
const imgTag=(url,alt,cls='')=>url?`<img class="${cls}" src="${esc(url)}" alt="${esc(alt)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">`:'';

const YN={
    en:{yes:'Yes',no:'No',limited:'Limited',designated:'Designated'},
    hi:{yes:'हाँ',no:'नहीं',limited:'सीमित',designated:'निर्धारित'},
    mr:{yes:'होय',no:'नाही',limited:'मर्यादित',designated:'निश्चित'}
};

const yn=v=>(YN[LANG]||YN.en)[v]||v;

function accHtml(it){
    const a=it.accessibility||{};
    const row=(l,v)=>`<li><b>${esc(l)}:</b> ${v?esc(yn(v)):unav()}</li>`;
    return `<ul class="facts">${row(t('wheelchair'),a.wheelchair)}${row(t('toilets_acc'),a.toilets_wheelchair)}${row(t('parking'),a.parking)}</ul>${a.wheelchair_note?`<p class="small">${esc(a.wheelchair_note)}</p>`:''}`;
}

const riskLbl=r=>t('risk_'+r);
const riskTag=(r,extra='')=>`<span class="tag" style="background:${RISKC[r]}22;color:${RISKC[r]};font-weight:600">${esc(riskLbl(r))}${extra}</span>`;


/* ---------- API ---------- */

let apiUp=null;

async function call(method,path,body){
    try{
        const r=await fetch(path,{
            method,
            headers:body?{'Content-Type':'application/json'}:undefined,
            body:body?JSON.stringify(body):undefined
        });
        apiUp=true;
        const j=await r.json().catch(()=>null);
        return {
            ok:r.ok,
            status:r.status,
            data:j,
            error:(j&&j.error)||(r.ok?null:'Request failed ('+r.status+')')
        };
    }catch{
        apiUp=false;
        return {ok:false,status:0,data:null,error:'offline'};
    }
}

const apiGet=async p=>{
    const r=await call('GET',p);
    return r.ok?r.data:null;
};


/* ---------- UI helpers ---------- */

function toast(m){
    const e=document.createElement('div');
    e.className='toast';
    e.setAttribute('role','status');
    e.textContent=m;
    $('#toasts').append(e);
    setTimeout(()=>e.remove(),3200);
}

function modal(html){
    $('#dlg').innerHTML=html+`<p><button class="btn alt" onclick="dlg.close()">${esc(t('close'))}</button></p>`;
    $('#dlg').showModal();
}


/* ---------- Navigation ---------- */

const PAGES=[
    ['home','nav_home'],
    ['userdash','nav_user_dashboard'],
    ['explore','nav_explore'],
    ['hidden-gems','nav_hidden_gems'],
    ['planner','nav_planner'],
    ['hotels','nav_hotels'],
    ['map','nav_map'],
    ['insights','nav_insights'],
    ['dash','nav_dashboard'],
    ['forecast','nav_forecast'],
    ['safety','nav_safety'],
    ['saved','nav_saved']
];

const HOOKS={};
let curPage='home';


/* ---------- Build navigation according to role ---------- */

function buildNav(){

    const visiblePages=PAGES.filter(([page])=>{

        // Personal dashboard: signed-in tourists only.
        if(page==='userdash'){
            return ME && ME.role==='user';
        }

        // Management dashboard: admins only.
        if(page==='dash'){
            return ME && ME.role==='admin';
        }

        // Tourism demand forecast: admins only.
        if(page==='forecast'){
            return ME && ME.role==='admin';
        }

        // All other public tourist features remain available.
        return true;
    });

    $('nav').innerHTML=visiblePages.map(p=>{

        const label=p[0]==='userdash'
            ? 'My Dashboard'
            : p[0]==='hidden-gems'
                ? 'Hidden Gems'
                : t(p[1]);

        return `<button data-p="${p[0]}" onclick="go('${p[0]}')">${esc(label)}</button>`;

    }).join('');

    $$('nav button').forEach(b=>{
        b.classList.toggle('on',b.dataset.p===curPage);
    });
}


/* ---------- Page navigation ---------- */

function go(p){

    // Only signed-in tourists can access My Dashboard.
    if(p==='userdash' && (!ME || ME.role!=='user')){
        p='home';
    }

    // Admin dashboard pages are opened separately.
    if(p==='dash' || p==='forecast'){

        if(ME && ME.role==='admin'){

            if(p==='forecast'){
                window.location.href='/admin#forecast';
            }else{
                window.location.href='/admin';
            }

            return;
        }

        // Tourists and visitors cannot open admin pages.
        p='home';
    }

    // Admins should not open the tourist personal dashboard.
    if(p==='userdash' && ME && ME.role==='admin'){
        window.location.href='/admin';
        return;
    }

    curPage=p;

    $$('.pg').forEach(e=>{
        e.classList.toggle('on',e.id==='p-'+p);
    });

    $$('nav button').forEach(b=>{
        b.classList.toggle('on',b.dataset.p===p);
    });

    $('nav').classList.remove('open');

    scrollTo(0,0);

    try{
        history.replaceState(null,'','#'+p);
    }catch{}

    (HOOKS[p]||(()=>{}))();
}

const rerender=()=>(HOOKS[curPage]||(()=>{}))();


/* ---------- Language ---------- */

function setLang(l){
    if(!I18N[l])return;

    LANG=l;

    try{
        localStorage.setItem('tsai_lang',l);
    }catch{}

    document.documentElement.lang=l;
    translateDom();
    buildNav();
    updateAcct();
    $('#lang').value=l;
    rerender();
}


/* ---------- Saved items ---------- */

const LS_KEY='tsai2';

function lget(){
    try{
        const v=JSON.parse(localStorage.getItem(LS_KEY)||'{}');
        return {
            dest:v.dest||[],
            places:v.places||[],
            trips:v.trips||[]
        };
    }catch{
        return {dest:[],places:[],trips:[]};
    }
}

function lset(v){
    try{
        localStorage.setItem(LS_KEY,JSON.stringify(v));
    }catch{
        toast('Could not save (browser storage is blocked).');
    }
}

let ME=null;

let SERVER={
    destinations:[],
    places:[],
    itineraries:[]
};


const Store={

    isDest:id=>ME?SERVER.destinations.includes(id):lget().dest.includes(id),

    isPlace:k=>ME?SERVER.places.some(p=>p.place_key==k):lget().places.some(p=>p.place_key==k),

    async refresh(){
        if(!ME)return;
        const r=await call('GET','/api/me/saved');
        if(r.ok)SERVER=r.data;
    },

    async toggleDest(id){
        const on=!Store.isDest(id);

        if(ME){
            const r=await call(on?'PUT':'DELETE','/api/me/saved-destinations/'+id);
            if(!r.ok)return toast(r.error);
            await Store.refresh();
        }else{
            const v=lget();
            v.dest=on?[...v.dest,id]:v.dest.filter(x=>x!=id);
            lset(v);
        }

        toast(on?t('saved'):t('remove'));
        rerender();
    },

    async togglePlace(meta){
        const on=!Store.isPlace(meta.place_key);

        if(ME){
            const r=await call(on?'PUT':'DELETE','/api/me/saved-places',meta);
            if(!r.ok)return toast(r.error);
            await Store.refresh();
        }else{
            const v=lget();
            v.places=on?[...v.places,meta]:v.places.filter(p=>p.place_key!=meta.place_key);
            lset(v);
        }

        toast(on?t('saved'):t('remove'));
        rerender();
    },

    async addTrip(title,payload){
        if(ME){
            const r=await call('POST','/api/me/itineraries',{title,payload});
            if(!r.ok)return toast(r.error);
            await Store.refresh();
        }else{
            const v=lget();
            v.trips.push({
                id:Date.now(),
                title,
                payload,
                created_at:new Date().toISOString()
            });
            lset(v);
        }

        toast(t('saved'));
    },

    async sync(){
        const v=lget();

        for(const id of v.dest){
            await call('PUT','/api/me/saved-destinations/'+id);
        }

        for(const p of v.places){
            await call('PUT','/api/me/saved-places',p);
        }

        for(const x of v.trips){
            await call('POST','/api/me/itineraries',{
                title:x.title,
                payload:x.payload
            });
        }

        lset({dest:[],places:[],trips:[]});
    }
};
