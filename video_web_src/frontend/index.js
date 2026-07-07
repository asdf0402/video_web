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

// 현재 선택된 카테고리 id(null = 전체). 칩 클릭으로 바뀌면 그리드를 비우고 1페이지부터 다시 불러온다.
let currentCategory = null;

// 요청 세대 토큰. 칩 전환마다 증가시켜, 이전 카테고리로 나갔던 fetch의 응답이 뒤늦게
// 도착해도(경쟁 상태) 새 그리드에 섞이거나 페이지 카운터를 망치지 않도록 폐기한다.
let requestGen = 0;

const grid = document.querySelector('#video-grid');
const scrollEndEl = document.querySelector('#scroll-end');
const chipBar = document.querySelector('#category-chips');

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
    const gen = requestGen;
    isLoading = true;
    try {
        const categoryParam = currentCategory != null
            ? `&category=${encodeURIComponent(currentCategory)}` : '';
        const res = await fetch(`/videos?page=${currentPage}&seed=${encodeURIComponent(FEED_SEED)}${categoryParam}`);
        if (gen !== requestGen) return;  // 응답 대기 중 칩이 바뀌었으면 이 응답은 버린다
        if (!res.ok) return;
        const data = await res.json();
        if (gen !== requestGen) return;
        if (data.total !== undefined) totalVideos = data.total;
        data.videos.forEach(v => grid.appendChild(createCard(v)));
        currentPage++;
    } finally {
        // 칩 핸들러가 잠금을 이미 새 세대용으로 풀었을 수 있으므로 내 세대일 때만 해제.
        if (gen === requestGen) isLoading = false;
    }
    if (gen !== requestGen) return;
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

// ── Category chips ─────────────────────────────────────────────
async function loadCategories() {
    try {
        const res = await fetch('/categories');
        if (!res.ok) return;
        const data = await res.json();
        const chips = ['<button class="chip active" type="button">전체</button>'];
        for (const c of data.categories) {
            chips.push(`<button class="chip" type="button" data-category-id="${esc(c.id)}">${esc(c.name)}</button>`);
        }
        chipBar.innerHTML = chips.join('');
    } catch {
        /* 칩 바 없이도 홈 피드는 동작한다 */
    }
}

chipBar.addEventListener('click', (e) => {
    const chip = e.target.closest('.chip');
    if (!chip || chip.classList.contains('active')) return;
    chipBar.querySelector('.chip.active')?.classList.remove('active');
    chip.classList.add('active');
    const id = chip.dataset.categoryId;
    currentCategory = id != null ? Number(id) : null;
    // 그리드/페이지네이션 리셋 후 새 필터로 1페이지부터 다시 로드.
    // 세대를 올려 진행 중이던 이전 카테고리 fetch를 무효화하고, 그 요청이 잡고 있던
    // isLoading 잠금도 강제로 푼다(안 풀면 새 loadMore가 즉시 리턴해 첫 페이지가 스킵됨).
    requestGen++;
    grid.innerHTML = '';
    currentPage = 1;
    totalVideos = Infinity;
    isLoading = false;
    loadMore();
});

// 하단 '카테고리' 버튼: 칩 바가 화면 상단에 항상 떠 있으므로 맨 위로 스크롤만 한다.
document.querySelector('.category').addEventListener('click', () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
});

// ── Bottom nav routing (data-route가 있는 버튼만) ──────────────
document.getElementById('nav_under').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-route]');
    if (btn) location.href = btn.dataset.route;
});

// ── Boot ───────────────────────────────────────────────────────
loadCategories();
loadMore();
