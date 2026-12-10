
/* planner.js: trip planner.
   The server builds the itinerary from real places, weather and routes.
*/

let curPlan = null;
let pendingPlanForm = null;

// =====================================
// INITIALIZE TRIP PLANNER
// =====================================

function initPlanner() {
    const d = new Date();
    const tm = new Date(Date.now() + 864e5);
    const iso = x => x.toISOString().slice(0, 10);

    $('#pdate').min = iso(d);

    if (!$('#pdate').value) {
        $('#pdate').value = iso(tm);
    }

    $('#pstyle').innerHTML = ['Budget', 'Mid-range', 'Luxury']
        .map(k => `<option value="${k}"${k == 'Mid-range' ? ' selected' : ''}>${esc(t(k))}</option>`)
        .join('');

    $('#pint').innerHTML = ['nature', 'adventure', 'heritage', 'relaxation', 'food']
        .map(k => `<label class="chk"><input type="checkbox" class="pi" value="${k}"> ${esc(t(k))}</label>`)
        .join('');
}

// =====================================
// RESTORE VISITOR'S TRIP DETAILS
// =====================================

function restorePendingPlan() {
    if (!pendingPlanForm) return;

    const p = pendingPlanForm;

    $('#pstart').value = p.start;
    $('#pdest').value = p.destination;
    $('#pdate').value = p.date;
    $('#pdays').value = p.days;
    $('#ptr').value = p.travellers;
    $('#pbud').value = p.budget;
    $('#pstyle').value = p.style;
    $('#pmode').value = p.mode;

    $$('.pi').forEach(input => {
        input.checked = p.interests.includes(input.value);
    });
}

// =====================================
// GENERATE TRIP
// =====================================

async function submitPlan(e) {
    e.preventDefault();

    // Only signed-in tourists can generate trips.
    if (!ME || ME.role !== 'user') {

        if (ME && ME.role === 'admin') {
            toast('Please use a tourist account to generate trips.');
            return;
        }

        // Preserve all entered details before opening login.
        pendingPlanForm = {
            start: $('#pstart').value,
            destination: $('#pdest').value,
            date: $('#pdate').value,
            days: $('#pdays').value,
            travellers: $('#ptr').value,
            budget: $('#pbud').value,
            style: $('#pstyle').value,
            mode: $('#pmode').value,
            interests: $$('.pi:checked').map(x => x.value)
        };

        showAuth('login');
        return;
    }

    const out = $('#pout');

    out.innerHTML = `<div class="empty">${esc(t('loading'))}</div>`;

    const body = {
        destination: $('#pdest').value,
        start_text: $('#pstart').value,
        start_date: $('#pdate').value,
        days: +$('#pdays').value,
        travellers: +$('#ptr').value,
        budget_total: $('#pbud').value || null,
        tier: $('#pstyle').value,
        mode: $('#pmode').value,
        interests: $$('.pi:checked').map(x => x.value)
    };

    const r = await call('POST', '/api/plan', body);

    if (!r.ok) {
        out.innerHTML = `<div class="demo">${esc(r.error === 'offline' ? t('offline_banner') : r.error)}</div>`;
        return;
    }

    renderPlan(r.data);
}

// =====================================
// BUDGET DISPLAY
// =====================================

const money = v => v == null ? unav() : inr(v);

// =====================================
// DISPLAY GENERATED TRIP
// =====================================

