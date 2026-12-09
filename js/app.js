
/* app.js: start-up.
   Loads real destinations, signs the user in if a session exists,
   and opens the right page.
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

    // Restore login session and load destinations
    await refreshMe();
    await loadDestinations();

    // Open the requested page
    const want = (location.hash || '#home').slice(1);

    go(
        PAGES.some(p => p[0] == want)
            ? want
            : 'home'
    );

})();
