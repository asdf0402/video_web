// XSS guard — never interpolate untrusted text into innerHTML without this.
const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

const params = new URLSearchParams(location.search);
const CH_ID = params.get('channel');
const IS_OWNER = params.get('owner') === '1';

// ── Mock data ──────────────────────────────────────────────────
const DUMMY_VIDEOS = Array.from({ length: 50 }, (_, i) => ({
    id: i + 1,
    title: `영상 제목 ${i + 1}`,
    channel: `채널 ${(i % 5) + 1}`,
    thumbnail: "",
}));

const CHANNELS = {
    '1': {
        name: '샘플 채널', avatar: '샘',
        subs: '구독자 1.2만명', count: '영상 48개',
        desc: '기술/일상/리뷰 — 매주 화/금에 새 영상이 올라옵니다.',
        about: {
            desc: '안녕하세요, 샘플 채널입니다.\n\n이 채널에서는 다양한 주제의 영상을 업로드합니다.\n기술, 일상, 리뷰, 브이로그 등 다양한 콘텐츠를 다루고 있으니\n구독하고 새 영상을 놓치지 마세요!\n\n매주 화요일과 금요일에 새 영상을 업로드합니다.',
            subs: '12,400', views: '2,340,000', since: '2022년 3월 14일',
            link: 'sample-channel.com',
        },
    },
};

const POSTS = [
    { id:0, title:'새 영상 업로드 안내드립니다', time:'1시간 전', likes:42, comments:8 },
    { id:1, title:'이번 주 브이로그 촬영 준비 중입니다', time:'3일 전', likes:128, comments:23 },
    { id:2, title:'구독자 1만명 감사 이벤트 안내', time:'1주 전', likes:304, comments:67 },
    { id:3, title:'다음 시리즈 주제 투표해주세요!', time:'2주 전', likes:89, comments:41 },
    { id:4, title:'촬영 장비 바꿨습니다 — 후기 올릴게요', time:'3주 전', likes:56, comments:12 },
    { id:5, title:'잠시 휴재 공지', time:'1개월 전', likes:203, comments:88 },
];

const PLAYLISTS = [
    { id:0, title:'입문 시리즈', count:8, update:'2주 전' },
    { id:1, title:'심화 강의 모음', count:12, update:'1개월 전' },
    { id:2, title:'브이로그 컬렉션', count:5, update:'3주 전' },
    { id:3, title:'추천 영상 모음', count:20, update:'5일 전' },
    { id:4, title:'리뷰 시리즈', count:9, update:'2개월 전' },
    { id:5, title:'Q&A 모음', count:6, update:'1주 전' },
];

const MANAGE_STATS = [
    { label:'구독자',    value:'12,400',    change:'▲ 이번 달 +230',    dir:'up' },
    { label:'총 조회수', value:'2,340,000', change:'▲ 이번 달 +18,400', dir:'up' },
    { label:'업로드 영상', value:'48',      change:'이번 달 3개',        dir:'' },
];

const BG_COLORS = ['#e8e8e8','#e4ecf0','#ece8e4','#e4ece8','#ece4ec','#eceae4'];
const AGOS = ['2일 전','1주 전','3주 전','1개월 전','2개월 전'];

const bgFor  = id => BG_COLORS[id % BG_COLORS.length];
const agoFor = id => AGOS[id % AGOS.length];

function genVideos(count, offset) {
    return Array.from({ length: count }, (_, i) => {
        const id = i + offset;
        return {
            id,
            title: `영상 제목 ${id + 1} — 설명이 들어가는 자리입니다`,
            views: id * 1234 + 500,
            likes: id * 23 + 10,
        };
    });
}

// ── Infinite-scroll grid (홈 모드 + 채널 동영상 탭) ─────────────
const PAGE_SIZE = 12;
let currentPage = 1;
let isLoading = false;
let activeVideos = DUMMY_VIDEOS;

const grid = document.querySelector('#video-grid');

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
    // Skip <img> entirely when thumbnail is empty — an empty src triggers a spurious page request.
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
    const items = activeVideos.slice(start, start + PAGE_SIZE);
    if (items.length === 0) return;

    isLoading = true;
    items.forEach(v => grid.appendChild(createCard(v)));
    currentPage++;
    isLoading = false;
}

const observer = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting) loadMore();
});
observer.observe(document.querySelector('#scroll-end'));

document.querySelector('#search-bar').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
        // TODO: submit search query to backend
    }
});

document.querySelector('.category').addEventListener('click', () => {
    // TODO: open category filter panel
});

