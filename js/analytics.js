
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
   EXPLAINABLE AI - SIMPLIFIED FOR TOURISTS
========================================================= */

const xaiCache = {}, xaiTried = {};


function xaiNumber(value) {
    const n = Number(value);

    return Number.isFinite(n)
        ? Math.round(n).toLocaleString('en-IN')
        : 'Not available';
}


function xaiPercent(value) {
    const n = Number(value);

    return Number.isFinite(n)
        ? Math.round(n * 100) + '%'
        : 'Not available';
}


function xaiLevel(value) {
    const level = String(value || '').toLowerCase();

    if (level.includes('high')) return 'High';
    if (level.includes('medium')) return 'Medium';
    if (level.includes('low')) return 'Low';

    return value || 'Not available';
}


function xaiLevelColor(value) {
    const level = xaiLevel(value);

    if (level === 'High') return '#dc2626';
    if (level === 'Medium') return '#d97706';
    if (level === 'Low') return '#0f9d9a';

    return '#64748b';
}


function xaiTopFactors(items, limit = 2) {
    if (!Array.isArray(items) || !items.length) {
        return `
            <p class="small">
                Detailed factor information is not available.
            </p>
        `;
    }

    const selected = [...items]
        .filter(item => Number.isFinite(Number(item.effect)))
        .sort((a, b) =>
            Math.abs(Number(b.effect)) - Math.abs(Number(a.effect))
        )
        .slice(0, limit);

    if (!selected.length) {
        return `
            <p class="small">
                Detailed factor information is not available.
            </p>
        `;
    }

    return selected.map(item => {
        const effect = Number(item.effect);
        const direction = effect > 0
            ? 'Increases the prediction'
            : effect < 0
                ? 'Decreases the prediction'
                : 'Small influence';

        return `
            <div class="xai-factor">
                <div>
                    <b>${esc(item.factor || 'Other factor')}</b>
                    <p class="small">${esc(item.detail || direction)}</p>
                </div>
                <span class="forecast-tip">${direction}</span>
            </div>
        `;
    }).join('');
}


function xaiHtml(e, d, example) {
    const dm = e.demand || {};
    const rk = e.risk || {};
    const rd = e.readiness || {};

    const demandValue = xaiNumber(dm.prediction);
    const riskLevel = xaiLevel(rk.level);

    const readinessValue = Number(rd.score);
    const hasReadiness = Number.isFinite(readinessValue);

    const demandFactors = xaiTopFactors(dm.contributions, 2);
    const riskFactors = xaiTopFactors(rk.contributions, 2);

    let travelTip = 'Check local conditions before finalising your travel plans.';

    if (riskLevel === 'High') {
        travelTip = 'Visit popular attractions early and consider quieter alternatives.';
    } else if (riskLevel === 'Medium') {
        travelTip = 'Plan popular attractions in advance and avoid peak visiting hours.';
    } else if (riskLevel === 'Low') {
        travelTip = 'This period may offer a more relaxed sightseeing experience.';
    }

    return `
        <div class="xai-simple">

            <div class="xai-intro">
                <p class="small">
                    ${example ? 'Example destination: ' : ''}
                    <b>${esc(d.name)}</b>
                    ${e.period ? ' · ' + esc(e.period) : ''}
                </p>

                <p>
                    Here is a quick explanation of what influenced
                    the model's prediction.
                </p>
            </div>

            <div class="xai-summary-grid">

                <div class="xai-summary-card">
                    <span class="xai-symbol">👥</span>
                    <span class="small">Predicted visitors</span>
                    <strong>${demandValue}</strong>
                    <span class="small">AI-estimated demand</span>
                </div>

                <div class="xai-summary-card">
                    <span class="xai-symbol">⚠️</span>
                    <span class="small">Crowd risk</span>
                    <strong style="color:${xaiLevelColor(riskLevel)}">
                        ${esc(riskLevel)}
                    </strong>
                    <span class="small">Estimated crowd-risk category</span>
                </div>

                ${hasReadiness ? `
                    <div class="xai-summary-card">
                        <span class="xai-symbol">🏗️</span>
                        <span class="small">Infrastructure readiness</span>
                        <strong>${readinessValue}/100</strong>
                        <span class="small">Destination profile score</span>
                    </div>
                ` : ''}

            </div>

            <details class="xai-details">
                <summary>
                    <b>What influenced visitor demand?</b>
                    <span class="small">View the main factors</span>
                </summary>

                <div class="xai-detail-content">
                    ${demandFactors}
                </div>
            </details>

            <details class="xai-details">
                <summary>
                    <b>Why this crowd-risk level?</b>
                    <span class="small">View the main factors</span>
                </summary>

                <div class="xai-detail-content">
                    <p class="small">
                        ${rk.probability == null
                            ? 'The model returned a crowd-risk category.'
                            : 'Model confidence in this risk category: ' +
                                xaiPercent(rk.probability)}
                    </p>
                    ${riskFactors}
                </div>
            </details>

            <div class="xai-travel-tip">
                <b>💡 Travel tip</b>
                <p>${esc(travelTip)}</p>
            </div>

            <p class="small xai-disclaimer">
                These are AI estimates based on historical tourism data
                and destination profiles. They are not live visitor counts
                or real-time crowd measurements.
            </p>

        </div>
    `;
}


