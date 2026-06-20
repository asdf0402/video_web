const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// ── Video grid ─────────────────────────────────────────────────
const PAGE_SIZE = 12;
let currentPage = 1;
let isLoading = false;
let totalVideos = Infinity;

// 새로고침마다 새로 생기는 피드 셔플 seed. 같은 페이지 로드(무한스크롤) 동안엔 고정이라
// 페이지 경계가 일관되고, 새로고침하면 새 seed → 개인화 피드 순서가 바뀐다(백엔드가 점수
// 비례 샘플링에 사용). 개인화 모델이 없으면 백엔드가 seed를 무시한다.
const FEED_SEED = (window.crypto?.randomUUID?.() ?? String(Math.random())).slice(0, 16);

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

function formatViews(n) {
    n = Number(n) || 0;
    let body;
    if (n >= 1e8) {
        const v = n / 1e8;
        body = (Number.isInteger(v) ? v : v.toFixed(1)) + '억';
    } else if (n >= 1e4) {
        const v = n / 1e4;
        body = (Number.isInteger(v) ? v : v.toFixed(1)) + '만';
    } else {
        body = n.toLocaleString('ko-KR');
    }
    return `조회수 ${body}회`;
}

function formatRelativeTime(iso) {
    if (!iso) return '';
    const then = new Date(iso).getTime();
    if (Number.isNaN(then)) return '';
    const sec = Math.max(0, Math.floor((Date.now() - then) / 1000));
    if (sec < 60) return '방금 전';
    const min = Math.floor(sec / 60);
    if (min < 60) return `${min}분 전`;
    const hr = Math.floor(min / 60);
    if (hr < 24) return `${hr}시간 전`;
    const day = Math.floor(hr / 24);
    if (day < 7) return `${day}일 전`;
    if (day < 30) return `${Math.floor(day / 7)}주 전`;
    if (day < 365) return `${Math.floor(day / 30)}개월 전`;
    return `${Math.floor(day / 365)}년 전`;
}

function createCard(video) {
    const hasId = video.id != null;
    const card = document.createElement(hasId ? 'a' : 'div');
    card.className = 'video-card';
    if (hasId) {
        card.href = `/video/${encodeURIComponent(video.id)}`;
        card.target = '_blank';
        card.rel = 'noopener';
    }
    const thumb = video.thumbnail_url
        ? `<img src="${esc(video.thumbnail_url)}" alt="${esc(video.title)}">`
        : `<div class="thumbnail-placeholder" aria-hidden="true"></div>`;
    const avatar = video.channel_avatar
        ? `<img class="card-avatar" src="${esc(video.channel_avatar)}" alt="${esc(video.channel_name)}">`
        : `<div class="card-avatar card-avatar-placeholder" aria-hidden="true"></div>`;
    const sub = [formatViews(video.views), formatRelativeTime(video.uploaded_at)]
        .filter(Boolean)
        .join(' · ');
    card.innerHTML = `
        <figure class="thumbnail">
            ${thumb}
        </figure>
        <div class="card-meta">
            ${avatar}
            <div class="card-info">
                <span class="card-title">${esc(video.title)}</span>
                <span class="card-channel">${esc(video.channel_name)}</span>
                <span class="card-sub">${esc(sub)}</span>
            </div>
        </div>
    `;
    return card;
}

async function loadMore() {
    if (isLoading || grid.children.length >= totalVideos) return;
    isLoading = true;
    try {
        const res = await fetch(`/videos?page=${currentPage}&seed=${encodeURIComponent(FEED_SEED)}`);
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
