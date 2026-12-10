
/*
  TourismSense AI - Travel Insights

  Weather:
  Historical monthly weather for the selected destination
  and planned travel month.

  Crowd:
  AI-based crowd risk for the selected destination
  and planned travel month.

  Infrastructure:
  Estimated infrastructure readiness using six
  historical dataset indicators.

  Suggestion:
  Simple tourist-friendly recommendation based on
  the predicted crowd risk.
*/

let insightsDesignReady = false;
let insightsRequestNumber = 0;


// --------------------------------------------------
// 1. INSIGHTS PAGE DESIGN
// --------------------------------------------------

function setupInsightsDesign() {

    if (insightsDesignReady) return;

    const page = $('#p-insights');

    if (!page) return;

    page.innerHTML = `

        <div class="insights-heading">

            <h2>Travel Insights – Know Before You Go</h2>

            <p class="small">
                Check typical weather, expected crowd conditions
                and estimated infrastructure readiness before
                planning your visit.
            </p>

        </div>

        <div class="panel insights-filters">

            <div class="row">

                <div>
                    <label for="id">
                        Select destination
                    </label>

                    <select id="id"></select>
                </div>

                <div>
                    <label for="im">
                        Select your planned travel month
                    </label>

                    <select id="im"></select>
                </div>

            </div>

        </div>


        <!-- WEATHER SECTION -->

        <section class="insights-section">

            <h3>🌤️ Expected weather</h3>

            <p class="small">
                Understand the typical weather conditions
                at your destination during your selected month.
            </p>

            <div id="iweather">

                <p class="small">
                    Checking historical weather information...
                </p>

            </div>

        </section>


        <!-- CROWD SECTION -->

        <section class="insights-section">

            <h3>👥 Expected tourist crowd</h3>

            <p class="small">
                Know whether your selected month may be busy.
            </p>

            <div id="icrowd">

                <p class="small">
                    Checking expected crowd conditions...
                </p>

            </div>

        </section>


        <!-- INFRASTRUCTURE READINESS SECTION -->

        <section class="insights-section">

            <h3>🏗️ Infrastructure readiness</h3>

            <p class="small">
                Understand how well the destination's
                infrastructure may support visitors.
            </p>

            <div id="iinfrastructure">

                <p class="small">
                    Checking infrastructure readiness...
                </p>

            </div>

        </section>


        <!-- TRAVEL SUGGESTION -->

        <section class="insights-section">

            <h3>💡 Travel suggestion</h3>

            <p class="small">
                A simple suggestion based on the expected crowd.
            </p>

            <div id="itip" class="panel">

                Preparing your travel suggestion...

            </div>

        </section>


        <p class="src">

            Weather: Open-Meteo Historical Weather Archive.

            Crowd prediction: TourismSense AI historical
            tourism dataset.

            Infrastructure readiness: Estimated using six
            infrastructure indicators from the available
            historical dataset profile.

            Weather values are historical averages, not
            future forecasts.

            Crowd predictions and infrastructure readiness
            are estimates, not live measurements.

        </p>

    `;


    // Page-specific styling.
    if (!$('#insights-page-style')) {

        const style = document.createElement('style');

        style.id = 'insights-page-style';

        style.textContent = `

            .insights-heading {
                margin-bottom: 1.2rem;
            }

            .insights-heading h2 {
                margin-bottom: 0.4rem;
            }

            .insights-filters {
                margin-bottom: 1.5rem;
            }

            .insights-section {
                margin-top: 1.5rem;
                margin-bottom: 1.5rem;
            }

            .insights-section h3 {
                margin-bottom: 0.35rem;
            }

            .insights-section > .small {
                margin-bottom: 0.8rem;
            }

            #itip {
                line-height: 1.7;
            }


            /* CROWD RESULT */

            .insight-risk-result {
                margin-top: 14px;
                padding: 18px;
                border-radius: 12px;
                background: var(--card, #fff);
                border: 1px solid var(--border, #e2e8f0);
            }

            .insight-risk-heading {
                display: block;
                font-size: 0.95rem;
                margin-bottom: 12px;
                color: var(--muted, #64748b);
            }

            .insight-risk-value {
                display: flex;
                align-items: center;
                flex-wrap: wrap;
                gap: 14px;
            }

            .insight-risk-value > * {
                font-size: 1.5rem !important;
                font-weight: 900 !important;
                padding: 9px 16px !important;
            }

            .insight-risk-percent {
                font-size: 2rem;
                font-weight: 900;
                line-height: 1.2;
            }

            .insight-risk-explanation {
                margin-top: 12px;
                font-size: 0.88rem;
                color: var(--muted, #64748b);
            }


            /* WEATHER GRID */

            .monthly-weather-grid {
                display: grid;
                grid-template-columns:
                    repeat(auto-fit, minmax(145px, 1fr));
                gap: 12px;
                margin: 14px 0;
            }

            .monthly-weather-item {
                padding: 14px;
                border: 1px solid var(--border, #e2e8f0);
                border-radius: 10px;
                background: var(--card, #fff);
            }

            .monthly-weather-item b {
                display: block;
                font-size: 1.35rem;
                margin-bottom: 5px;
            }

            .monthly-weather-item span {
                font-size: 0.85rem;
                color: var(--muted, #64748b);
            }


            /* INFRASTRUCTURE READINESS */

            .infrastructure-card {
                margin-top: 12px;
                padding: 18px;
                border-radius: 12px;
                background: var(--card, #fff);
                border: 1px solid var(--border, #e2e8f0);
            }

            .infrastructure-top {
                display: flex;
                justify-content: space-between;
                align-items: center;
                flex-wrap: wrap;
                gap: 12px;
                margin-bottom: 14px;
            }

            .infrastructure-score {
                font-size: 2rem;
                font-weight: 900;
                line-height: 1.2;
            }

            .infrastructure-status {
                display: inline-block;
                padding: 7px 12px;
                border-radius: 20px;
                font-size: 0.85rem;
                font-weight: 700;
                background: var(--soft, #f1f5f9);
                border: 1px solid var(--border, #e2e8f0);
            }

            .infrastructure-progress {
                width: 100%;
                height: 12px;
                overflow: hidden;
                border-radius: 20px;
                background: var(--border, #e2e8f0);
                margin: 12px 0 16px;
            }

            .infrastructure-progress-fill {
                height: 100%;
                border-radius: 20px;
                background: var(--primary, #2563eb);
                transition: width 0.4s ease;
            }

            .infrastructure-description {
                font-size: 0.9rem;
                line-height: 1.6;
                color: var(--muted, #64748b);
                margin-top: 12px;
            }

            .infrastructure-scale {
                display: flex;
                justify-content: space-between;
                gap: 8px;
                flex-wrap: wrap;
                font-size: 0.78rem;
                color: var(--muted, #64748b);
            }

        `;

        document.head.appendChild(style);
    }


    // Populate destination dropdown.
    const destinationSelect = $('#id');

    if (destinationSelect) {

        destinationSelect.innerHTML = DEST.map(d => `

            <option value="${esc(d.id)}">
                ${esc(d.name)}
            </option>

        `).join('');

    }


    // Populate month dropdown.
    const monthSelect = $('#im');

    if (monthSelect) {

        monthSelect.innerHTML = MON.map((month, index) => `

            <option value="${index + 1}">
                ${month}
            </option>

        `).join('');

        monthSelect.value = String(
            new Date().getMonth() + 1
        );

    }


    // Refresh insights when destination or month changes.
    destinationSelect?.addEventListener(
        'change',
        renderInsights
    );

    monthSelect?.addEventListener(
        'change',
        renderInsights
    );

    insightsDesignReady = true;
}


