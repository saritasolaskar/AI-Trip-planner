
/* =========================================================
   TourismSense AI - ADMIN.JS
   Admin authentication
   Tourism Management Dashboard
   Tourism Demand Forecast
========================================================= */

const $ = selector => document.querySelector(selector);

let arrivalsChart = null;
let destinationChart = null;
let forecastChart = null;

let adminDestinations = [];

let dashboardRequest = 0;
let forecastRequest = 0;


/* =========================================================
   API HELPERS
========================================================= */

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        credentials: "same-origin",
        ...options
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            data.error || `Request failed (${response.status})`
        );
    }

    return data;
}


function showMessage(message, isError = false) {
    const el = $("#message");

    if (!el) return;

    el.textContent = message;
    el.className = isError
        ? "admin-error"
        : "admin-status";
}


function numberFormat(value) {
    return Number(value || 0).toLocaleString("en-IN");
}


function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}


/* =========================================================
   ADMIN AUTHENTICATION
========================================================= */

async function checkAdmin() {
    try {
        const result = await apiRequest("/api/auth/me");
        const user = result.user;

        if (!user) {
            showMessage(
                "Please sign in with your administrator account first.",
                true
            );

            setTimeout(() => {
                window.location.replace("/");
            }, 1800);

            return;
        }

        if (user.role !== "admin") {
            showMessage(
                "Access denied. Only administrators can open this dashboard.",
                true
            );

            setTimeout(() => {
                window.location.replace("/");
            }, 1800);

            return;
        }

        $("#welcome").textContent =
            `Welcome, ${user.name} · ${user.email}`;

        $("#adminContent").hidden = false;

        await loadDestinations();

        const requestedPage =
            location.hash === "#forecast"
                ? "forecast"
                : "management";

        showAdminPage(requestedPage);

    } catch (error) {
        showMessage(
            error.message + " — Please sign in again.",
            true
        );

        setTimeout(() => {
            window.location.replace("/");
        }, 2500);
    }
}


/* =========================================================
   ADMIN NAVIGATION
========================================================= */

function showAdminPage(page) {
    if (!["management", "forecast"].includes(page)) {
        page = "management";
    }

    document.querySelectorAll(".admin-page").forEach(section => {
        section.classList.toggle(
            "active",
            section.id === page
        );
    });

    document.querySelectorAll(".admin-nav button").forEach(button => {
        button.classList.toggle(
            "active",
            button.dataset.page === page
        );
    });

    const newHash = page === "forecast" ? "#forecast" : "";

    if (location.hash !== newHash) {
        history.replaceState(
            null,
            "",
            location.pathname + newHash
        );
    }

    if (page === "management") {
        loadDashboard();
    }

    // IMPORTANT:
    // Opening the forecast page does NOT generate predictions.
    // Admin must click Generate Forecast.
}


/* =========================================================
   LOAD DESTINATIONS
========================================================= */

async function loadDestinations() {
    const result = await apiRequest("/api/destinations");

    adminDestinations = result.destinations || [];

    const select = $("#forecastDestination");

    if (!select) return;

    select.innerHTML =
        '<option value="all">All Destinations</option>' +
        adminDestinations.map(destination => `
            <option value="${escapeHTML(destination.id)}">
                ${escapeHTML(destination.name)}
            </option>
        `).join("");
}


/* =========================================================
   TOURISM MANAGEMENT DASHBOARD
========================================================= */

