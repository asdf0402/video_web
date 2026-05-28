const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// ── Mock data ──────────────────────────────────────────────────
const DUMMY_VIDEOS = Array.from({ length: 50 }, (_, i) => ({
    id: i + 1,
    title: `영상 제목 ${i + 1}`,
    channel: `채널 ${(i % 5) + 1}`,
    thumbnail: "",
}));

// ── Video grid ─────────────────────────────────────────────────
const PAGE_SIZE = 12;
let currentPage = 1;
let isLoading = false;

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
    const thumb = video.thumbnail
        ? `<img src="${esc(video.thumbnail)}" alt="${esc(video.title)}">`
        : `<div class="thumbnail-placeholder" aria-hidden="true"></div>`;
    card.innerHTML = `
        <figure class="thumbnail">
            ${thumb}
            <figcaption>${esc(video.title)}</figcaption>
        </figure>
    `;
    return card;
}

function loadMore() {
    if (isLoading) return;
    const start = (currentPage - 1) * PAGE_SIZE;
    const items = DUMMY_VIDEOS.slice(start, start + PAGE_SIZE);
    if (items.length === 0) return;

    isLoading = true;
    items.forEach(v => grid.appendChild(createCard(v)));
    currentPage++;
    isLoading = false;

    // sentinel이 여전히 뷰포트 안이면 한 번 더 채워서 옵저버가 다시 트리거되도록 한다.
    const rect = scrollEndEl.getBoundingClientRect();
    if (rect.top < window.innerHeight) loadMore();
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

// ── Auth ───────────────────────────────────────────────────────
const authBtn = document.getElementById('auth-btn');
let currentUser = null;

async function fetchMe() {
    const res = await fetch('/me');
    return res.ok ? res.json() : null;
}

async function loadAuthState() {
    let me = await fetchMe();
    if (!me) {
        const r = await fetch('/refresh', { method: 'POST' });
        if (r.ok) me = await fetchMe();
    }
    currentUser = me;
    authBtn.textContent = me ? `로그아웃 (${me.username})` : '로그인';
    authBtn.hidden = false;
}

authBtn.addEventListener('click', async () => {
    if (currentUser) {
        await fetch('/logout', { method: 'POST' });
        location.reload();
    } else {
        location.href = '/login-page';
    }
});

loadAuthState();

// ── Boot ───────────────────────────────────────────────────────
loadMore();