// --------------------------------------------------
// 2. MONTHLY WEATHER DISPLAY
// --------------------------------------------------

async function monthlyWeatherInto(sel, id, month) {

    const el = $(sel);

    if (!el) return;

    el.innerHTML = `

        <p class="small">
            Checking historical weather for the selected month...
        </p>

    `;

    try {

        const response = await apiGet(
            `/api/weather?destination=${encodeURIComponent(id)}&month=${encodeURIComponent(month)}`
        );

        if ($(sel) !== el) return;

        if (
            !response ||
            response.average_max_temp_c == null ||
            response.average_min_temp_c == null
        ) {

            throw new Error(
                response?.error ||
                'Monthly weather information was not returned.'
            );

        }

        const destination =
            dest(id)?.name || id;

        const monthName =
            MON[Number(month) - 1] || 'Selected month';

        const maxTemp =
            Number(response.average_max_temp_c).toFixed(1);

        const minTemp =
            Number(response.average_min_temp_c).toFixed(1);

        const rainfall =
            response.average_rainfall_mm == null
                ? 'Not available'
                : `${Number(response.average_rainfall_mm).toFixed(1)} mm`;

        const rainyDays =
            response.rainy_days == null
                ? 'Not available'
                : response.rainy_days;

        el.innerHTML = `

            <div class="panel">

                <div class="small">
                    Typical weather in ${esc(destination)}
                    during ${esc(monthName)}
                </div>

                <div class="monthly-weather-grid">

                    <div class="monthly-weather-item">

                        <b>
                            ${minTemp}°C – ${maxTemp}°C
                        </b>

                        <span>
                            Average temperature range
                        </span>

                    </div>


                    <div class="monthly-weather-item">

                        <b>${esc(rainfall)}</b>

                        <span>
                            Average daily rainfall
                        </span>

                    </div>


                    <div class="monthly-weather-item">

                        <b>${esc(rainyDays)}</b>

                        <span>
                            Days with at least 1 mm rainfall
                            across the historical data
                        </span>

                    </div>


                    <div class="monthly-weather-item">

                        <b>
                            ${esc(response.common_weather || 'Variable')}
                        </b>

                        <span>
                            Most frequently recorded weather condition
                        </span>

                    </div>

                </div>

                <p class="small">

                    Historical period analysed:
                    ${esc(response.years_used || 'Previous years')}

                </p>

                <p class="small">

                    ${esc(response.note || 'Historical monthly weather averages.')}

                </p>

                <p class="small">

                    Source: ${esc(response.source || 'Open-Meteo')}

                    ${response.stale ? ' · Previously cached data' : ''}

                </p>

            </div>

        `;

        return response;

    } catch (error) {

        console.error(
            'Monthly weather error:',
            error
        );

        if ($(sel) !== el) return;

        el.innerHTML = `

            <div class="demo">

                Historical weather information is currently unavailable.

                Please check your internet connection and try again.

            </div>

        `;

        return null;
    }
}


