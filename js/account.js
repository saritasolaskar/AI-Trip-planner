
/* account.js: sign in / create account, saved page and community reviews. */

// =====================================
// ACCOUNT DETAILS
// =====================================

async function refreshMe() {
    const r = await call('GET', '/api/auth/me');

    ME = r.ok && r.data ? r.data.user : null;

    if (ME) {
        await Store.refresh();
    }

    updateAcct();
    buildNav();
}

function updateAcct() {
    const b = $('#acct');

    if (b) {
        b.textContent = ME
            ? '👤 ' + ME.name.split(' ')[0]
            : t('sign_in');
    }
}

function openAccount() {
    if (ME) {
        modal(`
            <h2>${esc(t('account'))}</h2>
            <p>
                ${esc(t('signed_in_as'))}
                <b>${esc(ME.name)}</b>
                (${esc(ME.email)})
            </p>
            <p>
                <button class="btn" onclick="doLogout()">
                    ${esc(t('sign_out'))}
                </button>
            </p>
        `);
    } else {
        showAuth('login');
    }
}

// =====================================
// TOURIST PERSONAL DASHBOARD
// =====================================

function renderUserDashboard() {

    if (!ME || ME.role !== 'user') {
        go('home');
        return;
    }

    // Personal profile
    const welcome = $('#userWelcome');
    const profileName = $('#profileName');
    const profileEmail = $('#profileEmail');

    if (welcome) {
        welcome.textContent = ME.name || 'Tourist';
    }

    if (profileName) {
        profileName.textContent = ME.name || '-';
    }

    if (profileEmail) {
        profileEmail.textContent = ME.email || '-';
    }

    // User-specific saved information
    const trips = SERVER.itineraries || [];
    const destinations = SERVER.destinations || [];
    const places = SERVER.places || [];

    // Summary counts
    if ($('#tripCount')) {
        $('#tripCount').textContent = trips.length;
    }

    if ($('#destinationCount')) {
        $('#destinationCount').textContent = destinations.length;
    }

    if ($('#placeCount')) {
        $('#placeCount').textContent = places.length;
    }

    // Planned trips
    if ($('#userTrips')) {
        $('#userTrips').innerHTML = trips.length
            ? trips.map(trip => `
                <div class="panel">
                    <h3>${esc(trip.title || 'My Trip')}</h3>

                    <p class="small">
                        Saved on: ${esc(fmtT(trip.created_at))}
                    </p>

                    <button
                        class="btn sm"
                        onclick="openTrip(${Number(trip.id)})">
                        View Trip
                    </button>
                </div>
            `).join('')
            : `
                <div class="empty">
                    You have not saved any trips yet.
                </div>
            `;
    }

    // Saved destinations
    if ($('#userDestinations')) {
        $('#userDestinations').innerHTML = destinations.length
            ? destinations.map(id => {
                const d = dest(id);

                return `
                    <div class="panel">
                        <b>${esc(d ? d.name : id)}</b>
                    </div>
                `;
            }).join('')
            : `
                <div class="empty">
                    You have not saved any destinations yet.
                </div>
            `;
    }

    // Saved hotels and other places
    if ($('#userPlaces')) {
        $('#userPlaces').innerHTML = places.length
            ? places.map(place => `
                <div class="panel">
                    <b>${esc(place.name || place.place_key || 'Saved place')}</b>

                    <p class="small">
                        ${esc(place.category || 'Saved place')}
                    </p>
                </div>
            `).join('')
            : `
                <div class="empty">
                    You have not saved any places yet.
                </div>
            `;
    }
}

HOOKS.userdash = renderUserDashboard;

// =====================================
// LOGIN / REGISTER FORM
// =====================================

function showAuth(mode) {
    const reg = mode === 'register';

    modal(`
        <h2>${esc(reg ? t('register') : t('sign_in'))}</h2>

        <form id="af" onsubmit="submitAuth(event,'${mode}')">

            ${reg ? `
                <label for="an">${esc(t('name'))}</label>
                <input
                    id="an"
                    required
                    maxlength="60"
                    autocomplete="name"
                >
            ` : ''}

            <label for="ae">${esc(t('email'))}</label>
            <input
                id="ae"
                type="email"
                required
                autocomplete="email"
            >

            <label for="ap">
                ${esc(t('password'))}${reg ? ' (8+)' : ''}
            </label>

            <input
                id="ap"
                type="password"
                required
                minlength="${reg ? 8 : 1}"
                autocomplete="${reg ? 'new-password' : 'current-password'}"
            >

            <p class="err" id="aerr" role="alert"></p>

            <button class="btn" type="submit">
                ${esc(reg ? t('register') : t('sign_in'))}
            </button>

            <button
                class="btn alt"
                type="button"
                onclick="showAuth('${reg ? 'login' : 'register'}')"
            >
                ${esc(reg ? t('sign_in') : t('register'))}
            </button>

        </form>
    `);
}

