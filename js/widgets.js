/* widgets.js: reusable pieces (weather, crowd, places, alerts). Every external value is escaped. */
const safeUrl=u=>/^https?:\/\//i.test(u||'')?u:'';
const safeTel=p=>{const d=String(p||'').replace(/[^\d+]/g,'');return d.length>=5?d:''};
const kindLbl=k=>{const key=(k||'').replace(/ /g,'_'),l=t(key);return l===key?(k||'').replace(/_/g,' '):l};
function contactHtml(it){const p=[],w=safeUrl(it.website),tel=safeTel(it.phone);
if(w)p.push(`<a href="${esc(w)}" target="_blank" rel="noopener">${esc(t('website'))}</a>`);
if(it.phone)p.push(tel?`<a href="tel:${esc(tel)}">${esc(it.phone)}</a>`:esc(it.phone));
if(it.email&&/^[^\s@]+@[^\s@]+$/.test(it.email))p.push(`<a href="mailto:${esc(it.email)}">${esc(it.email)}</a>`);
p.push(`<a href="${esc(it.osm_url)}" target="_blank" rel="noopener">${esc(t('open_osm'))}</a>`);return`<p class="small">${p.join(' · ')}</p>`}
const probBars=p=>['Low','Medium','High'].map(k=>`<div class="xrow"><span class="xn">${esc(riskLbl(k))}</span><span class="xb"><i style="width:${Math.round((p[k]||0)*100)}%;background:${RISKC[k]}"></i></span><span class="xv">${Math.round((p[k]||0)*100)}%</span></div>`).join('');

function weatherHtml(w,days=5){const c=w.current,n=v=>v??'–';
return`<div class="stats"><div class="stat"><b>${n(c.temperature_c)}°C</b>${esc(c.summary||'')}</div><div class="stat"><b>${n(c.humidity_pct)}%</b>${esc(t('wx_humidity'))}</div><div class="stat"><b>${n(c.wind_kmh)} km/h</b>${esc(t('wx_wind'))}</div><div class="stat"><b>${n(c.rain_mm)} mm</b>${esc(t('wx_rain_now'))}</div></div>
<div class="wrap-x"><table class="ftab"><thead><tr><th>${esc(t('wx_date'))}</th><th>${esc(t('wx_weather'))}</th><th>${esc(t('wx_range'))}</th><th>${esc(t('wx_rain'))}</th></tr></thead><tbody>${w.daily.slice(0,days).map(d=>`<tr><td>${esc(d.date)}</td><td>${esc(d.summary||'–')}</td><td>${n(d.temp_min_c)} – ${n(d.temp_max_c)}</td><td>${n(d.rain_mm)} (${n(d.rain_chance_pct)}%)</td></tr>`).join('')}</tbody></table></div>
${w.advisories.length?`<ul class="alerts">${w.advisories.map(a=>`<li>⚠️ ${esc(a.date)}: ${esc(a.text)}</li>`).join('')}</ul><p class="small">${esc(w.advisory_note)}</p>`:''}
${srcLine(w.source+(w.stale?' (cached)':''),w.fetched_at,'https://open-meteo.com')}<p class="small">${esc(t('wx_latest'))}: ${esc(String(w.observed_at||'').replace('T',' '))} ${esc(w.timezone||'')}</p>`}
async function weatherInto(sel,id,days){const el=$(sel);if(!el)return;el.innerHTML=`<p class="small">${esc(t('loading'))}</p>`;const w=await apiGet('/api/weather?destination='+id);
if($(sel)!==el)return;el.innerHTML=w?weatherHtml(w,days):`<div class="demo">${esc(t('unavailable'))}: Open-Meteo</div>`}


function crowdHtml(c) {

    if (!c || !c.estimate) {
        return `
            <div class="demo">
                Crowd information is currently unavailable.
            </div>
        `;
    }

    const e = c.estimate;

    let h = '';

    // Live crowd information
    if (c.live_available && c.live) {

        h += `
            <div class="panel live">
                <b>${esc(t('live_reading'))}:</b>

                ${riskTag(c.live.level)}

                ${c.live.count != null
                    ? ' · ' + esc(c.live.count)
                    : ''
                }

                <span class="small">
                    ${esc(c.live.source || '')}
                    · ${esc(fmtT(c.live.measured_at))}
                </span>
            </div>
        `;

    } else {

        h += `
            <div class="demo">
                Live crowd data is currently unavailable.
                Showing an AI-based estimated crowd risk.
            </div>
        `;
    }

    // AI estimated crowd information
    h += `
        <div class="panel">

            <b>AI-based crowd estimate</b>

            (${esc(e.period || 'Estimated period')})

            ${riskTag(e.risk_level)}

            <div>
                ${probBars(e.probabilities || {})}
            </div>

            <p class="small">
                ${esc(t('not_a_count'))}
                ${esc(c.estimate_note || '')}
            </p>

            <p class="small">
                ${esc(c.model?.note || '')}
            </p>

        </div>
    `;

    return h;
}

let histCh = null;