async function loadDashboard() {
    const requestId = ++dashboardRequest;

    showMessage("Loading Tourism Management Dashboard...");

    try {
        const [overview, userData, tourismData] = await Promise.all([
            apiRequest("/api/admin/overview"),
            apiRequest("/api/admin/users"),
            apiRequest("/api/dashboard?destination=all&months=12")
        ]);

        if (requestId !== dashboardRequest) return;

        $("#totalUsers").textContent =
            numberFormat(overview.total_users);

        $("#totalTourists").textContent =
            numberFormat(overview.total_tourists);

        $("#totalAdmins").textContent =
            numberFormat(overview.total_admins);

        $("#totalDestinations").textContent =
            numberFormat(overview.total_destinations);

        $("#totalTrips").textContent =
            numberFormat(overview.total_trips_saved);

        $("#totalReviews").textContent =
            numberFormat(overview.total_reviews);

        renderUsers(userData.users || []);

        renderManagementCharts(tourismData);

        showMessage(
            "Tourism Management Dashboard loaded successfully."
        );

    } catch (error) {
        if (requestId !== dashboardRequest) return;

        showMessage(error.message, true);
    }
}


/* =========================================================
   USER MANAGEMENT TABLE
========================================================= */

function renderUsers(users) {
    const table = $("#usersTable");

    if (!table) return;

    if (!users.length) {
        table.innerHTML =
            '<tr><td colspan="5">No registered users found.</td></tr>';

        return;
    }

    table.innerHTML = users.map(user => `
        <tr>
            <td>${escapeHTML(user.id)}</td>
            <td>${escapeHTML(user.name)}</td>
            <td>${escapeHTML(user.email)}</td>
            <td>
                <span class="role-pill">
                    ${escapeHTML(user.role)}
                </span>
            </td>
            <td>${escapeHTML(user.created_at || "Not available")}</td>
        </tr>
    `).join("");
}


/* =========================================================
   MANAGEMENT DASHBOARD CHARTS
========================================================= */

function renderManagementCharts(data) {
    const months = data.months || [];
    const arrivals = data.arrivals || [];
    const destinations = data.per_destination || [];

    $("#managementNote").textContent =
        "Tourism indicators are based on the project's tourism dataset and AI model outputs. They are estimates, not actual live visitor counts.";

    if (arrivalsChart) {
        arrivalsChart.destroy();
        arrivalsChart = null;
    }

    if (destinationChart) {
        destinationChart.destroy();
        destinationChart = null;
    }

    if (typeof Chart === "undefined") {
        $("#managementNote").textContent +=
            " Charts could not load because the chart library is unavailable.";

        return;
    }

    arrivalsChart = new Chart($("#adminArrivalsChart"), {
        type: "line",

        data: {
            labels: months,

            datasets: [{
                label: "Tourist arrivals (dataset profile)",
                data: arrivals,
                borderColor: "#0f9d9a",
                backgroundColor: "rgba(15,157,154,.15)",
                fill: true,
                tension: 0.3
            }]
        },

        options: {
            responsive: true,
            maintainAspectRatio: false
        }
    });

    destinationChart = new Chart($("#adminDestinationChart"), {
        type: "bar",

        data: {
            labels: destinations.map(item => {
                const found = adminDestinations.find(
                    destination =>
                        destination.id === item.destination
                );

                return found
                    ? found.name
                    : item.destination;
            }),

            datasets: [{
                label: "AI-predicted visitors",
                data: destinations.map(
                    item => item.predicted_arrivals
                ),
                backgroundColor: "#0f9d9a"
            }]
        },

        options: {
            responsive: true,
            maintainAspectRatio: false,
            indexAxis: "y"
        }
    });
}


/* =========================================================
   TOURISM DEMAND FORECAST
========================================================= */

function forecastNumber(value) {
    return Number(value || 0).toLocaleString("en-IN");
}


function forecastPercent(value) {
    if (
        value === null ||
        value === undefined ||
        !Number.isFinite(Number(value))
    ) {
        return "Not available";
    }

    return (Number(value) * 100).toFixed(1) + "%";
}


function clearForecastChart() {
    if (forecastChart) {
        forecastChart.destroy();
        forecastChart = null;
    }
}


function showForecastError(message) {
    clearForecastChart();

    $("#forecastNote").textContent = message;

    $("#forecastStats").innerHTML = `
        <div class="forecast-card">
            <strong>Forecast unavailable</strong>
            <small>${escapeHTML(message)}</small>
        </div>
    `;

    $("#forecastTable").innerHTML = "";
    $("#forecastAccuracy").innerHTML = "";
}


