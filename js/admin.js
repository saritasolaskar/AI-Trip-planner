
const $ = (selector) => document.querySelector(selector);

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        credentials: "same-origin",
        ...options
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.error || `Request failed (${response.status})`);
    }

    return data;
}

function showMessage(message, isError = false) {
    const el = $("#message");
    el.textContent = message;
    el.className = isError ? "admin-error" : "admin-muted";
}

async function checkAdmin() {
    try {
        const result = await apiRequest("/api/auth/me");
        const user = result.user;

        if (!user) {
            showMessage("Please sign in with your administrator account first.", true);
            return;
        }

        if (user.role !== "admin") {
            showMessage("Access denied. This page is only available to administrators.", true);
            return;
        }

        $("#welcome").textContent = `Welcome, ${user.name} · ${user.email}`;
        $("#dashboard").hidden = false;

        await loadDashboard();
    } catch (error) {
        showMessage(error.message + " — Please sign in on the tourist website first.", true);
    }
}

async function loadDashboard() {
    showMessage("Loading dashboard data...");

    try {
        const [overview, userData] = await Promise.all([
            apiRequest("/api/admin/overview"),
            apiRequest("/api/admin/users")
        ]);

        $("#totalUsers").textContent = overview.total_users ?? 0;
        $("#totalTourists").textContent = overview.total_tourists ?? 0;
        $("#totalAdmins").textContent = overview.total_admins ?? 0;
        $("#totalDestinations").textContent = overview.total_destinations ?? 0;
        $("#totalTrips").textContent = overview.total_trips_saved ?? 0;
        $("#totalReviews").textContent = overview.total_reviews ?? 0;

        renderUsers(userData.users || []);
        showMessage("Dashboard data loaded successfully.");
    } catch (error) {
        showMessage(error.message, true);
    }
}

function renderUsers(users) {
    const table = $("#usersTable");

    if (!users.length) {
        table.innerHTML = '<tr><td colspan="5">No registered users found.</td></tr>';
        return;
    }

    table.innerHTML = users.map(user => `
        <tr>
            <td>${escapeHTML(user.id)}</td>
            <td>${escapeHTML(user.name)}</td>
            <td>${escapeHTML(user.email)}</td>
            <td><span class="role-pill">${escapeHTML(user.role)}</span></td>
            <td>${escapeHTML(user.created_at || "Not available")}</td>
        </tr>
    `).join("");
}

async function logout() {
    try {
        await apiRequest("/api/auth/logout", { method: "POST" });
        window.location.href = "/";
    } catch (error) {
        showMessage(error.message, true);
    }
}

$("#refreshBtn").addEventListener("click", loadDashboard);
$("#logoutBtn").addEventListener("click", logout);

checkAdmin();