// --------------------------------------------------
// 3. INFRASTRUCTURE READINESS DISPLAY
// --------------------------------------------------

function renderInfrastructureReadiness(data, destination) {

    const el = $('#iinfrastructure');

    if (!el) return;

    // Handle missing information.
    if (
        !data ||
        data.readiness_score == null ||
        !Number.isFinite(Number(data.readiness_score))
    ) {

        el.innerHTML = `

            <div class="demo">

                Infrastructure readiness information
                is currently unavailable.

            </div>

        `;

        return;
    }


    // Keep the displayed score between 0 and 100.
    const score = Math.max(
        0,
        Math.min(
            100,
            Number(data.readiness_score)
        )
    );

    const displayedScore = score.toFixed(1);


    // Use the status returned by the backend.
    const status =
        data.status ||
        (
            score >= 75
                ? 'Good'
                : score >= 50
                    ? 'Moderate'
                    : 'Needs Improvement'
        );

    const note =
        data.note ||
        'Estimated using historical infrastructure indicators.';


    el.innerHTML = `

        <div class="infrastructure-card">

            <div class="infrastructure-top">

                <div>

                    <div class="small">
                        Estimated readiness score
                    </div>

                    <div class="infrastructure-score">
                        ${displayedScore}/100
                    </div>

                </div>

                <span class="infrastructure-status">
                    ${esc(status)}
                </span>

            </div>


            <div
                class="infrastructure-progress"
                role="progressbar"
                aria-label="Infrastructure readiness score"
                aria-valuemin="0"
                aria-valuemax="100"
                aria-valuenow="${displayedScore}"
            >

                <div
                    class="infrastructure-progress-fill"
                    style="width: ${score}%"
                ></div>

            </div>


            <div class="infrastructure-scale">

                <span>0 – Low readiness</span>

                <span>100 – High readiness</span>

            </div>


            <p class="infrastructure-description">

                This score gives an estimated overview of
                infrastructure readiness for ${esc(destination || 'the selected destination')}.

            </p>


            <p class="small">

                <b>How to understand it:</b>

                A higher score indicates better estimated
                infrastructure readiness. A lower score
                suggests that infrastructure may need improvement.

            </p>


            <p class="small">

                ${esc(note)}

            </p>

        </div>

    `;
}


