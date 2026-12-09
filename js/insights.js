
/* insights.js
   Live weather, crowd estimates and AI model check.
   Keeps live information separate from historical dataset estimates.
*/

// Main Insights page function
async function renderInsights() {

    const id = $('#id').value || (DEST[0] && DEST[0].id);
    const m = Number($('#im').value);

    if (!id) {
        $('#iweather').innerHTML =
            `<div class="demo">Please select a destination.</div>`;

        $('#icrowd').innerHTML = '';
        $('#imodel').innerHTML = '';
        return;
    }

    if (!Number.isInteger(m) || m < 1 || m > 12) {
        $('#imodel').innerHTML =
            `<div class="demo">Please select a valid month.</div>`;
        return;
    }

    // Load all three sections independently
    await Promise.allSettled([
        weatherInto('#iweather', id, 7),

        crowdInto('#icrowd', id, m, true),

        modelCheck(id, m)
    ]);
}


// AI model comparison
async function modelCheck(id, m) {

    const el = $('#imodel');

    el.innerHTML =
        `<p class="small">${esc(t('loading'))}</p>`;

    try {

        const p = await apiGet(
            `/api/predict?destination=${encodeURIComponent(id)}&month=${m}`
        );

        if (!p) {
            throw new Error('Prediction data is unavailable.');
        }

        // Safely format numerical values
        const predicted = Number(p.predicted_arrivals);
        const actual = Number(p.actual_arrivals);

        const predictedText = Number.isFinite(predicted)
            ? predicted.toLocaleString('en-IN')
            : 'Not available';

        const actualText = Number.isFinite(actual)
            ? actual.toLocaleString('en-IN')
            : 'Not available';

        const readiness = Number(p.readiness_score);
        const actualReadiness = Number(p.actual_readiness);

        const readinessText = Number.isFinite(readiness)
            ? readiness.toFixed(1)
            : 'Not available';

        const actualReadinessText = Number.isFinite(actualReadiness)
            ? actualReadiness.toFixed(1)
            : 'Not available';

        // Validate the month name
        const monthName = MON[m - 1] || 'Unknown month';

        const year = p.based_on_year || 'Not available';

        const destinationProfile =
            p.dataset_destination || 'Anonymised dataset profile';

        el.innerHTML = `

            <div class="stats">

                <div class="stat">
                    <b>${predictedText}</b>
                    AI predicted arrivals
                </div>

                <div class="stat">
                    <b>${actualText}</b>
                    Actual dataset arrivals
                    (${esc(monthName)} ${esc(year)})
                </div>

                <div class="stat">
                    <b>${riskTag(p.risk_level)}</b>
                    Predicted crowd risk

                    <div class="small">
                        Actual dataset risk:
                        ${riskTag(p.actual_risk_level)}
                    </div>
                </div>

                <div class="stat">
                    <b>${readinessText}</b>
                    Predicted readiness

                    <div class="small">
                        Actual dataset readiness:
                        ${actualReadinessText}
                    </div>
                </div>

            </div>

            <div class="panel">

                <h4>Understanding the AI prediction</h4>

                <p class="small">
                    Predicted arrivals and crowd risk are generated
                    by the trained machine learning model.
                </p>

                <p class="small">
                    Actual arrivals, actual crowd risk and
                    infrastructure readiness are obtained from
                    the historical project dataset.
                </p>

                <p class="small">
                    The dataset uses an anonymised destination
                    profile: <b>${esc(destinationProfile)}</b>.
                    These figures are not actual measurements
                    of ${esc(id)}.
                </p>

                <p class="small">
                    The model was trained using historical data
                    from 2016–2022. The comparison year shown
                    above comes from the API response.
                </p>

            </div>

        `;

    } catch (error) {

        console.error('Insights model error:', error);

        el.innerHTML = `
            <div class="demo">
                AI model information is currently unavailable.
                Please check the prediction API and try again.
            </div>
        `;
    }
}


// Register Insights page
HOOKS.insights = renderInsights;
