// XSS guard — never interpolate untrusted text into innerHTML without this.
const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// Owner gate — until real auth, ?owner=1 unlocks the manage tab.
const IS_OWNER = new URLSearchParams(location.search).get('owner') === '1';

// ── Mock data ───────────────────────────────────────────────────
const DURATIONS = ['4:21','7:05','12:38','2:54','18:02','9:17','6:44','3:58'];
const AGOS = ['2일 전','1주 전','3주 전','1개월 전','2개월 전'];
const BG_COLORS = ['#e8e8e8','#e4ecf0','#ece8e4','#e4ece8','#ece4ec','#eceae4'];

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

// ── Templates ───────────────────────────────────────────────────
const bgFor  = id => BG_COLORS[id % BG_COLORS.length];
const durFor = id => DURATIONS[id % DURATIONS.length];
const agoFor = id => AGOS[id % AGOS.length];

function videoCard(v) {
    return `
    <div class="video-card" data-route="player" data-id="${esc(v.id)}">
        <div class="thumb-box" style="background:${bgFor(v.id)}">
            <div class="thumb-duration">${esc(durFor(v.id))}</div>
        </div>
        <div class="card-info">
            <div class="card-title">${esc(v.title)}</div>
            <div class="card-meta">조회수 ${v.views.toLocaleString()}회 · ${esc(agoFor(v.id))}</div>
        </div>
    </div>`;
}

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

// ── Mount data ─────────────────────────────────────────────────
document.getElementById('grid-latest').innerHTML    = genVideos(12, 0).map(videoCard).join('');
document.getElementById('grid-popular').innerHTML   = genVideos(12, 12).map(videoCard).join('');
document.getElementById('latest-grid-full').innerHTML  = genVideos(24, 0).map(videoCard).join('');
document.getElementById('popular-grid-full').innerHTML = genVideos(24, 12).map(videoCard).join('');
document.getElementById('board-list').innerHTML     = POSTS.map(boardItem).join('');
document.getElementById('playlist-grid').innerHTML  = PLAYLISTS.map(playlistCard).join('');

if (IS_OWNER) {
    document.getElementById('tab-manage').innerHTML = renderManagePanel();
} else {
    document.getElementById('tabbtn-manage')?.remove();
    document.getElementById('tab-manage')?.remove();
}

// ── Tabs (ARIA + arrow-key nav) ────────────────────────────────
const tabs   = Array.from(document.querySelectorAll('.tab-btn'));
const panels = Array.from(document.querySelectorAll('.tab-panel'));

function activateTab(name, focus = false) {
    tabs.forEach(b => {
        const active = b.dataset.tab === name;
        b.classList.toggle('active', active);
        b.setAttribute('aria-selected', active ? 'true' : 'false');
        b.tabIndex = active ? 0 : -1;
        if (active && focus) b.focus();
    });
    panels.forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
}

tabs.forEach(btn => {
    btn.addEventListener('click', () => activateTab(btn.dataset.tab));
    btn.addEventListener('keydown', e => {
        const i = tabs.indexOf(btn);
        if (e.key === 'ArrowRight') { e.preventDefault(); activateTab(tabs[(i + 1) % tabs.length].dataset.tab, true); }
        if (e.key === 'ArrowLeft')  { e.preventDefault(); activateTab(tabs[(i - 1 + tabs.length) % tabs.length].dataset.tab, true); }
    });
});

// ── Subscribe toggle ───────────────────────────────────────────
const subBtn = document.getElementById('subBtn');
subBtn.addEventListener('click', () => {
    const subscribed = subBtn.classList.toggle('subscribed');
    subBtn.textContent = subscribed ? '구독 중' : '구독';
    subBtn.setAttribute('aria-pressed', subscribed ? 'true' : 'false');
});

// ── Section expand/collapse ────────────────────────────────────
document.querySelectorAll('.expand-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const hscroll = document.getElementById(btn.dataset.hscroll);
        const grid    = document.getElementById(btn.dataset.grid);
        const willExpand = grid.hidden;

        grid.hidden = !willExpand;
        grid.style.display = willExpand ? 'grid' : '';
        hscroll.style.display = willExpand ? 'none' : 'flex';
        btn.classList.toggle('expanded', willExpand);
        btn.setAttribute('aria-expanded', willExpand ? 'true' : 'false');

        // Base scroll mode on whether *any* section is currently expanded.
        const anyExpanded = document.querySelectorAll('.expand-btn.expanded').length > 0;
        document.body.classList.toggle('expanded-view', anyExpanded);
        document.documentElement.style.overflow = anyExpanded ? 'auto' : '';
        document.documentElement.style.height   = anyExpanded ? 'auto' : '';
    });
});

// ── Click delegation: data-route navigation ────────────────────
const ROUTES = {
    player:   id => 'player.html' + (id != null ? `?v=${encodeURIComponent(id)}` : ''),
    index:    ()  => 'index.html',
    upload:   ()  => 'upload.html',
    playlist: id => 'index.html' + (id != null ? `?playlist=${encodeURIComponent(id)}` : ''),
};

document.addEventListener('click', e => {
    const target = e.target.closest('[data-route]');
    if (!target) return;
    const fn = ROUTES[target.dataset.route];
    if (fn) location.href = fn(target.dataset.id);
});

// ── Search submit ──────────────────────────────────────────────
document.getElementById('search-bar').addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    const q = e.target.value.trim();
    if (q) location.href = `index.html?q=${encodeURIComponent(q)}`;
});