function renderXai(d, example) {
    if (!d) {
        $('#xai').innerHTML =
            '<p>Destination information is unavailable.</p>';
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
            $('#xai').innerHTML =
                '<p>Could not load explainability information.</p>';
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
   ACCURACY DISPLAY
--------------------------------------------------------- */

function accuracyValue(value) {
    if (
        value === null ||
        value === undefined ||
        !Number.isFinite(Number(value))
    ) {
        return 'Not available';
    }

    return pct(value);
}


function renderAccuracy(data) {
    const accuracy = data || {};
    const byYear = accuracy.by_year_ahead || accuracy;

    const records = [
        { label: '1 year ahead', data: byYear['1'] },
        { label: '2 years ahead', data: byYear['2'] },
        { label: '3 years ahead', data: byYear['3'] }
    ];

    if (!records.some(item => item.data)) {
        return `
            <div class="empty">
                <b>Historical accuracy information is unavailable.</b>
                <p class="small">
                    The forecast is available, but historical testing
                    results were not returned.
                </p>
            </div>
        `;
    }

    return `
        <div class="reliability-grid">
            ${records.map(item => `
                <div class="forecast-card">
                    <span class="forecast-kicker">${item.label}</span>
                    <strong>
                        ${item.data
                            ? accuracyValue(item.data.mape)
                            : 'N/A'}
                    </strong>
                    <small>Average visitor prediction error</small>
                </div>
            `).join('')}
        </div>

        <h4>Visitor prediction comparison</h4>

        <p class="small">
            MAPE measures the average percentage difference between
            predicted visitor numbers and actual historical values.
            Lower is better.
        </p>

        <div class="table-wrap">
            <table class="data-table">
                <thead>
                    <tr>
                        <th>Period</th>
                        <th>Model error</th>
                        <th>Baseline error</th>
                        <th>Result</th>
                    </tr>
                </thead>
                <tbody>
                    ${records.map(item => {
                        const d = item.data;

                        if (!d) {
                            return `
                                <tr>
                                    <td>${item.label}</td>
                                    <td colspan="3">Not available</td>
                                </tr>
                            `;
                        }

                        const model = Number(d.mape);
                        const baseline = Number(d.mape_baseline);

                        let comparison = 'Not available';

                        if (
                            Number.isFinite(model) &&
                            Number.isFinite(baseline)
                        ) {
                            comparison = model < baseline
                                ? 'Better than baseline'
                                : model > baseline
                                    ? 'Higher error than baseline'
                                    : 'Equal to baseline';
                        }

                        return `
                            <tr>
                                <td>${item.label}</td>
                                <td>${accuracyValue(d.mape)}</td>
                                <td>${accuracyValue(d.mape_baseline)}</td>
                                <td>${comparison}</td>
                            </tr>
                        `;
                    }).join('')}
                </tbody>
            </table>
        </div>

        <h4>Crowd-risk model performance</h4>

        <p class="small">
            Risk accuracy measures how often the model correctly classified
            historical crowd-risk categories. High-risk recall measures
            how many actual high-risk cases it identified.
        </p>

        <div class="table-wrap">
            <table class="data-table">
                <thead>
                    <tr>
                        <th>Period</th>
                        <th>Risk accuracy</th>
                        <th>High-risk recall</th>
                        <th>Test records</th>
                    </tr>
                </thead>
                <tbody>
                    ${records.map(item => {
                        const d = item.data;

                        if (!d) {
                            return `
                                <tr>
                                    <td>${item.label}</td>
                                    <td colspan="3">Not available</td>
                                </tr>
                            `;
                        }

                        return `
                            <tr>
                                <td>${item.label}</td>
                                <td>${accuracyValue(d.risk_accuracy)}</td>
                                <td>${accuracyValue(d.high_recall)}</td>
                                <td>${forecastNumber(d.n)}</td>
                            </tr>
                        `;
                    }).join('')}
                </tbody>
            </table>
        </div>

        <p class="small">
            These results come from historical backtesting, not live
            monitoring of actual tourist locations. Historical performance
            does not guarantee future accuracy.
        </p>
    `;
}


/* ---------------------------------------------------------
   LOAD FORECAST
--------------------------------------------------------- */

async function renderForecast() {
    const requestId = ++forecastRequest;

    const sel = $('#fd')?.value || 'all';
    const n = Number($('#fh')?.value) || 12;

    $('#fnote').textContent = '';
    $('#fstats').innerHTML = '';
    $('#ftable').innerHTML = '';
    $('#facc').innerHTML = 'Checking model reliability...';

    forecastClear();

    $('#fchartbox').innerHTML = `
        <canvas id="fchart" aria-label="Tourism visitor forecast" role="img"></canvas>
    `;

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
       UNDERSTANDING PREDICTION ACCURACY
    --------------------------------- */

    $('#facc').innerHTML = renderAccuracy(a);
}


/* =========================================================
   REGISTER PAGE HOOKS
========================================================= */

HOOKS.dash = renderDash;
HOOKS.forecast = renderForecast;