/* =========================================================
   RESET FORECAST VIEW
   Used when destination or duration changes.
   Does NOT call the prediction API.
========================================================= */

function resetForecastView() {
    // Cancel any previous forecast request.
    forecastRequest++;

    clearForecastChart();

    $("#forecastNote").textContent =
        "Destination and forecast period selected. Click Generate Forecast to view predictions.";

    $("#forecastStats").innerHTML = "";

    $("#forecastTable").innerHTML = "";

    $("#forecastAccuracy").textContent =
        "Forecast accuracy information will appear after generating the forecast.";
}


/* =========================================================
   LOAD FORECAST DATA
   Runs ONLY when Generate Forecast is clicked.
========================================================= */

async function loadForecast() {
    const requestId = ++forecastRequest;

    const destination = $("#forecastDestination").value;
    const months = Number($("#forecastMonths").value);

    const button = $("#forecastRefresh");

    button.disabled = true;
    button.textContent = "Generating...";

    $("#forecastNote").textContent =
        "Generating tourism demand forecast...";

    $("#forecastStats").innerHTML = "";
    $("#forecastTable").innerHTML = "";

    $("#forecastAccuracy").textContent =
        "Loading model accuracy...";

    clearForecastChart();

    try {
        const result = await apiRequest(
            "/api/forecast?destination=" +
            encodeURIComponent(destination) +
            "&months=" +
            encodeURIComponent(months)
        );

        if (requestId !== forecastRequest) return;

        if (
            !result ||
            !Array.isArray(result.forecast) ||
            !result.summary
        ) {
            throw new Error(
                result.error ||
                "The forecast response is incomplete."
            );
        }

        renderForecast(result, destination, months);

    } catch (error) {
        if (requestId !== forecastRequest) return;

        showForecastError(error.message);

    } finally {
        if (requestId === forecastRequest) {
            button.disabled = false;
            button.textContent = "Generate Forecast";
        }
    }
}


/* =========================================================
   FORECAST SUMMARY
========================================================= */

function renderForecast(data, destination, months) {
    const forecast = data.forecast.filter(item => item.upcoming);
    const summary = data.summary;

    if (!forecast.length) {
        showForecastError(
            "No upcoming forecast months were returned."
        );

        return;
    }

    const peak = summary.peak || {};
    const quiet = summary.quietest || {};

    const isSingleDestination = destination !== "all";

    let crowdText = "Not available";

    if (isSingleDestination) {
        crowdText = summary.high_risk_months?.length
            ? summary.high_risk_months.length + " month(s)"
            : "None identified";
    } else if (summary.most_high_risk) {
        crowdText =
            summary.most_high_risk.count +
            " of " +
            summary.most_high_risk.of +
            " destinations";
    }

    $("#forecastStats").innerHTML = `
        <div class="forecast-card">
            <small>Expected visitors</small>
            <strong>${forecastNumber(summary.total)}</strong>
            <small>Estimated over the next ${months} months</small>
        </div>

        <div class="forecast-card">
            <small>Busiest month</small>
            <strong>${escapeHTML(peak.label || "Unavailable")}</strong>
            <small>
                ${forecastNumber(peak.predicted_arrivals)}
                expected visitors
            </small>
        </div>

        <div class="forecast-card">
            <small>Quietest month</small>
            <strong>${escapeHTML(quiet.label || "Unavailable")}</strong>
            <small>
                ${forecastNumber(quiet.predicted_arrivals)}
                expected visitors
            </small>
        </div>

        <div class="forecast-card">
            <small>Crowd outlook</small>
            <strong>${escapeHTML(crowdText)}</strong>
            <small>
                ${
                    isSingleDestination
                        ? "Months with estimated High crowd risk"
                        : "Destinations with High crowd risk"
                }
            </small>
        </div>
    `;

    $("#forecastNote").textContent =
        data.note
            ? "Forecast generated. " + data.note
            : "Forecast generated successfully. Values are AI estimates based on the available tourism data.";

    renderForecastChart(data, forecast);

    renderForecastMonths(
        forecast,
        isSingleDestination
    );

    renderForecastAccuracy(data.accuracy || {});
}


