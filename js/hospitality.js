
/* hospitality.js: REAL hotels from OpenStreetMap. */

let HOT = [];
let hotMeta = null;

async function loadHotels(refresh) {
    const destinationSelect = $('#hd');
    const list = $('#hlist');
    const typeSelect = $('#htype');

    // Check that required HTML elements exist.
    if (!destinationSelect || !list || !typeSelect) {
        console.error('Hospitality Finder HTML elements are missing.');
        return;
    }

    const id = destinationSelect.value;

    if (!id) {
        list.innerHTML = '<div class="empty">Please select a destination.</div>';
        return;
    }

    // Show loading message.
    list.innerHTML = `
        <div class="empty">
            ${esc(t('loading_places'))}
        </div>
    `;

    try {
        const r = await call(
            'GET',
            `/api/places?destination=${encodeURIComponent(id)}&category=hotels&limit=100${refresh === true ? '&refresh=1' : ''}`
        );

        // Handle backend or OpenStreetMap errors.
        if (!r.ok) {
            HOT = [];
            hotMeta = null;

            typeSelect.innerHTML =
                `<option value="">${esc(t('all'))}</option>`;

            list.innerHTML = failBox(r, 'loadHotels(true)');
            return;
        }

        // Validate the response.
        if (!r.data || !Array.isArray(r.data.items)) {
            throw new Error('Invalid hotel data received from the server.');
        }

        HOT = r.data.items;
        hotMeta = r.data;

        // Build hotel type filter.
        const kinds = [
            ...new Set(
                HOT.map(h => h.kind).filter(Boolean)
            )
        ];

        typeSelect.innerHTML =
            `<option value="">${esc(t('all'))}</option>` +
            kinds.map(k => `
                <option value="${esc(k)}">
                    ${esc(kindLbl(k))}
                </option>
            `).join('');

        renderHotels();

    } catch (error) {
        console.error('Hospitality Finder error:', error);

        HOT = [];
        hotMeta = null;

        list.innerHTML = `
            <div class="demo">
                Hospitality information could not be loaded.
                Please try again.
                <button class="btn alt sm" onclick="loadHotels(true)">
                    ${esc(t('retry'))}
                </button>
            </div>
        `;
    }
}


function renderHotels() {
    const list = $('#hlist');
    if (!list) return;

    const search = $('#hq2');
    const type = $('#htype');
    const stars = $('#hstars');
    const sort = $('#hs');

    if (!search || !type || !stars || !sort) return;

    const q = (search.value || '').toLowerCase();
    const ty = type.value;
    const st = +stars.value || 0;
    const s = sort.value;

    let filtered = HOT.map((h, i) => ({ h, i })).filter(x =>
        (!q || (x.h.name || '').toLowerCase().includes(q)) &&
        (!ty || x.h.kind === ty) &&
        (!st || parseFloat(x.h.stars) >= st)
    );

    filtered.sort((a, b) =>
        s === 'n'
            ? (a.h.name || '').localeCompare(b.h.name || '')
            : s === 's'
                ? (parseFloat(b.h.stars) || 0) -
                  (parseFloat(a.h.stars) || 0)
                : (a.h.distance_km || 0) -
                  (b.h.distance_km || 0)
    );

    list.innerHTML =
        filtered.map(({ h, i }) => hcard(h, i)).join('') ||
        (
            HOT.length
                ? `<div class="empty">${esc(t('saved_none'))}</div>`
                : hotMeta
                    ? `
                        <div class="empty">
                            No hotels found for this destination.
                            <button class="btn alt sm"
                                onclick="loadHotels(true)">
                                ${esc(t('retry'))}
                            </button>
                        </div>
                    `
                    : ''
        );
}


function hcard(h, i) {
    const key = 'osm:' + h.id;

    return `
        <article class="card">
            <div class="img hotelimg">
                <span class="emo">🏨</span>
            </div>

            <div class="bd">
                <h3>${esc(h.name)}</h3>

                <div>
                    <span class="tag">
                        ${esc(kindLbl(h.kind))}
                    </span>

                    ${h.stars
                        ? `<span class="tag">${esc(h.stars)} ★</span>`
                        : ''
                    }

                    <span class="small">
                        ${h.distance_km}
                        ${esc(t('km_from_centre'))}
                    </span>
                </div>

                ${h.address
                    ? `<div class="small">📍 ${esc(h.address)}</div>`
                    : ''
                }

                <div>
                    ${(h.amenities || []).map(a =>
                        `<span class="tag">${esc(a)}</span>`
                    ).join('')}
                </div>

                <div style="margin-top:auto">
                    <button class="btn sm"
                        onclick="hotelDetail(${i})">
                        ${esc(t('details'))}
                    </button>

                    <button class="btn alt sm"
                        onclick="favHotel(${i})">
                        ${Store.isPlace(key)
                            ? '♥ ' + esc(t('saved'))
                            : '♡ ' + esc(t('save'))
                        }
                    </button>
                </div>
            </div>
        </article>
    `;
}


function favHotel(i) {
    const h = HOT[i];
    if (!h) return;

    Store.togglePlace({
        place_key: 'osm:' + h.id,
        name: h.name,
        category: 'hotels',
        dest_id: $('#hd').value
    });
}


function hotelDetail(i) {
    const h = HOT[i];
    if (!h) return;

    modal(`
        <h2>${esc(h.name)}</h2>

        <p>
            <span class="tag">${esc(kindLbl(h.kind))}</span>
            ${h.stars
                ? `<span class="tag">${esc(h.stars)} ★</span>`
                : ''
            }
        </p>

        ${h.address
            ? `<p>📍 ${esc(h.address)}</p>`
            : ''
        }

        <p>
            ${(h.amenities || []).length
                ? h.amenities.map(a =>
                    `<span class="tag">${esc(a)}</span>`
                  ).join('')
                : `<span class="small">Amenities: ${unav()}</span>`
            }
        </p>

        ${accHtml(h)}
        ${contactHtml(h)}

        <div class="rvbox" id="hrv"></div>
    `);

    loadReviews('osm:' + h.id, '#hrv');
}


HOOKS.hotels = () => {
    const destinationSelect = $('#hd');

    if (!destinationSelect) return;

    if (
        !HOT.length ||
        (hotMeta && hotMeta.destination !== destinationSelect.value)
    ) {
        loadHotels();
    } else {
        renderHotels();
    }
};
