
/*
  TourismSense AI - Travel Insights

  Weather:
  Historical monthly weather for the selected destination
  and planned travel month.

  Crowd:
  AI-based crowd risk for the selected destination
  and planned travel month.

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
                Check typical weather and expected crowd conditions
                before planning your visit.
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
            Crowd prediction: TourismSense AI historical tourism dataset.
            Weather values are historical averages, not future forecasts.
            Crowd predictions are estimates, not live visitor counts.
        </p>

    `;


    // Add page-specific styling.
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

            .insight-risk {
                margin: 0.6rem 0;
                font-size: 1.05rem;
            }

            .insight-probabilities {
                margin-top: 1rem;
            }

            .insight-probabilities .xrow {
                margin: 0.6rem 0;
            }

            .monthly-weather-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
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

        // Ignore the result if the page element has changed.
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
                        <b>${minTemp}°C – ${maxTemp}°C</b>
                        <span>Average temperature range</span>
                    </div>

                    <div class="monthly-weather-item">
                        <b>${esc(rainfall)}</b>
                        <span>Average daily rainfall</span>
                    </div>

                    <div class="monthly-weather-item">
                        <b>${esc(rainyDays)}</b>
                        <span>Days with at least 1 mm rainfall across the historical data</span>
                    </div>

                    <div class="monthly-weather-item">
                        <b>${esc(response.common_weather || 'Variable')}</b>
                        <span>Most frequently recorded weather condition</span>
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
// 3. MAIN INSIGHTS FUNCTION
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

        return;
    }

    const requestNumber = ++insightsRequestNumber;

    // Show loading messages.
    $('#icrowd').innerHTML = `
        <p class="small">
            Checking expected crowd conditions...
        </p>
    `;

    $('#itip').textContent =
        'Preparing your travel suggestion...';


    // Weather and crowd information load independently.
    await Promise.allSettled([

        monthlyWeatherInto('#iweather', id, month),

        crowdInto('#icrowd', id, month, true)

    ]);


    // Ignore results if another selection was made.
    if (requestNumber !== insightsRequestNumber) return;
}


// --------------------------------------------------
// 4. LOAD CROWD INFORMATION
// Existing crowd-prediction functionality retained.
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

        // Do not update a section that has been replaced.
        if ($(sel) !== el) return;

        const estimate = response.estimate;

        const risk = estimate.risk_level;

        const probabilities =
            estimate.probabilities || {};

        const monthName =
            MON[selectedMonth - 1] || 'Selected month';

        const destination =
            dest(id)?.name || id;


        // Probability bars.
        const probabilityHtml = [
            'Low',
            'Medium',
            'High'
        ].map(level => {

            const probability = Math.max(
                0,
                Math.min(
                    100,
                    Math.round(
                        Number(probabilities[level] || 0) * 100
                    )
                )
            );

            return `

                <div class="xrow">

                    <span class="xn">
                        ${esc(level)}
                    </span>

                    <span class="xb">

                        <i
                            style="
                                width:${probability}%;
                                background:${RISKC[level] || '#64748b'};
                            "
                        ></i>

                    </span>

                    <span class="xv">
                        ${probability}%
                    </span>

                </div>

            `;

        }).join('');


        // Display live data only if it actually exists.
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
                : `

                    <div class="demo">
                        Live visitor counts are currently unavailable.
                        The following result is an AI-based estimate.
                    </div>

                `;


        // Show the AI crowd prediction.
        el.innerHTML = `

            ${liveHtml}

            <div class="panel">

                <div class="small">
                    ${esc(destination)} · ${esc(monthName)}
                </div>

                <div class="insight-risk">

                    <b>Expected crowd level:</b>

                    ${riskTag(risk)}

                </div>

                <p class="small">
                    Estimated crowd-risk probabilities:
                </p>

                <div class="insight-probabilities">

                    ${probabilityHtml}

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
// 5. TRAVEL SUGGESTION
// Existing functionality retained.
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
// 6. REGISTER INSIGHTS PAGE
// --------------------------------------------------

HOOKS.insights = renderInsights;