// =====================================
// LOGIN / REGISTER SUBMISSION
// =====================================

async function submitAuth(e, mode) {

    e.preventDefault();

    const body = {
        email: $('#ae').value,
        password: $('#ap').value
    };

    if (mode === 'register') {
        body.name = $('#an').value;
    }

    const r = await call(
        'POST',
        '/api/auth/' + mode,
        body
    );

    if (!r.ok) {
        $('#aerr').textContent =
            r.error === 'offline'
                ? t('offline_banner')
                : r.error;

        return;
    }

    // Store logged-in user details.
    ME = r.data.user;

    // Admin goes to the separate Admin Dashboard.
    if (ME.role === 'admin') {
        window.location.href = '/admin';
        return;
    }

    // Load the tourist's saved account data.
    await Store.sync();
    await Store.refresh();

    updateAcct();
    buildNav();

    $('#dlg').close();

    toast('✓ ' + ME.name);

    // After tourist login, open the normal Home page.
    go('home');
}

// =====================================
// LOGOUT
// =====================================

async function doLogout() {

    await call('POST', '/api/auth/logout');

    ME = null;

    SERVER = {
        destinations: [],
        places: [],
        itineraries: []
    };

    updateAcct();
    buildNav();

    $('#dlg').close();

    // Return to public Home.
    go('home');
}

// =====================================
// REVIEWS
// =====================================

const stars = n =>
    '★'.repeat(n) + '☆'.repeat(5 - n);

async function loadReviews(key, box) {

    const el = typeof box === 'string' ? $(box) : box;

    if (!el) return;

    el.innerHTML = `<p class="small">${esc(t('loading'))}</p>`;

    const r = await call(
        'GET',
        '/api/reviews?place=' + encodeURIComponent(key)
    );

    if (!r.ok) {
        el.innerHTML = `<p class="small">${unav()}</p>`;
        return;
    }

    const d = r.data;

    const mine = d.reviews.find(x => x.mine);

    el.innerHTML =
        `<h4>${esc(t('reviews'))}${
            d.count
                ? ` · ${d.average.toFixed(1)} ★ (${d.count})`
                : ''
        }</h4>

        <p class="small">${esc(d.source)}</p>`

        +

        (
            d.count
                ? d.reviews.map(x => `
                    <div class="rv">
                        <b>${stars(x.rating)}</b>

                        <span class="small">
                            ${esc(x.author)} · ${esc(fmtT(x.created_at))}
                        </span>

                        <p>${esc(x.text)}</p>
                    </div>
                `).join('')

                : `<p class="small">${esc(t('no_reviews'))}</p>`
        )

        +

        (
            ME
                ? `
                    <form onsubmit="submitReview(event,'${esc(key)}',${mine ? mine.id : 0})">

                        <label>
                            ${esc(mine ? t('your_review') : t('write_review'))}
                        </label>

                        <select class="rr" aria-label="${esc(t('rating'))}">
                            ${[5,4,3,2,1].map(n => `
                                <option
                                    value="${n}"
                                    ${mine && mine.rating == n ? 'selected' : ''}
                                >
                                    ${stars(n)}
                                </option>
                            `).join('')}
                        </select>

                        <textarea
                            class="rt"
                            required
                            minlength="10"
                            maxlength="1000"
                            rows="3"
                        >${esc(mine ? mine.text : '')}</textarea>

                        <p class="err rerr" role="alert"></p>

                        <button class="btn sm" type="submit">
                            ${esc(t('submit'))}
                        </button>

                        ${mine ? `
                            <button
                                class="btn alt sm"
                                type="button"
                                onclick="deleteReview(${mine.id},'${esc(key)}',this)"
                            >
                                ${esc(t('remove'))}
                            </button>
                        ` : ''}

                    </form>
                `

                : `
                    <p class="small">
                        ${esc(t('review_login'))}

                        <button
                            class="btn alt sm"
                            onclick="showAuth('login')"
                        >
                            ${esc(t('sign_in'))}
                        </button>
                    </p>
                `
        );
}

