const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

const CH_ID = decodeURIComponent(window.location.pathname.split('/')[2] ?? '');
let IS_OWNER = false;

// ── Video grid ─────────────────────────────────────────────────
const PAGE_SIZE = 12;
let currentPage = 1;
let isLoading = false;
let totalVideos = Infinity;
let ready = false;  // 채널 초기 로드(첫 페이지)가 끝나기 전엔 추가 로드를 막는다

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

// 카드 메타 표기는 홈(index.js)과 같은 규칙을 쓴다.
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

function formatDuration(sec) {
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    const pad = n => String(n).padStart(2, '0');
    return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

// 홈 카드와 같은 형태. 채널 페이지에서는 채널명 줄만 생략한다(같은 채널이니 중복).
function createCard(video) {
    const card = document.createElement('a');
    card.className = 'video-card';
    card.href = `/video/${encodeURIComponent(video.id)}`;
    const thumb = video.thumbnail_url
        ? `<img src="${esc(video.thumbnail_url)}" alt="" loading="lazy">`
        : `<div class="thumbnail-placeholder" aria-hidden="true"></div>`;
    // 재생시간 배지는 응답에 duration_sec가 있을 때만 그린다(현재 ChannelVideoOut에는 없음).
    const duration = video.duration_sec != null
        ? `<span class="thumb-duration">${esc(formatDuration(video.duration_sec))}</span>`
        : '';
    const sub = [formatViews(video.views), formatRelativeTime(video.uploaded_at)]
        .filter(Boolean)
        .join(' · ');
    card.innerHTML = `
        <figure class="thumbnail">
            ${thumb}
            ${duration}
        </figure>
        <div class="card-info">
            <span class="card-title">${esc(video.title)}</span>
            <span class="card-sub">${esc(sub)}</span>
        </div>
    `;
    return card;
}

async function loadMore() {
    if (!ready || isLoading || grid.children.length >= totalVideos) return;
    isLoading = true;
    try {
        const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}?page=${currentPage}`, { headers: { Accept: 'application/json' } });
        if (!res.ok) return;
        const data = await res.json();
        totalVideos = data.total;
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

// ── Channel templates ──────────────────────────────────────────
function boardItem(p) {
    return `
    <div class="board-item">
        <div class="board-avatar"></div>
        <div class="board-body">
            <div class="board-title">${esc(p.title)}</div>
            <div class="board-meta">
                <span>${esc(p.time)}</span>
                <span>댓글 ${esc(p.comments)}</span>
            </div>
        </div>
        <div class="board-likes" aria-label="좋아요 ${esc(p.likes)}개">
            <span aria-hidden="true">♡</span> ${esc(p.likes)}
        </div>
    </div>`;
}

function playlistCard(p) {
    return `
    <a class="playlist-card" href="/playlist/${encodeURIComponent(p.id)}">
        <div class="playlist-thumb">
            <div class="playlist-count-badge">${esc(p.video_count)}<small>개</small></div>
        </div>
        <div class="playlist-info">
            <div class="playlist-name">${esc(p.name)}</div>
            <div class="playlist-meta">영상 ${esc(p.video_count)}개</div>
        </div>
    </a>`;
}

// 재생목록 탭 lazy-load: 첫 활성화 때만 공개 재생목록을 불러온다(실패 시 다음 활성화에 재시도).
let playlistsLoaded = false;
async function loadChannelPlaylists() {
    if (playlistsLoaded) return;
    playlistsLoaded = true;
    const plGrid = document.getElementById('playlist-grid');
    try {
        const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}/playlists`);
        if (!res.ok) throw new Error();
        const data = await res.json();
        plGrid.innerHTML = data.playlists.length
            ? data.playlists.map(playlistCard).join('')
            : '<p style="padding:1rem;color:#888">재생목록이 없습니다.</p>';
    } catch {
        playlistsLoaded = false;
        plGrid.innerHTML = '<p style="padding:1rem;color:#888">재생목록을 불러올 수 없습니다.</p>';
    }
}