// --------------------------------------------------
// 4. MAIN INSIGHTS FUNCTION
// --------------------------------------------------

async function renderInsights() {

    setupInsightsDesign();

    const destinationSelect = $('#id');

    const monthSelect = $('#im');

    if (!destinationSelect || !monthSelect) return;

    const id = destinationSelect.value ||
        (DEST[0] && DEST[0].id);

    const month = Number(monthSelect.value);


    if (!id) {

        $('#iweather').innerHTML = `
            <div class="demo">
                Please select a destination.
            </div>
        `;

        $('#icrowd').innerHTML = '';

        $('#iinfrastructure').innerHTML = '';

        $('#itip').textContent =
            'Select a destination to get a travel suggestion.';

        return;
    }


    if (!Number.isInteger(month) || month < 1 || month > 12) {

        $('#icrowd').innerHTML = `
            <div class="demo">
                Please select a valid travel month.
            </div>
        `;

        $('#iinfrastructure').innerHTML = '';

        return;
    }


    const requestNumber = ++insightsRequestNumber;


    $('#icrowd').innerHTML = `

        <p class="small">
            Checking expected crowd conditions...
        </p>

    `;


    $('#iinfrastructure').innerHTML = `

        <p class="small">
            Checking infrastructure readiness...
        </p>

    `;


    $('#itip').textContent =
        'Preparing your travel suggestion...';


    await Promise.allSettled([

        monthlyWeatherInto('#iweather', id, month),

        crowdInto('#icrowd', id, month, true)

    ]);


    if (requestNumber !== insightsRequestNumber) return;
}


// --------------------------------------------------
// 5. LOAD CROWD AND INFRASTRUCTURE INFORMATION
// --------------------------------------------------