async function submitReview(e, key, id) {

    e.preventDefault();

    const f = e.target;

    const body = {
        place: key,
        rating: +f.querySelector('.rr').value,
        text: f.querySelector('.rt').value
    };

    const r = id
        ? await call('PUT', '/api/reviews/' + id, body)
        : await call('POST', '/api/reviews', body);

    if (!r.ok) {
        f.querySelector('.rerr').textContent = r.error;
        return;
    }

    loadReviews(key, f.closest('.rvbox'));
}

async function deleteReview(id, key, btn) {

    const r = await call('DELETE', '/api/reviews/' + id);

    if (!r.ok) {
        return toast(r.error);
    }

    loadReviews(key, btn.closest('.rvbox'));
}

// =====================================
// SAVED PAGE
// =====================================

function renderSaved() {

    const loc = lget();

    const dests = ME ? SERVER.destinations : loc.dest;

    const pl = ME ? SERVER.places : loc.places;

    const trips = ME ? SERVER.itineraries : loc.trips;

    const row = (label, btn) => `
        <div class="act panel">
            <span>${label}</span>
            ${btn}
        </div>
    `;

    $('#sout').innerHTML =

        (ME ? '' : `
            <div class="demo">
                ${esc(t('saved_login'))}

                <button
                    class="btn alt sm"
                    onclick="showAuth('login')"
                >
                    ${esc(t('sign_in'))}
                </button>
            </div>
        `)

        +

        `<h3>${esc(t('saved_dest'))}</h3>`

        +

        (
            dests.length
                ? dests.map(id => {
                    const d = dest(id);

                    return row(
                        esc(d ? d.name : id),
                        `<button class="btn alt sm"
                            onclick="Store.toggleDest('${esc(id)}')">
                            ${esc(t('remove'))}
                        </button>`
                    );
                }).join('')

                : `<div class="empty">${esc(t('saved_none'))}</div>`
        )

        +

        `<h3>${esc(t('saved_hotels'))}</h3>`

        +

        (
            pl.length
                ? pl.map(p => row(
                    `${esc(p.name || p.place_key)}
                    <span class="tag">${esc(p.category || '')}</span>
                    ${p.dest_id && dest(p.dest_id)
                        ? esc(dest(p.dest_id).name)
                        : ''}`,

                    `<button class="btn alt sm"
                        onclick='Store.togglePlace(${JSON.stringify({
                            place_key: p.place_key
                        }).replace(/'/g, '&#39;')})'>
                        ${esc(t('remove'))}
                    </button>`
                )).join('')

                : `<div class="empty">${esc(t('saved_none'))}</div>`
        )

        +

        `<h3>${esc(t('saved_trips'))}</h3>`

        +

        (
            trips.length
                ? trips.map(x => row(
                    `${esc(x.title)}
                    <span class="small">${esc(fmtT(x.created_at))}</span>`,

                    `<button class="btn sm"
                        onclick="openTrip(${x.id})">
                        ${esc(t('open'))}
                    </button>

                    <button class="btn alt sm"
                        onclick="deleteTrip(${x.id})">
                        ${esc(t('remove'))}
                    </button>`
                )).join('')

                : `<div class="empty">${esc(t('saved_none'))}</div>`
        )

        +

        (ME ? '' : `
            <p>
                <button class="btn red" onclick="clearLocal()">
                    ${esc(t('clear_all'))}
                </button>
            </p>
        `);
}

async function openTrip(id) {

    let p;

    if (ME) {

        const r = await call(
            'GET',
            '/api/me/itineraries/' + id
        );

        if (!r.ok) return toast(r.error);

        p = r.data.payload;

    } else {

        const x = lget().trips.find(t => t.id == id);

        p = x && x.payload;
    }

    if (p) {

        go('planner');

        renderPlan(p);
    }
}

async function deleteTrip(id) {

    if (ME) {

        const r = await call(
            'DELETE',
            '/api/me/itineraries/' + id
        );

        if (!r.ok) return toast(r.error);

        await Store.refresh();

    } else {

        const v = lget();

        v.trips = v.trips.filter(x => x.id != id);

        lset(v);
    }

    renderSaved();
}

function clearLocal() {

    lset({
        dest: [],
        places: [],
        trips: []
    });

    renderSaved();
}

HOOKS.saved = renderSaved;
