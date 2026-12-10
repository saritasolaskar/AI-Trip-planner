
/*
  TourismSense AI - Travel Insights

  Weather:
  Current weather + next 7 days.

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
                Check the weather and expected crowd conditions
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
                        (for crowd prediction)
                    </label>

                    <select id="im"></select>
                </div>

            </div>

        </div>


        <!-- WEATHER SECTION -->

        <section class="insights-section">

            <h3>🌤️ Weather forecast</h3>

            <p class="small">
                Current weather and forecast for the next 7 days.
            </p>

            <div id="iweather">
                <p class="small">
                    Checking weather information...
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
            Weather: Open-Meteo.
            Crowd prediction: TourismSense AI historical tourism dataset.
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
// 2. MAIN INSIGHTS FUNCTION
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

        weatherInto('#iweather', id, 7),

        crowdInto('#icrowd', id, month, true)

    ]);

    // Ignore results if another selection was made.
    if (requestNumber !== insightsRequestNumber) return;
}


// --------------------------------------------------
// 3. LOAD CROWD INFORMATION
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
// 4. TRAVEL SUGGESTION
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
// 5. REGISTER INSIGHTS PAGE
// --------------------------------------------------

HOOKS.insights = renderInsights;