// ── Channel init ───────────────────────────────────────────────
async function initChannel() {
    let ch;
    try {
        const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}?page=1`, { headers: { Accept: 'application/json' } });
        if (!res.ok) throw new Error();
        ch = await res.json();
    } catch {
        showToast('채널을 찾을 수 없습니다.');
        setTimeout(() => { location.href = '/'; }, 1500);
        return;
    }
    IS_OWNER = ch.is_owner;

    const avatarEl = document.getElementById('channel-avatar');
    if (ch.avatar_url) {
        // encodeURI로 "를 %22로 만들어 url("…") 밖으로 빠져나가는 CSS 주입을 막는다.
        avatarEl.style.backgroundImage = `url("${encodeURI(ch.avatar_url)}")`;
        avatarEl.textContent = '';
    } else {
        avatarEl.textContent = (ch.name?.[0] ?? '?').toUpperCase();
    }
    document.getElementById('channel-name').textContent = ch.name;
    document.getElementById('channel-subs').textContent = `구독자 ${(ch.subscribe_num ?? 0).toLocaleString()}명`;
    document.getElementById('channel-count').textContent = `영상 ${ch.video_count}개`;
    document.getElementById('channel-desc').textContent = ch.description;

    document.getElementById('about-desc').textContent = ch.description;
    document.getElementById('about-subs').textContent = `${(ch.subscribe_num ?? 0).toLocaleString()}명`;
    document.getElementById('about-views').textContent = `${(ch.total_views ?? 0).toLocaleString()}회`;
    document.getElementById('about-since').textContent = ch.created_at
        ? new Date(ch.created_at).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' })
        : '';
    const linkEl = document.getElementById('about-link');
    if (linkEl) linkEl.hidden = true;

    // 재생목록 탭은 첫 활성화 때 lazy-load(loadChannelPlaylists). 게시판은 아직 백엔드가 없다.
    document.getElementById('board-list').innerHTML =
        '<p class="board-pending">게시판 기능은 준비 중입니다.</p>';

    // 관리는 더 이상 공개 탭이 아니라 별도 화면이다. 여기서 버튼을 감추는 건 편의일 뿐이고,
    // 실제 차단은 서버가 /channel/{id}/manage 에서 소유권을 확인해 리다이렉트로 처리한다.
    if (IS_OWNER) {
        const manageLink = document.getElementById('manage-link');
        manageLink.href = `/channel/${encodeURIComponent(CH_ID)}/manage`;
        manageLink.hidden = false;
    }

    setupTabs();
    setupSubscribeToggle(ch.is_subscribed);

    // 통합 응답에 담겨 온 첫 페이지 영상을 바로 채운다 (별도 호출 없음)
    totalVideos = ch.total;
    ch.videos.forEach(v => grid.appendChild(createCard(v)));
    currentPage = 2;
    ready = true;

    // 첫 페이지로 화면이 안 차면 이어서 로드
    const rect = scrollEndEl.getBoundingClientRect();
    if (rect.top < window.innerHeight && grid.children.length < totalVideos) loadMore();
}

// ── Tabs ───────────────────────────────────────────────────────
function setupTabs() {
    const tabs = Array.from(document.querySelectorAll('.a-tab'));
    const panelsRoot = document.getElementById('channel-panels');

    function activateTab(name, focus = false) {
        tabs.forEach(b => {
            const active = b.dataset.tab === name;
            b.classList.toggle('active', active);
            b.setAttribute('aria-selected', active ? 'true' : 'false');
            b.tabIndex = active ? 0 : -1;
            if (active && focus) b.focus();
        });

        const showVideos = name === 'videos';
        grid.hidden = !showVideos;
        scrollEndEl.hidden = !showVideos;
        panelsRoot.hidden = showVideos;

        document.querySelectorAll('#channel-panels .tab-panel').forEach(p => {
            p.classList.toggle('active', p.id === 'tab-' + name);
        });

        if (name === 'playlist') loadChannelPlaylists();
    }

    tabs.forEach(btn => {
        btn.addEventListener('click', () => activateTab(btn.dataset.tab));
        btn.addEventListener('keydown', e => {
            const i = tabs.indexOf(btn);
            if (e.key === 'ArrowRight') { e.preventDefault(); activateTab(tabs[(i + 1) % tabs.length].dataset.tab, true); }
            if (e.key === 'ArrowLeft')  { e.preventDefault(); activateTab(tabs[(i - 1 + tabs.length) % tabs.length].dataset.tab, true); }
        });
    });
}

// ── Subscribe toggle ───────────────────────────────────────────
function applySubState(subBtn, subscribed) {
    subBtn.classList.toggle('subscribed', subscribed);
    subBtn.textContent = subscribed ? '구독 중' : '구독';
    subBtn.setAttribute('aria-pressed', subscribed ? 'true' : 'false');
}

function setupSubscribeToggle(initialSubscribed) {
    const subBtn = document.getElementById('subBtn');
    if (!subBtn) return;
    // 소유자에게는 구독 버튼을 숨긴다(자기 채널은 구독 불가).
    if (IS_OWNER) {
        subBtn.hidden = true;
        return;
    }
    let subscribed = !!initialSubscribed;
    applySubState(subBtn, subscribed);
    subBtn.addEventListener('click', async () => {
        subBtn.disabled = true;
        try {
            const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}/subscribe`, {
                method: subscribed ? 'DELETE' : 'POST',
            });
            if (res.status === 401) {
                location.href = '/login-page';
                return;
            }
            if (!res.ok) return;
            const data = await res.json();
            subscribed = !!data.subscribed;
            applySubState(subBtn, subscribed);
            document.getElementById('channel-subs').textContent =
                `구독자 ${(data.subscribe_num ?? 0).toLocaleString()}명`;
        } catch (err) {
            console.error(err);
        } finally {
            subBtn.disabled = false;
        }
    });
}

// ── Bottom nav routing (data-route가 있는 버튼만) ──────────────
document.getElementById('nav_under')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-route]');
    if (btn) location.href = btn.dataset.route;
});

// ── Boot ───────────────────────────────────────────────────────
if (!CH_ID) {
    location.href = '/';
} else {
    initChannel();
}
