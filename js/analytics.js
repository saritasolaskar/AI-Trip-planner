
/* analytics.js: dashboard, explainable AI and tourism forecast */

let charts = [], dashAll = null, lastDash = null;

const PAL = [
    '#0f9d9a', '#0b2545', '#38bdf8', '#f59e0b',
    '#6366f1', '#ec4899', '#22c55e', '#dc2626'
];

const sd = () => $('#dd').value || 'all';


/* =========================================================
   MANAGEMENT DASHBOARD
========================================================= */

function mk(id, type, labels, data, label, colors) {
    if (typeof Chart == 'undefined' || !$(id)) return;

    charts.push(new Chart($(id), {
        type,
        data: {
            labels,
            datasets: [{
                label,
                data,
                backgroundColor: colors || PAL,
                borderColor: '#0f9d9a',
                tension: .3
            }]
        },
        options: {
            responsive: true,
            plugins: {
                title: {
                    display: true,
                    text: label
                },
                legend: {
                    display: type == 'doughnut'
                }
            }
        }
    }));
}


async function renderDash() {
    const sel = sd();
    const n = +$('#dr').value || 12;

    charts.forEach(c => c.destroy());
    charts = [];

    const r = await apiGet(
        `/api/dashboard?destination=${encodeURIComponent(sel)}&months=${n}`
    );

    if (!r) {
        $('#dstatus').textContent = t('offline_banner');

        ['#dstats', '#recs', '#xai'].forEach(s => {
            if ($(s)) $(s).innerHTML = '';
        });

        return;
    }

    if (sel != sd()) return;

    lastDash = r;

    const pd = r.per_destination || [];

    if (!pd.length) {
        $('#dstatus').textContent = 'No dashboard data is available.';
        return;
    }

    const avg = k => Math.round(
        pd.reduce((s, a) => s + Number(a[k] || 0), 0) / pd.length
    );

    const fm = x => Number(x || 0).toLocaleString('en-IN');

    const worst = ['High', 'Medium', 'Low'].find(
        x => pd.some(a => a.risk_level == x)
    ) || 'Low';

    const total = (r.arrivals || []).reduce((a, b) => a + b, 0);
    const last = (r.months || []).at(-1) || '';

    $('#dstatus').textContent =
        `Arrivals come from anonymised tourism dataset profiles, not actual live counts. Demand, readiness, sustainability and risk are AI model outputs.`;

    $('#dstats').innerHTML = [
        [fm(total), `Total arrivals (dataset ${r.year}, profiles)`],
        [
            fm(pd.reduce((s, a) => s + Number(a.predicted_arrivals || 0), 0)),
            `AI-predicted demand (${last})`
        ],
        [
            fm(pd.reduce((s, a) => s + Number(a.available_hotel_rooms || 0), 0)) + ' rooms',
            'Accommodation capacity (profile)'
        ],
        [avg('readiness_score') + '/100', 'Infrastructure readiness'],
        [avg('transport_reliability_score') + '/100', 'Transport reliability'],
        [avg('sustainability_score') + '/100', 'Sustainability'],
        [riskTag(worst), 'Overcrowding risk (AI estimate)']
    ].map(x => `
        <div class="stat">
            <b>${x[0]}</b>
            ${esc(x[1])}
        </div>
    `).join('');

    mk(
        '#c1',
        'line',
        r.months || [],
        r.arrivals || [],
        `Monthly tourist arrivals (dataset ${r.year})`
    );

    if (!dashAll) {
        dashAll = await apiGet('/api/dashboard?destination=all&months=1');
    }

    if (dashAll && dashAll.per_destination) {
        mk(
            '#c2',
            'bar',
            dashAll.per_destination.map(a =>
                (dest(a.destination) || { name: a.destination }).name
            ),
            dashAll.per_destination.map(a => a.predicted_arrivals),
            'AI-predicted visitors by destination (profile data)'
        );
    }

    const cats = {};

    DEST.forEach(d => {
        (d.categories || []).forEach(c => {
            cats[c] = (cats[c] || 0) + 1;
        });
    });

    mk(
        '#c3',
        'doughnut',
        Object.keys(cats).map(c => t(c)),
        Object.values(cats),
        'Destinations by category'
    );

    mk(
        '#c4',
        'bar',
        ['Infrastructure', 'Transport', 'Sustainability'],
        [
            avg('readiness_score'),
            avg('transport_reliability_score'),
            avg('sustainability_score')
        ],
        'Readiness indicators (AI / dataset)'
    );

    if (typeof Chart == 'undefined') {
        $('#dstatus').textContent +=
            ' Charts need internet to load Chart.js.';
    }

    const rec = [];

    if (worst == 'High') {
        rec.push(['👥', 'Manage overcrowding with timed entry and alternative attractions.']);
    }

    if (avg('readiness_score') < 75) {
        rec.push(['🏗️', 'Improve infrastructure readiness where the model scores it low.']);
    }

    if (avg('transport_reliability_score') < 75) {
        rec.push(['🚌', 'Improve public-transport reliability.']);
    }

    if (avg('sustainability_score') < 60) {
        rec.push(['♻️', 'Improve waste, water and sustainability practices.']);
    }

    if (!rec.length) {
        rec.push(['✅', 'The model outputs flag no urgent issue for this selection.']);
    }

    $('#recs').innerHTML =
        rec.map(x => `<li>${x[0]} ${esc(x[1])}</li>`).join('') +
        `<li class="small">Suggestions are generated from the model outputs above.</li>`;

    renderXai(sel == 'all' ? DEST[0] : dest(sel), sel == 'all');
}


