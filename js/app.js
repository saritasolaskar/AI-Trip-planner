
/* app.js: start-up.
   Loads real destinations, restores the login session,
   and opens the correct page based on user role.
   AI Assistant has been removed.
*/

(async function init(){

    // Set the selected language
    document.documentElement.lang = LANG;
    $('#lang').value = LANG;

    // Populate month dropdowns
    const mopts = MON.map((m, i) =>
        `<option value="${i + 1}">${m}</option>`
    ).join('');

    const cm = new Date().getMonth() + 1;

    ['#xm', '#im'].forEach(s => {
        $(s).innerHTML = mopts;
        $(s).value = cm;
    });

    // Initialize website interface
    translateDom();
    buildNav();
    updateAcct();

    // Mobile navigation
    $('#burger').onclick = () =>
        $('nav').classList.toggle('open');

    // Check backend connection
    const h = await call('GET', '/api/health');

    if (!h.ok) {
        const o = $('#offline');
        o.hidden = false;
        o.textContent = t('offline_banner');
    }

    // Restore login session
    await refreshMe();

    // Load destinations
    await loadDestinations();

    // Admin: open separate Admin Dashboard
    if (ME && ME.role === 'admin') {
        window.location.replace('/admin');
        return;
    }

    // Tourist: open normal Home page
    if (ME && ME.role === 'user') {
        go('home');
        return;
    }

    // Not signed in: open public page only
    const want = (location.hash || '#home').slice(1);

    const publicPages = PAGES.filter(p =>
        p[0] !== 'userdash' &&
        p[0] !== 'dash'
    );

    go(
        publicPages.some(p => p[0] === want)
            ? want
            : 'home'
    );

})();

/* app.js: start-up.
   Loads real destinations, restores the login session,
   and opens the correct page based on user role.
   AI Assistant has been removed.
*/

(async function init(){

    // Set the selected language.
    document.documentElement.lang = LANG;
    $('#lang').value = LANG;

    // Populate month dropdowns.
    const mopts = MON.map((m, i) =>
        `<option value="${i + 1}">${m}</option>`
    ).join('');

    const cm = new Date().getMonth() + 1;

    ['#xm', '#im'].forEach(s => {
        $(s).innerHTML = mopts;
        $(s).value = cm;
    });

    // Initialize website interface.
    translateDom();
    buildNav();
    updateAcct();

    // Mobile navigation.
    $('#burger').onclick = () =>
        $('nav').classList.toggle('open');

    // Check backend connection.
    const h = await call('GET', '/api/health');

    if (!h.ok) {
        const o = $('#offline');
        o.hidden = false;
        o.textContent = t('offline_banner');
    }

    // Restore login session.
    await refreshMe();

    // Load destinations.
    await loadDestinations();

    // Admin: open separate Admin Dashboard.
    if (ME && ME.role === 'admin') {
        window.location.replace('/admin');
        return;
    }

    // Tourist: open normal Home page.
    if (ME && ME.role === 'user') {
        go('home');
        return;
    }

    // Visitor who is not signed in:
    // public pages are available, but dashboards are hidden.
    const want = (location.hash || '#home').slice(1);

    const publicPages = PAGES.filter(p =>
        p[0] !== 'userdash' &&
        p[0] !== 'dash' &&
        p[0] !== 'forecast'
    );

    go(
        publicPages.some(p => p[0] === want)
            ? want
            : 'home'
    );

})();