/* =========================================================
   FORECAST CHART
========================================================= */

function renderForecastChart(data, upcoming) {
    const history = data.history || {
        labels: [],
        values: []
    };

    const historicalLabels = history.labels || [];
    const historicalValues = history.values || [];

    const labels = historicalLabels.concat(
        upcoming.map(item => item.label)
    );

    const lastHistoricalValue = historicalValues.length
        ? historicalValues[historicalValues.length - 1]
        : null;

    const bridge = Array(
        Math.max(0, historicalLabels.length - 1)
    ).fill(null);

    const predictedLine = bridge.concat(
        [lastHistoricalValue],
        upcoming.map(item => item.predicted_arrivals)
    );

    const lowLine = bridge.concat(
        [lastHistoricalValue],
        upcoming.map(item => item.low)
    );

    const highLine = bridge.concat(
        [lastHistoricalValue],
        upcoming.map(item => item.high)
    );

    if (typeof Chart === "undefined") {
        $("#forecastNote").textContent +=
            " Chart library is unavailable; summary and monthly results remain visible.";

        return;
    }

    forecastChart = new Chart($("#adminForecastChart"), {
        type: "line",

        data: {
            labels,

            datasets: [
                {
                    label: "Historical visitors",
                    data: historicalValues.concat(
                        Array(upcoming.length).fill(null)
                    ),
                    borderColor: "#0b2545",
                    backgroundColor: "#0b2545",
                    borderWidth: 3,
                    tension: 0.3
                },

                {
                    label: "AI predicted visitors",
                    data: predictedLine,
                    borderColor: "#0f9d9a",
                    backgroundColor: "#0f9d9a",
                    borderDash: [6, 5],
                    borderWidth: 3,
                    tension: 0.3
                },

                {
                    label: "Lower possible range",
                    data: lowLine,
                    borderColor: "transparent",
                    backgroundColor: "rgba(15,157,154,.15)",
                    pointRadius: 0,
                    fill: "+1"
                },

                {
                    label: "Upper possible range",
                    data: highLine,
                    borderColor: "transparent",
                    backgroundColor: "rgba(15,157,154,.15)",
                    pointRadius: 0,
                    fill: false
                }
            ]
        },

        options: {
            responsive: true,
            maintainAspectRatio: false,

            interaction: {
                mode: "index",
                intersect: false
            },

            plugins: {
                tooltip: {
                    callbacks: {
                        label: context =>
                            context.dataset.label + ": " +
                            forecastNumber(context.parsed.y) +
                            " visitors"
                    }
                }
            },

            scales: {
                y: {
                    beginAtZero: true,

                    title: {
                        display: true,
                        text: "Number of visitors"
                    }
                },

                x: {
                    title: {
                        display: true,
                        text: "Month"
                    }
                }
            }
        }
    });
}


/* =========================================================
   MONTH-BY-MONTH FORECAST TABLE
========================================================= */

function renderForecastMonths(forecast, singleDestination) {
    $("#forecastTable").innerHTML = forecast.map(item => {
        let riskText;

        if (singleDestination) {
            riskText =
                escapeHTML(item.risk_level || "Unavailable") +
                " crowd risk";
        } else {
            riskText =
                Number(item.high_risk_destinations || 0) +
                " of " +
                Number(item.destination_count || 0) +
                " destinations may have High risk";
        }

        return `
            <article class="forecast-month">
                <div>
                    <strong>${escapeHTML(item.label)}</strong>

                    <span>
                        ${forecastNumber(item.predicted_arrivals)}
                        expected visitors
                    </span>
                </div>

                <div class="forecast-month-detail">
                    <div>
                        Possible range:
                        ${forecastNumber(item.low)}
                        – ${forecastNumber(item.high)}
                    </div>

                    <div class="admin-muted">
                        ${riskText}
                    </div>
                </div>
            </article>
        `;
    }).join("");
}