// ── Channel-mode templates ─────────────────────────────────────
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
    <div class="playlist-card" data-route="playlist" data-id="${esc(p.id)}">
        <div class="playlist-thumb" style="background:${bgFor(p.id)}">
            <div class="playlist-count-badge">${esc(p.count)}<small>개</small></div>
        </div>
        <div class="playlist-info">
            <div class="playlist-name">${esc(p.title)}</div>
            <div class="playlist-meta">최근 업데이트 ${esc(p.update)}</div>
        </div>
    </div>`;
}

function manageRow(v) {
    return `
    <div class="manage-video-row">
        <div class="manage-thumb" style="background:${bgFor(v.id)}"></div>
        <div class="manage-video-info">
            <div class="manage-video-title">${esc(v.title)}</div>
            <div class="manage-video-meta">${esc(agoFor(v.id))} 업로드</div>
        </div>
        <div class="manage-video-stats">
            <span>${v.views.toLocaleString()}<small>조회수</small></span>
            <span>${v.likes.toLocaleString()}<small>좋아요</small></span>
        </div>
        <button class="manage-btn" type="button" data-action="edit" data-id="${esc(v.id)}">수정</button>
    </div>`;
}

function renderManagePanel() {
    const stats = MANAGE_STATS.map(s => `
        <div class="manage-stat-card">
            <div class="manage-stat-label">${esc(s.label)}</div>
            <div class="manage-stat-val">${esc(s.value)}</div>
            <div class="manage-stat-change${s.dir ? ' ' + esc(s.dir) : ''}">${esc(s.change)}</div>
        </div>`).join('');

    const rows = genVideos(6, 0).map(manageRow).join('');

    return `
        <div class="manage-grid">${stats}</div>
        <div class="manage-section-bar">
            <h2 class="manage-section-title">영상 관리</h2>
            <button class="manage-btn primary" type="button" data-route="upload">+ 업로드</button>
        </div>
        <div>${rows}</div>`;
}

// ── Channel mode entry ─────────────────────────────────────────
function enterChannelMode(id) {
    const ch = CHANNELS[id];
    if (!ch) {
        showToast(`채널 '${id}'을(를) 찾을 수 없습니다.`);
        return;
    }

    document.body.classList.add('channel-mode');

    // 배너 채우기
    const banner = document.getElementById('channel-banner');
    document.getElementById('channel-avatar').textContent = ch.avatar;
    document.getElementById('channel-name').textContent = ch.name;
    document.getElementById('channel-subs').textContent = ch.subs;
    document.getElementById('channel-count').textContent = ch.count;
    document.getElementById('channel-desc').textContent = ch.desc;
    banner.hidden = false;

    // 동영상 그리드: 그 채널 영상만 최신순(역순)
    const channelLabel = `채널 ${id}`;
    activeVideos = DUMMY_VIDEOS
        .filter(v => v.channel === channelLabel)
        .slice()
        .reverse();
    currentPage = 1;
    grid.innerHTML = '';
    loadMore();

    // 패널 렌더
    document.getElementById('playlist-grid').innerHTML = PLAYLISTS.map(playlistCard).join('');
    document.getElementById('board-list').innerHTML = POSTS.map(boardItem).join('');

    const a = ch.about || {};
    document.getElementById('about-desc').textContent = a.desc || '';
    document.getElementById('about-subs').textContent = a.subs || '';
    document.getElementById('about-views').textContent = a.views || '';
    document.getElementById('about-since').textContent = a.since || '';
    const linkText = document.getElementById('about-link-text');
    const linkEl = document.getElementById('about-link');
    if (a.link) {
        linkText.textContent = a.link;
        linkEl.href = `https://${a.link}`;
    } else {
        linkEl.hidden = true;
    }

    // Owner 게이트
    if (IS_OWNER) {
        document.getElementById('tab-manage').innerHTML = renderManagePanel();
    } else {
        document.getElementById('tabbtn-manage')?.remove();
        document.getElementById('tab-manage')?.remove();
    }

    setupTabs();
    setupSubscribeToggle();

    // TODO: wire up manage panel buttons (data-action="edit", data-route="upload")
}


// ── Tabs (ARIA + arrow-key nav) ────────────────────────────────
function setupTabs() {
    const tabs = Array.from(document.querySelectorAll('.a-tab'));
    const panelsRoot = document.getElementById('channel-panels');
    const scrollEnd = document.getElementById('scroll-end');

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
        scrollEnd.hidden = !showVideos;
        panelsRoot.hidden = showVideos;

        document.querySelectorAll('#channel-panels .tab-panel').forEach(p => {
            p.classList.toggle('active', p.id === 'tab-' + name);
        });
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
function setupSubscribeToggle() {
    const subBtn = document.getElementById('subBtn');
    if (!subBtn) return;
    subBtn.addEventListener('click', () => {
        const subscribed = subBtn.classList.toggle('subscribed');
        subBtn.textContent = subscribed ? '구독 중' : '구독';
        subBtn.setAttribute('aria-pressed', subscribed ? 'true' : 'false');
    });
}

// ── Auth ───────────────────────────────────────────────────────
const authBtn = document.getElementById('auth-btn');
let currentUser = null;

async function fetchMe() {
    const res = await fetch('/me');
    return res.ok ? res.json() : null;
}

async function loadAuthState() {
    let me = await fetchMe();
    // access 만료(401)면 refresh로 한 번 더 시도. refresh도 만료면 비로그인.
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
if (CH_ID) {
    enterChannelMode(CH_ID);
} else {
    loadMore();
}