function exportCSV() {
    if (!lastDash) {
        return toast(t('unavailable'));
    }

    const r = lastDash;

    const rows = [
        [
            'Source',
            'Anonymised Kaggle tourism dataset profiles + AI model outputs; not real destination counts'
        ],
        [],
        ['Month', 'Tourist arrivals (dataset profile)'],
        ...(r.months || []).map((m, i) => [m, r.arrivals[i]]),
        [],
        [
            'Destination',
            'AI-predicted arrivals',
            'Readiness',
            'Risk (AI estimate)',
            'Sustainability'
        ],
        ...(r.per_destination || []).map(a => [
            (dest(a.destination) || { name: a.destination }).name,
            a.predicted_arrivals,
            a.readiness_score,
            a.risk_level,
            a.sustainability_score
        ])
    ];

    const a = document.createElement('a');

    a.href = URL.createObjectURL(
        new Blob([
            rows.map(x =>
                x.map(c => '"' + String(c).replace(/"/g, '""') + '"').join(',')
            ).join('\n')
        ], { type: 'text/csv' })
    );

    a.download = 'tourismsense_dashboard.csv';
    a.click();
}


/* =========================================================
   EXPLAINABLE AI
========================================================= */

const xaiCache = {}, xaiTried = {};

const sgn = (v, u) => {
    const t = u(Math.abs(v));
    return (/^0(\.0)?( pts)?$/.test(t) ? '' : v >= 0 ? '+' : '−') + t;
};

const upC = v => v >= 0 ? '#0f9d9a' : '#dc2626';


function xRows(items, fmt) {
    const mx = Math.max(...items.map(i => Math.abs(i.v))) || 1;

    return items.map(i => `
        <div class="xrow">
            <span class="xn">${esc(i.n)}</span>
            <span class="xb">
                <i style="width:${Math.max(3, Math.abs(i.v) / mx * 100)}%;background:${upC(i.v)}"></i>
            </span>
            <span class="xv">${fmt(i.v)}</span>
            ${i.d ? `<span class="xd">${esc(i.d)}</span>` : ''}
        </div>
    `).join('');
}


function xaiHtml(e, d, example) {
    const nf = n => Math.round(n).toLocaleString('en-IN');

    const dm = e.demand;
    const rk = e.risk;
    const rd = e.readiness;
    const g = e.global;

    const gRows = k => {
        const it = Object.entries(g[k].permutation).sort(
            (a, b) => b[1].share - a[1].share
        );

        const mx = it.length ? (it[0][1].share || 1) : 1;

        return it.map(([n, v]) => `
            <div class="xrow">
                <span class="xn">${esc(n)}</span>
                <span class="xb">
                    <i style="width:${Math.max(2, v.share / mx * 100)}%;background:#0b2545"></i>
                </span>
                <span class="xv">${Math.round(v.share * 100)}%</span>
                <span class="xd">
                    ${g[k].builtin_share[n] == null ? '' :
                        'Internal count: ' + Math.round(g[k].builtin_share[n] * 100) + '%'}
                </span>
            </div>
        `).join('');
    };

    return `
        <p>
            <b>${example ? 'Example: ' : ''}${esc(d.name)}</b>,
            ${esc(e.period)}
            (dataset profile “${esc(e.dataset_destination)}”).
            ${example ? 'Pick a destination above to explain another one.' : ''}
        </p>

        <h4>Why ${nf(dm.prediction)} predicted arrivals?</h4>
        <p class="small">
            The average prediction is ${nf(dm.average)}
            (actual ${esc(e.period)} in the dataset: ${nf(dm.actual)}).
            Each factor moves the prediction away from that average:
        </p>

        ${xRows(dm.contributions.map(c => ({
            n: c.factor, v: c.effect, d: c.detail
        })), v => sgn(v, nf))}

        <h4>Why “${esc(rk.level)}” overcrowding risk?</h4>
        <p class="small">
            The model is ${Math.round(rk.probability * 100)}% confident in this level
            (the average is ${Math.round(rk.average_probability * 100)}%).
        </p>

        ${xRows(rk.contributions.map(c => ({
            n: c.factor, v: c.effect, d: c.detail
        })), v => sgn(v * 100, x => Math.round(x) + ' pts'))}

        <h4>Why readiness ${rd.score}/100?</h4>
        <p class="small">
            The readiness model uses six indicators.
            Typical score: ${rd.typical}.
        </p>

        ${xRows(rd.indicators.map(i => ({
            n: i.name,
            v: i.effect,
            d: 'score ' + i.value + ' vs typical ' + i.typical
        })), v => sgn(v, x => x.toFixed(1) + ' pts'))}

        <h4>What the models rely on overall</h4>
        <p class="small">
            Measured on unseen ${esc(g.test_years)} data:
            the share of accuracy that depends on each factor.
        </p>

        <p><b>Demand model</b></p>
        ${gRows('demand')}

        <p><b>Overcrowding-risk model</b></p>
        ${gRows('risk')}

        <p class="small">
            These come from the trained models.
            “+” pushes the number up, “−” pushes it down.
            The dataset profile stands in for ${esc(d.name)}.
        </p>
    `;
}


function renderXai(d, example) {
    if (!d) {
        $('#xai').innerHTML = '<p>Destination information is unavailable.</p>';
        return;
    }

    const e = xaiCache[d.id];

    if (e) {
        $('#xai').innerHTML = xaiHtml(e, d, example);
        return;
    }

    $('#xai').innerHTML =
        `<p>${esc(apiUp === false ? t('offline_banner') : t('loading'))}</p>`;

    if (xaiTried[d.id]) return;

    xaiTried[d.id] = 1;

    apiGet('/api/explain?destination=' + encodeURIComponent(d.id) + '&month=12')
        .then(r => {
            if (!r) {
                xaiTried[d.id] = 0;
                $('#xai').innerHTML = `<p>${esc(t('unavailable'))}</p>`;
                return;
            }

            xaiCache[d.id] = r;

            const c = sd() == 'all' ? DEST[0] : dest(sd());

            if (c && c.id == d.id && $('#xai')) {
                renderXai(d, example);
            }
        })
        .catch(() => {
            xaiTried[d.id] = 0;
            $('#xai').innerHTML = '<p>Could not load explainability information.</p>';
        });
}


/* =========================================================
   USER-FRIENDLY TOURISM FORECAST
========================================================= */

let fcChart = null;
let forecastRequest = 0;

const pct = x => Math.round(Number(x || 0) * 1000) / 10 + '%';

function forecastNumber(value) {
    return Number(value || 0).toLocaleString('en-IN');
}


function forecastClear() {
    if (fcChart) {
        fcChart.destroy();
        fcChart = null;
    }
}


function forecastError(message) {
    forecastClear();

    $('#fnote').textContent = message;

    $('#fstats').innerHTML = `
        <div class="empty">
            <b>Forecast could not be loaded.</b>
            <p>${esc(message)}</p>
        </div>
    `;

    $('#ftable').innerHTML = '';

    $('#facc').innerHTML = '';

    $('#fchartbox').innerHTML = `
        <div class="empty">
            The visitor trend chart is unavailable until the forecast service works.
        </div>
    `;
}


/* ---------------------------------------------------------
   LOAD FORECAST
--------------------------------------------------------- */

async function renderForecast() {
    const requestId = ++forecastRequest;

    const sel = $('#fd')?.value || 'all';
    const n = Number($('#fh')?.value) || 12;

    $('#fnote').textContent = 'Preparing your tourism forecast...';
    $('#fstats').innerHTML = '';
    $('#ftable').innerHTML = '';
    $('#facc').innerHTML = 'Checking model reliability...';

    forecastClear();

    $('#fchartbox').innerHTML = `
        <canvas id="fchart" aria-label="Tourism visitor forecast" role="img"></canvas>
    `;

    /*
      IMPORTANT FIX:
      Use call() instead of apiGet().
      apiGet() returns null for every non-200 response and hides
      the actual error returned by Flask.
    */

    let response;

    try {
        response = await call(
            'GET',
            '/api/forecast?destination=' +
            encodeURIComponent(sel) +
            '&months=' + encodeURIComponent(n)
        );
    } catch (error) {
        if (requestId !== forecastRequest) return;

        forecastError('Could not contact the forecast server: ' + error.message);
        return;
    }

    if (requestId !== forecastRequest) return;

    if (!response || !response.ok) {
        const status = response?.status
            ? ` (HTTP ${response.status})`
            : '';

        const message =
            response?.data?.error ||
            response?.error ||
            'The Flask forecast API did not return a valid response.';

        forecastError(message + status);
        return;
    }

    const r = response.data;

    if (!r || !Array.isArray(r.forecast) || !r.summary) {
        forecastError(
            r?.error ||
            'The forecast API responded, but its data format is incomplete.'
        );
        return;
    }

    const f = r.forecast;
    const up = f.filter(x => x.upcoming);
    const one = sel !== 'all';
    const s = r.summary;
    const a = r.accuracy || {};
    const fm = forecastNumber;

    if (!up.length) {
        forecastError(
            'No upcoming forecast months were returned. Check the forecast dataset and selected destination.'
        );
        return;
    }

    /* ---------------------------------
       FORECAST EXPLANATION
    --------------------------------- */

    $('#fnote').innerHTML = `
        <b>How to understand this forecast</b>

        <p>
            The model uses historical tourism data to estimate future visitor numbers.
            These are predictions, not live visitor counts.
        </p>

        <p>
            Historical dataset available until:
            <b>${esc(r.data_ends || 'Not specified')}</b>
        </p>

        <p>
            Dataset profile:
            <b>${esc(r.dataset_destination || 'Mapped tourism profiles')}</b>
        </p>

        <p>
            Future visitor numbers may change because of festivals, weather,
            holidays, local events and other factors.
        </p>

        ${r.note ? `<p>${esc(r.note)}</p>` : ''}
    `;


    /* ---------------------------------
       FORECAST SUMMARY CARDS
    --------------------------------- */

    const peak = s.peak || {};
    const quiet = s.quietest || {};

    const crowdText = one
        ? (
            s.high_risk_months && s.high_risk_months.length
                ? s.high_risk_months.length + ' month(s)'
                : 'None identified'
        )
        : (
            s.most_high_risk
                ? s.most_high_risk.count + ' of ' + s.most_high_risk.of + ' destinations'
                : 'Not available'
        );

    const crowdDescription = one
        ? 'Months with estimated High crowd risk'
        : 'Destinations with High crowd risk in ' +
            (s.most_high_risk?.label || 'the selected period');

    $('#fstats').innerHTML = `
        <div class="forecast-highlight">
            <span class="forecast-icon">👥</span>
            <span class="forecast-kicker">Expected visitors</span>
            <strong>${fm(s.total)}</strong>
            <small>Estimated over the next ${n} months</small>
        </div>

        <div class="forecast-card">
            <span class="forecast-icon">📈</span>
            <span class="forecast-kicker">Busiest month</span>
            <strong>${esc(peak.label || 'Unavailable')}</strong>
            <small>${fm(peak.predicted_arrivals)} expected visitors</small>
            <span class="forecast-tip">Consider planning ahead.</span>
        </div>

        <div class="forecast-card">
            <span class="forecast-icon">🌿</span>
            <span class="forecast-kicker">Quietest month</span>
            <strong>${esc(quiet.label || 'Unavailable')}</strong>
            <small>${fm(quiet.predicted_arrivals)} expected visitors</small>
            <span class="forecast-tip">Potentially quieter travel period.</span>
        </div>

        <div class="forecast-card">
            <span class="forecast-icon">⚠️</span>
            <span class="forecast-kicker">Crowd outlook</span>
            <strong>${esc(crowdText)}</strong>
            <small>${esc(crowdDescription)}</small>
        </div>
    `;


    /* ---------------------------------
       HISTORICAL + PREDICTED CHART
    --------------------------------- */

    const history = r.history || { labels: [], values: [] };
    const hl = history.labels || [];
    const hv = history.values || [];

    const labels = hl.concat(up.map(x => x.label));

    const last = hv.length ? hv[hv.length - 1] : null;

    const bridge = Array(Math.max(0, hl.length - 1)).fill(null);

    const forecastLine = bridge.concat(
        [last],
        up.map(x => x.predicted_arrivals)
    );

    const lowLine = bridge.concat(
        [last],
        up.map(x => x.low)
    );

    const highLine = bridge.concat(
        [last],
        up.map(x => x.high)
    );

    if (typeof Chart == 'undefined') {
        $('#fchartbox').innerHTML = `
            <div class="empty">
                Chart library could not load.
                The monthly forecast below is still available.
            </div>
        `;
    } else {
        $('#fchartbox').innerHTML = `
            <canvas id="fchart" aria-label="Tourism visitor forecast" role="img"></canvas>
        `;

        fcChart = new Chart($('#fchart'), {
            type: 'line',

            data: {
                labels,

                datasets: [
                    {
                        label: 'Historical visitors',
                        data: hv.concat(Array(up.length).fill(null)),
                        borderColor: '#0b2545',
                        backgroundColor: '#0b2545',
                        borderWidth: 3,
                        tension: .3,
                        pointRadius: 2
                    },
                    {
                        label: 'AI predicted visitors',
                        data: forecastLine,
                        borderColor: '#0f9d9a',
                        backgroundColor: '#0f9d9a',
                        borderDash: [6, 5],
                        borderWidth: 3,
                        tension: .3,
                        pointRadius: 3
                    },
                    {
                        label: 'Lower possible range',
                        data: lowLine,
                        borderColor: 'transparent',
                        backgroundColor: 'rgba(15,157,154,.15)',
                        pointRadius: 0,
                        fill: '+1',
                        tension: .3
                    },
                    {
                        label: 'Upper possible range',
                        data: highLine,
                        borderColor: 'transparent',
                        backgroundColor: 'rgba(15,157,154,.15)',
                        pointRadius: 0,
                        fill: false,
                        tension: .3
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
                        display: true
                    },

                    tooltip: {
                        callbacks: {
                            label: ctx =>
                                ctx.dataset.label + ': ' +
                                fm(ctx.parsed.y) + ' visitors'
                        }
                    }
                },

                scales: {
                    y: {
                        beginAtZero: true,
                        title: {
                            display: true,
                            text: 'Number of visitors'
                        },
                        ticks: {
                            callback: value => fm(value)
                        }
                    },

                    x: {
                        title: {
                            display: true,
                            text: 'Month'
                        }
                    }
                }
            }
        });
    }


    /* ---------------------------------
       MONTH-BY-MONTH FORECAST
    --------------------------------- */

    $('#ftable').innerHTML = up.map(x => {
        let riskText = '';

        if (one) {
            const color =
                (typeof RISKC != 'undefined' && RISKC[x.risk_level])
                    ? RISKC[x.risk_level]
                    : '#64748b';

            const probabilities = x.risk_probabilities || {};

            const confidence = Math.max(
                0,
                ...Object.values(probabilities).map(Number)
            );

            riskText = `
                <span class="forecast-risk" style="color:${color}">
                    ${esc(x.risk_level || 'Unavailable')} crowd risk
                    ${Object.keys(probabilities).length
                        ? '(' + Math.round(confidence * 100) + '% confidence)'
                        : ''}
                </span>
            `;
        } else {
            riskText = `
                <span class="forecast-risk">
                    ${Number(x.high_risk_destinations || 0)} of
                    ${Number(x.destination_count || 0)}
                    destinations may have High risk
                </span>
            `;
        }

        return `
            <article class="forecast-month">
                <div class="forecast-month-main">
                    <strong>${esc(x.label)}</strong>
                    <span>${fm(x.predicted_arrivals)} expected visitors</span>
                </div>

                <div class="forecast-month-detail">
                    <span class="small">
                        Possible range:
                        ${fm(x.low)} – ${fm(x.high)}
                    </span>

                    ${riskText}
                </div>
            </article>
        `;
    }).join('');


    /* ---------------------------------
       MODEL RELIABILITY
    --------------------------------- */

    const a1 = a['1'];
    const a2 = a['2'];

    if (a1) {
        $('#facc').innerHTML = `
            <div class="reliability-grid">
                <div>
                    <strong>${pct(a1.mape)}</strong>
                    <span>Average visitor prediction error (first year)</span>
                </div>

                <div>
                    <strong>${Math.round(Number(a1.risk_accuracy || 0) * 100)}%</strong>
                    <span>Historical crowd-risk classification accuracy</span>
                </div>
            </div>

            <h4>What does prediction error mean?</h4>

            <p>
                During historical testing, the first-year visitor predictions
                differed from the actual dataset values by approximately
                <b>${pct(a1.mape)}</b> on average.
            </p>

            ${a2 ? `
                <p>
                    The second-year visitor prediction error was approximately
                    <b>${pct(a2.mape)}</b>.
                </p>
            ` : ''}

            <p>
                The model was compared with a simple baseline that repeats
                last year's visitor figure. Its baseline error was approximately
                <b>${pct(a1.mape_baseline)}</b>.
            </p>

            <p>
                The combined prediction for all destinations had an error of
                approximately <b>${pct(a1.mape_total)}</b>.
            </p>

            <p>
                The crowd-risk model matched the historical risk category
                approximately
                <b>${Math.round(Number(a1.risk_accuracy || 0) * 100)}%</b>
                of the time.
            </p>

            <p class="small">
                These values come from historical model testing, not live
                monitoring of actual tourist locations. Future results may differ.
            </p>
        `;
    } else {
        $('#facc').innerHTML = `
            <p>
                The model uses historical tourism patterns to estimate future
                visitor numbers.
            </p>

            <p class="small">
                A separate historical reliability report is not available
                for this selection.
            </p>
        `;
    }
}


/* =========================================================
   REGISTER PAGE HOOKS
========================================================= */

HOOKS.dash = renderDash;
HOOKS.forecast = renderForecast;