async function crowdInto(sel, id, month, updateSuggestion = false) {

    const el = $(sel);

    if (!el) return;

    const selectedMonth = Number(
        month || new Date().getMonth() + 1
    );


    el.innerHTML = `

        <p class="small">
            Checking expected crowd conditions...
        </p>

    `;


    try {

        const response = await apiGet(
            `/api/crowd?destination=${encodeURIComponent(id)}&month=${selectedMonth}`
        );


        if (!response || !response.estimate) {

            throw new Error(
                'Crowd prediction information was not returned by the API.'
            );

        }


        if ($(sel) !== el) return;


        const estimate = response.estimate;


        // Display infrastructure readiness from the same API response.
        renderInfrastructureReadiness(
            estimate.infrastructure,
            dest(id)?.name || id
        );


        const risk = estimate.risk_level;

        const probabilities =
            estimate.probabilities || {};

        const monthName =
            MON[selectedMonth - 1] || 'Selected month';

        const destination =
            dest(id)?.name || id;


        // Get the probability belonging to the final predicted level.
        const riskProbability = Math.max(
            0,
            Math.min(
                100,
                Math.round(
                    Number(probabilities[risk] || 0) * 100
                )
            )
        );


        // Display live information only when actual live data exists.
        const liveHtml =
            response.live_available && response.live
                ? `

                    <div class="panel live">

                        <b>Live crowd information</b>

                        ${riskTag(response.live.level)}

                        ${
                            response.live.count != null
                                ? `<p>Visitor count: ${esc(response.live.count)}</p>`
                                : ''
                        }

                        <p class="small">
                            ${esc(response.live.source || '')}
                        </p>

                    </div>

                `
                : '';


        // Display the predicted crowd level with its probability.
        el.innerHTML = `

            ${liveHtml}

            <div class="panel">

                <div class="small">

                    ${esc(destination)} · ${esc(monthName)}

                </div>


                <div class="insight-risk-result">

                    <span class="insight-risk-heading">
                        Expected crowd level
                    </span>


                    <div class="insight-risk-value">

                        ${riskTag(risk)}

                        <strong class="insight-risk-percent">
                            ${riskProbability}%
                        </strong>

                    </div>


                    <p class="insight-risk-explanation">

                        Estimated probability of ${esc(risk)} crowd:
                        ${riskProbability}%

                    </p>

                </div>


                <p class="small">

                    This is an AI-based estimate using historical
                    tourism patterns. It is not a real-time count
                    of tourists at ${esc(destination)}.

                </p>

            </div>

        `;


        // Update travel suggestion.
        if (updateSuggestion) {

            updateTravelSuggestion(
                risk,
                destination,
                monthName
            );

        }

        return response;

    } catch (error) {

        console.error(
            'Crowd prediction error:',
            error
        );


        if ($(sel) !== el) return;


        el.innerHTML = `

            <div class="demo">

                Crowd information is currently unavailable.

                Please check your backend connection and try again.

            </div>

        `;


        // Avoid leaving infrastructure readiness loading forever.
        const infrastructure = $('#iinfrastructure');

        if (infrastructure) {

            infrastructure.innerHTML = `

                <div class="demo">

                    Infrastructure readiness information
                    is currently unavailable.

                </div>

            `;

        }


        if (updateSuggestion) {

            const suggestion = $('#itip');

            if (suggestion) {

                suggestion.textContent =
                    'We could not prepare your travel suggestion because crowd prediction is unavailable.';

            }

        }

        return null;
    }
}


// --------------------------------------------------
// 6. TRAVEL SUGGESTION
// --------------------------------------------------

function updateTravelSuggestion(risk, destination, month) {

    const el = $('#itip');

    if (!el) return;


    const suggestions = {

        Low: `

            <b>Good time to explore!</b>

            <p>

                ${esc(destination)} may experience relatively
                fewer tourists in ${esc(month)}.

                You may find it more comfortable to explore
                popular attractions.

            </p>

            <p>

                Tip: Check local weather and attraction timings
                before travelling.

            </p>

        `,


        Medium: `

            <b>Plan your visit in advance.</b>

            <p>

                Moderate tourist crowds may be expected in
                ${esc(destination)} during ${esc(month)}.

            </p>

            <p>

                Tip: Book accommodation early and allow
                extra time for popular attractions.

            </p>

        `,


        High: `

            <b>Prepare for a busy travel period.</b>

            <p>

                Higher tourist crowd risk may be expected in
                ${esc(destination)} during ${esc(month)}.

            </p>

            <p>

                Tip: Book accommodation and transport early.

                Consider visiting popular attractions during
                quieter hours.

            </p>

        `

    };


    el.innerHTML = suggestions[risk] || `

        <b>Plan your trip carefully.</b>

        <p>

            Crowd information is not available for this selection.

            Check local conditions before travelling.

        </p>

    `;
}


// --------------------------------------------------
// 7. REGISTER INSIGHTS PAGE
// --------------------------------------------------

HOOKS.insights = renderInsights;