/* =========================================================
   FORECAST MODEL ACCURACY
========================================================= */

function renderForecastAccuracy(data) {
    const byYear = data.by_year_ahead || data;

    const records = [
        { label: "1 year ahead", data: byYear["1"] },
        { label: "2 years ahead", data: byYear["2"] },
        { label: "3 years ahead", data: byYear["3"] }
    ];

    if (!records.some(item => item.data)) {
        $("#forecastAccuracy").innerHTML = `
            <p class="admin-muted">
                Historical model accuracy information is unavailable.
            </p>
        `;

        return;
    }

    $("#forecastAccuracy").innerHTML = `
        <p class="admin-muted">
            MAPE measures the average percentage difference between
            predicted visitor numbers and actual historical values.
            Lower is better.
        </p>

        <div class="admin-table-wrap">
            <table class="admin-table">
                <thead>
                    <tr>
                        <th>Period</th>
                        <th>Model Error (MAPE)</th>
                        <th>Baseline Error</th>
                        <th>Risk Accuracy</th>
                        <th>High-risk Recall</th>
                        <th>Test Records</th>
                    </tr>
                </thead>

                <tbody>
                    ${records.map(item => {
                        const d = item.data;

                        if (!d) {
                            return `
                                <tr>
                                    <td>${item.label}</td>
                                    <td colspan="5">Not available</td>
                                </tr>
                            `;
                        }

                        return `
                            <tr>
                                <td>${item.label}</td>
                                <td>${forecastPercent(d.mape)}</td>
                                <td>${forecastPercent(d.mape_baseline)}</td>
                                <td>${forecastPercent(d.risk_accuracy)}</td>
                                <td>${forecastPercent(d.high_recall)}</td>
                                <td>${forecastNumber(d.n)}</td>
                            </tr>
                        `;
                    }).join("")}
                </tbody>
            </table>
        </div>

        <p class="admin-muted">
            These results are based on historical backtesting.
            They are not live monitoring results and do not guarantee
            future prediction accuracy.
        </p>
    `;
}


/* =========================================================
   LOGOUT
========================================================= */

async function logout() {
    try {
        await apiRequest("/api/auth/logout", {
            method: "POST"
        });

        window.location.replace("/");

    } catch (error) {
        showMessage(error.message, true);
    }
}


/* =========================================================
   EVENT LISTENERS
========================================================= */

// Admin navigation buttons.
document.querySelectorAll(".admin-nav button").forEach(button => {
    button.addEventListener("click", () => {
        showAdminPage(button.dataset.page);
    });
});


// Refresh currently open dashboard.
$("#refreshBtn").addEventListener("click", () => {
    const activePage = document.querySelector(
        ".admin-nav button.active"
    )?.dataset.page;

    if (activePage === "forecast") {
        // Do not generate a new forecast from Refresh Data.
        resetForecastView();
    } else {
        loadDashboard();
    }
});


// Generate forecast ONLY when the button is clicked.
$("#forecastRefresh").addEventListener(
    "click",
    loadForecast
);


// Changing destination does NOT generate predictions.
$("#forecastDestination").addEventListener(
    "change",
    resetForecastView
);


// Changing forecast period does NOT generate predictions.
$("#forecastMonths").addEventListener(
    "change",
    resetForecastView
);


// Logout.
$("#logoutBtn").addEventListener(
    "click",
    logout
);


// Browser back/forward hash navigation.
window.addEventListener("hashchange", () => {
    if ($("#adminContent")?.hidden === false) {
        const page =
            location.hash === "#forecast"
                ? "forecast"
                : "management";

        showAdminPage(page);
    }
});


/* =========================================================
   START ADMIN DASHBOARD
========================================================= */

checkAdmin();