function drawHist(h, month) {

    const canvas = $('#ihist');

    if (!canvas || typeof Chart === 'undefined') {
        console.warn('Historical chart or Chart.js is unavailable.');
        return;
    }

    if (!h || !Array.isArray(h.months)) {
        canvas.parentElement.innerHTML =
            '<p class="small">Historical information is unavailable.</p>';
        return;
    }

    const months = h.months;
    const arrivals = Array.isArray(h.avg_arrivals)
        ? h.avg_arrivals.map(Number)
        : [];

    const highRisk = Array.isArray(h.high_risk_share)
        ? h.high_risk_share.map(Number)
        : [];

    if (histCh) {
        histCh.destroy();
        histCh = null;
    }

    const validArrivals = arrivals.some(
        value => Number.isFinite(value)
    );

    const validRisk = highRisk.some(
        value => Number.isFinite(value)
    );

    if (!validArrivals && !validRisk) {
        canvas.parentElement.innerHTML =
            '<p class="small">No historical values are available for this destination profile.</p>';
        return;
    }

    // Check whether arrivals are normalized between 0 and 1
    const normalized = arrivals.length > 0 &&
        arrivals.every(
            value => !Number.isFinite(value) ||
                (value >= 0 && value <= 1)
        );

    histCh = new Chart(canvas, {

        type: 'bar',

        data: {

            labels: months,

            datasets: [

                {
                    type: 'bar',

                    label: normalized
                        ? 'Normalized arrivals (dataset profile)'
                        : 'Average arrivals (dataset profile)',

                    data: arrivals,

                    backgroundColor: months.map((m, i) =>
                        i + 1 === Number(month)
                            ? '#0f9d9a'
                            : '#94a3b8'
                    ),

                    borderRadius: 4,

                    yAxisID: 'y'
                },

                {
                    type: 'line',

                    label: 'Share of years with High risk (%)',

                    data: highRisk.map(value =>
                        Number.isFinite(value) ? value * 100 : null
                    ),

                    borderColor: '#dc2626',

                    backgroundColor: '#dc2626',

                    pointRadius: 3,

                    tension: 0.3,

                    yAxisID: 'y2'
                }

            ]
        },

        options: {

            responsive: true,

            maintainAspectRatio: false,

            interaction: {
                mode: 'index',
                intersect: false
            },

            plugins: {

                legend: {
                    display: true,
                    position: 'top'
                },

                tooltip: {
                    enabled: true
                }
            },

            scales: {

                y: {

                    beginAtZero: true,

                    title: {
                        display: true,

                        text: normalized
                            ? 'Normalized arrival value'
                            : 'Average arrivals'
                    }
                },

                y2: {

                    position: 'right',

                    beginAtZero: true,

                    min: 0,

                    max: 100,

                    title: {
                        display: true,
                        text: 'High risk share (%)'
                    },

                    grid: {
                        drawOnChartArea: false
                    }
                }

            }
        }
    });
}

function placeHtml(it){const w=it.wiki,oh=it.opening_hours;
return`<div class="panel pl">${w&&w.image?imgTag(w.image,it.name,'pthumb'):''}<b>${esc(it.name||t('unavailable'))}</b> <span class="tag">${esc(kindLbl(it.kind))}</span> <span class="small">${it.distance_km} ${esc(t('km_from_centre'))}</span>
${w?`<p class="small">${esc(w.text)} <a href="${esc(safeUrl(w.page_url))}" target="_blank" rel="noopener">Wikipedia</a> (${esc(w.license.split('.')[0])})</p>`:''}
<p class="small">${esc(t('opening_hours'))}: ${oh?esc(oh)+' (OpenStreetMap)':unav()}${it.charge||it.fee?' · '+esc(it.charge||'fee: '+it.fee):''}</p>${accHtml(it)}${contactHtml(it)}</div>`}
const failBox=(r,retry)=>`<div class="demo">${esc(t('unavailable'))}: OpenStreetMap. ${esc(r.error==='offline'?t('offline_banner'):(r.data&&r.data.detail)||r.error||'')} ${retry?`<button class="btn alt sm" onclick="${retry}">${esc(t('retry'))}</button>`:''}</div>`;
async function placesInto(sel,id,cat,limit,refresh){const el=$(sel);if(!el)return;el.innerHTML=`<p class="small">${esc(t('loading_places'))}</p>`;
const rr=await call('GET',`/api/places?destination=${id}&category=${cat}&limit=${limit||8}${refresh?'&refresh=1':''}`);if($(sel)!==el)return;
if(!rr.ok){el.innerHTML=failBox(rr,`placesInto('${sel}','${id}','${cat}',${limit||8},true)`);return}const r=rr.data;
el.innerHTML=(r.items.length?r.items.map(placeHtml).join(''):`<p class="small">${esc(t('unavailable'))}</p>`)+`<p class="small">${esc(t('osm_note'))}</p>`+srcLine(r.source,r.fetched_at,'https://www.openstreetmap.org/copyright')}
function alertsHtml(a){return`<div class="panel">${a.weather_advisories.length?`<ul class="alerts">${a.weather_advisories.map(x=>`<li>⚠️ ${esc(x.date)}: ${esc(x.text)}</li>`).join('')}</ul>`:`<p class="small">${esc(t('no_advisory'))}</p>`}
<p class="small">${esc(a.weather_note)}</p>${a.weather_updated?srcLine(a.weather_source,a.weather_updated):''}</div>
<div class="panel"><b>${esc(t('unavail_topics'))}</b><ul class="facts">${a.unavailable.map(u=>`<li><b>${esc(u.topic)}:</b> ${esc(u.message)}</li>`).join('')}</ul></div>
<div class="panel"><b>${esc(t('official_links'))}</b><ul class="facts">${a.official_links.map(l=>`<li><a href="${esc(safeUrl(l.url))}" target="_blank" rel="noopener">${esc(l.label)}</a></li>`).join('')}</ul></div>`}
async function alertsInto(sel,id){const el=$(sel);if(!el)return;el.innerHTML=`<p class="small">${esc(t('loading'))}</p>`;const a=await apiGet('/api/alerts?destination='+id);if($(sel)!==el)return;el.innerHTML=a?alertsHtml(a):`<div class="demo">${esc(t('unavailable'))}</div>`}
