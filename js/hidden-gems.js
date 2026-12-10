/* Hidden Gems page. Requires the existing core.js globals: ME, HOOKS and toast(). */

const HIDDEN_GEMS_API = '/api/hidden-gems';

function hgEsc(value) {
    return String(value ?? '').replace(/[&<>"']/g, ch => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    })[ch]);
}

async function hgLoad() {
    const grid = document.getElementById('hgGrid');
    if (!grid) return;

    grid.innerHTML = '<div class="empty">Loading hidden gems…</div>';

    try {
        const query = document.getElementById('hgSearch')?.value.trim() || '';
        const response = await fetch(`${HIDDEN_GEMS_API}?q=${encodeURIComponent(query)}`);
        const data = await response.json();

        if (!response.ok) throw new Error(data.error || 'Could not load places.');

        if (!data.gems.length) {
            grid.innerHTML = '<div class="empty">No Hidden Gems found yet. Be the first to share one!</div>';
            return;
        }

        grid.innerHTML = data.gems.map(gem => {
            const photos = (gem.photos || []).map((url, index) =>
                `<img src="${hgEsc(url)}" alt="${hgEsc(gem.place_name)} photo ${index + 1}" loading="lazy">`
            ).join('');

            const map = gem.map_link
                ? `<a href="${hgEsc(gem.map_link)}" target="_blank" rel="noopener">Open map ↗</a>`
                : '';

            const ownPost = ME && Number(ME.id) === Number(gem.user_id)
                ? `<button class="btn red sm" type="button" onclick="hgDelete(${Number(gem.id)})">Delete my post</button>`
                : '';

            return `
                <article class="hg-card">
                    <div class="hg-photos">${photos}</div>
                    <div class="hg-card-body">
                        <span class="tag">${hgEsc(gem.category)}</span>
                        <h3>${hgEsc(gem.place_name)}</h3>
                        <p class="hg-address">${hgEsc(gem.address)}</p>
                        <p>${hgEsc(gem.description)}</p>
                        <p><b>Why visit?</b> ${hgEsc(gem.why_visit)}</p>
                        <div class="hg-card-footer">
                            <small>Shared by ${hgEsc(gem.author)}</small>
                            ${map}
                            ${ownPost}
                        </div>
                    </div>
                </article>`;
        }).join('');
    } catch (error) {
        grid.innerHTML = `<div class="empty">${hgEsc(error.message)}</div>`;
    }
}


function hgShareClick(event) {
    if (!ME) {
        if (typeof openAccount === 'function') openAccount();
        else if (typeof showAuth === 'function') showAuth('login');
        return false;
    }

    return true;
}


async function hgSubmit(event) {
    event.preventDefault();

    if (!ME) {
        toast('Please sign in before sharing a Hidden Gem.');
        if (typeof openAccount === 'function') openAccount();
        return;
    }

    const form = document.getElementById('hgForm');
    const button = form.querySelector('button[type="submit"]');
    const formData = new FormData(form);
    button.disabled = true;
    button.textContent = 'Sharing…';

    try {
        const response = await fetch(HIDDEN_GEMS_API, {
            method: 'POST',
            body: formData,
            credentials: 'same-origin'
        });
        const data = await response.json();

        if (!response.ok) throw new Error(data.error || 'Could not share this place.');

        form.reset();
        toast(data.message || 'Hidden Gem shared successfully.');
        await hgLoad();
    } catch (error) {
        toast(error.message);
    } finally {
        button.disabled = false;
        button.textContent = 'Share Hidden Gem';
    }
}

async function hgDelete(id) {
    if (!confirm('Delete your Hidden Gem post? This cannot be undone.')) return;

    try {
        const response = await fetch(`${HIDDEN_GEMS_API}/${id}`, {
            method: 'DELETE',
            credentials: 'same-origin'
        });
        const data = await response.json();

        if (!response.ok) throw new Error(data.error || 'Could not delete this post.');
        toast('Your post has been deleted.');
        await hgLoad();
    } catch (error) {
        toast(error.message);
    }
}

function hgSearch() {
    hgLoad();
}

if (typeof HOOKS !== 'undefined') {
    HOOKS['hidden-gems'] = hgLoad;
}