function renderPlan(p) {
    curPlan = p;

    const b = p.budget;
    const c = p.budget.comparison;
    const w = p.weather;
    const r = p.route;

    const dayHtml = p.itinerary.map(d => `
        <div class="day panel">
            <h4>
                ${esc(t('plan_day'))} ${d.day} · ${esc(d.date)}
                ${d.weather ? ` · ${esc(d.weather.summary || '')}, ${d.weather.temp_min_c}–${d.weather.temp_max_c} °C, ${d.weather.rain_mm} mm` : ''}
            </h4>

            ${d.stops.length ? `
                <ol>
                    ${d.stops.map(s => `
                        <li>
                            <b>${esc(s.name)}</b>
                            <span class="tag">${esc(kindLbl(s.kind))}</span>

                            ${s.leg_km != null ? `
                                <span class="small">+${s.leg_km} km, ~${s.leg_min} min</span>
                            ` : ''}

                            <div class="small">
                                ${esc(t('opening_hours'))}:
                                ${s.opening_hours ? esc(s.opening_hours) + ' (OSM)' : unav()}
                                ${s.charge || s.fee ? ' · ' + esc(s.charge || 'fee: ' + s.fee) : ''}
                                · ${esc(t('wheelchair'))}:
                                ${s.accessibility && s.accessibility.wheelchair ? esc(yn(s.accessibility.wheelchair)) : unav()}
                            </div>

                            ${s.wiki ? `
                                <div class="small">
                                    ${esc(s.wiki.text)}
                                    <a href="${esc(safeUrl(s.wiki.page_url))}" target="_blank" rel="noopener">Wikipedia</a>
                                </div>
                            ` : ''}

                            <a class="small" href="${esc(s.osm_url)}" target="_blank" rel="noopener">
                                ${esc(t('open_osm'))}
                            </a>
                        </li>
                    `).join('')}
                </ol>

                <p class="small">
                    ~${Math.round(d.visit_minutes / 60 * 10) / 10} h
                    (${esc(p.timing_assumptions)})
                </p>
            ` : `
                <p class="small">${esc(p.itinerary_note || t('unavailable'))}</p>
            `}

            ${d.lunch ? `
                <p>
                    🍽️ ${esc(t('plan_lunch'))}:
                    <b>${esc(d.lunch.name)}</b>
                    ${d.lunch.cuisine ? '(' + esc(d.lunch.cuisine) + ')' : ''}
                </p>
            ` : ''}

            ${d.dinner ? `
                <p>
                    🍽️ ${esc(t('plan_dinner'))}:
                    <b>${esc(d.dinner.name)}</b>
                    ${d.dinner.cuisine ? '(' + esc(d.dinner.cuisine) + ')' : ''}
                </p>
            ` : ''}
        </div>
    `).join('');

    $('#pout').innerHTML = `
        <div class="panel">
            <h3>
                ${esc(p.destination.name)} ·
                ${esc(p.inputs.start_date)} ·
                ${p.inputs.days} ${esc(t('days'))} ·
                ${p.inputs.travellers} ${esc(t('travellers'))}
            </h3>

            <p>
                ${esc(t('crowd_ai'))}:
                ${p.crowd ? riskTag(p.crowd.risk_level, ' · ' + esc(p.crowd.period)) : unav()}
                <span class="small">${esc(p.crowd_note || '')}</span>
            </p>

            <p>
                <button class="btn sm" onclick="savePlan()">
                    ${esc(t('plan_save'))}
                </button>

                <button class="btn alt sm" onclick="print()">
                    ${esc(t('plan_print'))}
                </button>
            </p>
        </div>

        ${p.warnings.map(x => `
            <div class="demo">${esc(x)}</div>
        `).join('')}

        ${p.ai_summary ? `
            <div class="panel">
                <h4>🤖 ${esc(t('ai_assistant'))}</h4>
                ${md(p.ai_summary)}
                <p class="small">AI-written from the facts in this plan only.</p>
            </div>
        ` : p.ai_summary_error ? `
            <div class="demo">${esc(p.ai_summary_error)}</div>
        ` : ''}

        <div class="panel">
            <h4>${esc(t('plan_route'))}</h4>

            ${r ? `
                <p>
                    ${esc(r.from.label)} → ${esc(p.destination.name)}:
                    <b>${r.distance_km} km</b>
                    ${r.duration_min ? ` · ${Math.floor(r.duration_min / 60)} h ${r.duration_min % 60} min by road` : ''}
                </p>

                ${r.approximate ? `
                    <p class="err">${esc(r.source)}</p>
                ` : srcLine(r.source, r.fetched_at)}

                <p class="small">
                    Train, bus and flight schedules and fares are not connected:
                    ${a_irctc()}
                </p>
            ` : `
                <p class="small">${esc(t('start_place'))}: ${unav()}</p>
            `}
        </div>

        <div class="panel">
            <h4>${esc(t('plan_weather'))}</h4>

            ${w.available ? `
                <div class="wrap-x">
                    <table class="ftab">
                        <tbody>
                            ${w.days.map(d => `
                                <tr>
                                    <td>${esc(d.date)}</td>
                                    <td>${esc(d.summary || '')}</td>
                                    <td>${d.temp_min_c}–${d.temp_max_c} °C</td>
                                    <td>${d.rain_mm} mm (${d.rain_chance_pct}%)</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>

                ${(w.advisories || []).map(a => `
                    <p>⚠️ ${esc(a.date)}: ${esc(a.text)}</p>
                `).join('')}

                ${srcLine(w.source, w.updated)}
            ` : ''}

            ${w.note ? `
                <p class="small">${esc(w.note)}</p>
            ` : ''}
        </div>

        <h3>${esc(t('plan_itinerary'))}</h3>

        ${dayHtml}

        <div class="panel">
            <h4>${esc(t('plan_stay'))}</h4>

            ${p.stay.options.length ? `
                ${p.stay.options.map(o => `
                    <p>
                        <b>${esc(o.name)}</b>
                        <span class="tag">${esc(kindLbl(o.kind))}</span>
                        <span class="tag">~${esc(o.approx_class)}</span>
                        ${contactHtml(o)}
                    </p>
                `).join('')}
            ` : `
                <p class="small">${unav()}</p>
            `}

            <p class="small">${esc(p.stay.note)}</p>
        </div>

        <div class="panel">
            <h4>${esc(t('plan_budget'))}</h4>

            <div class="wrap-x">
                <table class="ftab">
                    <tbody>
                        ${b.lines.map(l => `
                            <tr>
                                <td>${esc(l.label)}</td>
                                <td><b>${money(l.amount)}</b></td>
                                <td class="small">${esc(l.basis)}</td>
                            </tr>
                        `).join('')}

                        <tr>
                            <td><b>${esc(t('plan_total'))}</b></td>
                            <td><b>${inr(b.total)}</b></td>
                            <td class="small">
                                ${esc(t('plan_pp'))}: ${inr(b.per_person)}
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>

            ${c ? `
                <p>
                    <b style="color:${c.status == 'within' ? '#16a34a' : '#dc2626'}">
                        ${esc(c.status == 'within' ? t('plan_within') : t('plan_over'))}
                    </b>:
                    ${inr(c.budget)} vs ${inr(b.total)}
                    (${c.percent_of_budget}%)
                </p>
            ` : ''}

            ${b.note ? `
                <p class="small">${esc(b.note)}</p>
            ` : ''}

            <p class="small">
                <b>${esc(t('estimate'))}.</b>
                ${esc(t('plan_estimate_only'))}
                ${esc(b.disclaimer)}
            </p>

            ${p.savings.length ? `
                <h4>${esc(t('plan_tips'))}</h4>
                <ul class="facts">
                    ${p.savings.map(x => `<li>${esc(x)}</li>`).join('')}
                </ul>
            ` : ''}
        </div>

        <div class="panel">
            <h4>${esc(t('source'))}</h4>

            <ul class="facts">
                ${p.sources.map(s => `
                    <li>
                        ${s.url ? `
                            <a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">
                                ${esc(s.label)}
                            </a>
                        ` : esc(s.label)}

                        ${s.fetched_at ? ' · ' + esc(fmtT(s.fetched_at)) : ''}
                    </li>
                `).join('')}
            </ul>
        </div>
    `;
}

// =====================================
// OTHER PLANNER FUNCTIONS
// =====================================

const a_irctc = () =>
    `<a href="https://www.irctc.co.in" target="_blank" rel="noopener">IRCTC</a>`;

function savePlan() {
    if (!curPlan) return;

    if (!ME || ME.role !== 'user') {
        toast('Please sign in with a tourist account to save this trip.');
        showAuth('login');
        return;
    }

    Store.addTrip(
        `${curPlan.destination.name} · ${curPlan.inputs.start_date} · ${curPlan.inputs.days}d`,
        curPlan
    );
}

function resetPlan() {
    pendingPlanForm = null;
    curPlan = null;
    $('#pform').reset();
    $('#pout').innerHTML = '';
    initPlanner();
}

// =====================================
// PLANNER PAGE HOOK
// =====================================

HOOKS.planner = () => {
    if (!$('#pint').children.length) {
        initPlanner();
    }
};
