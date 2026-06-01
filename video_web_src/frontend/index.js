const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// ── Video grid ─────────────────────────────────────────────────
const PAGE_SIZE = 12;
let currentPage = 1;
let isLoading = false;
let totalVideos = Infinity;

const grid = document.querySelector('#video-grid');
const scrollEndEl = document.querySelector('#scroll-end');

function showToast(msg) {
    const t = document.createElement('div');
    t.className = 'toast';
    t.textContent = msg;
    document.body.appendChild(t);
    requestAnimationFrame(() => t.classList.add('visible'));
    setTimeout(() => { t.classList.remove('visible'); setTimeout(() => t.remove(), 300); }, 3000);
}

function createCard(video) {
    const card = document.createElement('div');
    card.className = 'video-card';
    const thumb = video.thumbnail_url
        ? `<img src="${esc(video.thumbnail_url)}" alt="${esc(video.title)}">`
        : `<div class="thumbnail-placeholder" aria-hidden="true"></div>`;
    card.innerHTML = `
        <figure class="thumbnail">
            ${thumb}
            <figcaption>${esc(video.title)}</figcaption>
        </figure>
    `;
    return card;
}

async function loadMore() {
    if (isLoading || grid.children.length >= totalVideos) return;
    isLoading = true;
    try {
        const res = await fetch(`/videos?page=${currentPage}`);
        if (!res.ok) return;
        const data = await res.json();
        if (data.total !== undefined) totalVideos = data.total;
        data.videos.forEach(v => grid.appendChild(createCard(v)));
        currentPage++;
    } finally {
        isLoading = false;
    }
    const rect = scrollEndEl.getBoundingClientRect();
    if (rect.top < window.innerHeight && grid.children.length < totalVideos) loadMore();
}

const observer = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting) loadMore();
});
observer.observe(scrollEndEl);

document.querySelector('#search-bar').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
        // TODO: submit search query to backend
    }
});

document.querySelector('.category').addEventListener('click', () => {
    // TODO: open category filter panel
});

// ── Boot ───────────────────────────────────────────────────────
loadMore();
