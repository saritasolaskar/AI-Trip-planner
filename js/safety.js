
/* safety.js: emergency numbers, nearby services, alerts and accessibility notes. */

let safetyRenderId = 0;

async function renderSafety() {
    const renderId = ++safetyRenderId;

    const id = $('#sdest').value || (DEST[0] && DEST[0].id);

    if (!id) return;

    // Show loading states separately.
    $('#semerg').innerHTML =
        `<p class="small">${esc(t('loading'))}</p>`;

    $('#snearby').innerHTML =
        `<p class="small">${esc(t('loading'))}</p>`;

    alertsInto('#salerts', id);

    // First load emergency numbers.
    const em = await apiGet('/api/emergency');

    if (renderId !== safetyRenderId) return;

    if (!em || !em.numbers) {
        $('#semerg').innerHTML =
            `<div class="demo">${esc(t('offline_banner'))}</div>`;
    } else {
        $('#semerg').innerHTML = `
            <p class="small">${esc(t('tap_call'))}</p>

            <div class="numgrid">
                ${em.numbers.map(n => `
                    <div class="numcard">
                        <a class="num" href="tel:${esc(n.number)}">
                            <b>${esc(n.number)}</b>
                        </a>

                        <span>${esc(n.label)}</span>

                        <a class="small"
                           href="${esc(safeUrl(n.source))}"
                           target="_blank"
                           rel="noopener">
                            ${esc(n.source_name)}
                        </a>
                    </div>
                `).join('')}
            </div>
        `;
    }

    // Load nearby services separately.
    const nearbyResponse = await apiGet(
        '/api/emergency/nearby?destination=' +
        encodeURIComponent(id)
    );

    if (renderId !== safetyRenderId) return;

    if (!nearbyResponse || !nearbyResponse.nearby) {
        $('#snearby').innerHTML =
            `<p class="small">${esc(t('unavailable'))}: OpenStreetMap</p>`;
        return;
    }

    const nb = nearbyResponse.nearby;

    const sec = (title, x) => {
        x = x || { items: [], unavailable: true };

        return `
            <div class="panel">
                <h4>${esc(title)}</h4>

                ${
                    x.unavailable
                    ? `
                        <p class="small">
                            ${esc(t('unavailable'))}: OpenStreetMap
                        </p>
                    `
                    : x.items && x.items.length
                        ? x.items.slice(0, 6).map(it => `
                            <p>
                                <b>${esc(it.name || t('unavailable'))}</b>

                                <span class="small">
                                    ${it.distance_km}
                                    ${esc(t('km_from_centre'))}
                                </span>

                                ${
                                    it.opening_hours
                                    ? `
                                        <br>
                                        <span class="small">
                                            ${esc(t('opening_hours'))}:
                                            ${esc(it.opening_hours)}
                                        </span>
                                    `
                                    : ''
                                }

                                ${accHtml(it)}
                                ${contactHtml(it)}
                            </p>
                        `).join('')
                        : `
                            <p class="small">
                                ${esc(t('unavailable'))}
                            </p>
                        `
                }
            </div>
        `;
    };

    $('#snearby').innerHTML = `
        <h3>${esc(t('nearby_services'))}</h3>

        ${sec(t('hospitals'), nb.hospitals)}
        ${sec(t('police_st'), nb.police)}
        ${sec(t('pharm'), nb.pharmacies)}

        <p class="small">${esc(t('acc_note'))}</p>

        ${
            nb.hospitals
            ? srcLine(
                'OpenStreetMap contributors',
                nb.hospitals.fetched_at,
                'https://www.openstreetmap.org/copyright'
            )
            : ''
        }
    `;
}

HOOKS.safety = renderSafety;
