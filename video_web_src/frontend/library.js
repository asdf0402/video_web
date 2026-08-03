const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// 인증 재시도는 공용 authRetryFetch(authfetch.js) 사용 — initLibrary처럼 동시에 나가는
// 요청들이 401을 함께 받아도 /refresh는 한 번만 나간다(single-flight).

// ── Bottom nav routing (setting.js 패턴) ───────────────────────────
document.getElementById('nav_under')?.addEventListener('click', e => {
    const btn = e.target.closest('[data-route]');
    if (btn) location.href = btn.dataset.route;
});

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

const loginNeeded = document.getElementById('login-needed');
const historySection = document.getElementById('history-section');
const playlistsSection = document.getElementById('playlists-section');
const historyList = document.getElementById('history-list');
const playlistList = document.getElementById('playlist-list');

// 섹션은 기본 한 줄만 보여준다. 담긴 항목이 한 줄을 넘을 때만 「모두 보기」를 띄운다.
// (전체 목록 페이지가 아직 없어 이동 대신 제자리에서 펼친다.)
const ROW_SIZE = 5;

function updateSectionChrome(gridId, count, countElId) {
    const grid = document.getElementById(gridId);
    const btn = document.querySelector(`.see-all[data-target="${gridId}"]`);
    document.getElementById(countElId).textContent = count > 0 ? `${count.toLocaleString()}개` : '';
    const overflows = grid.children.length > ROW_SIZE;
    btn.hidden = !overflows;
    if (!overflows) grid.classList.remove('collapsed');
    else if (!grid.classList.contains('collapsed') && btn.textContent === '모두 보기') {
        grid.classList.add('collapsed');
    }
}

document.querySelector('.library-main').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-action="toggle-all"]');
    if (!btn) return;
    const grid = document.getElementById(btn.dataset.target);
    const collapsed = grid.classList.toggle('collapsed');
    btn.textContent = collapsed ? '모두 보기' : '접기';
});

// ── 시청 기록 ──────────────────────────────────────────────────────
// 배지 대신 이어보기 진행바를 얹고, 메타는 «본 지점 / 전체 길이 · 시점» 형식으로 쓴다.
function historyCard(item) {
    const pct = item.duration_sec > 0
        ? Math.min(100, Math.round((item.position_sec / item.duration_sec) * 100))
        : 0;
    const thumb = item.thumbnail_url ? `<img src="${esc(item.thumbnail_url)}" alt="" loading="lazy">` : '';
    const progress = pct > 0 ? `<div class="lib-progress"><span style="width:${pct}%"></span></div>` : '';
    const meta = [
        `${formatDuration(item.position_sec)} / ${formatDuration(item.duration_sec)}`,
        formatRelativeTime(item.watched_at),
    ].filter(Boolean).join(' · ');
    return `
    <a class="lib-card" href="/video/${encodeURIComponent(item.id)}">
        <div class="lib-thumb">${thumb}${progress}</div>
        <span class="lib-title">${esc(item.title)}</span>
        <span class="lib-meta">${esc(meta)}</span>
    </a>`;
}

function renderHistory(items) {
    historySection.hidden = false;
    historyList.innerHTML = items.map(historyCard).join('');
    document.getElementById('history-empty').hidden = items.length > 0;
    updateSectionChrome('history-list', items.length, 'history-count');
}

// ── 내 재생목록 ────────────────────────────────────────────────────
// PlaylistOut에 대표 썸네일이 없어 썸네일 자리는 회색 면으로 두고 개수만 얹는다.
function playlistCard(p) {
    return `
    <a class="lib-card pl-card" href="/playlist/${encodeURIComponent(p.id)}" data-playlist-id="${esc(p.id)}">
        <div class="lib-thumb">
            <div class="pl-count-overlay">영상 ${esc(p.video_count)}개</div>
            <button class="pl-delete" type="button" data-action="delete" aria-label="재생목록 삭제">삭제</button>
        </div>
        <span class="lib-title">${esc(p.name)}</span>
        <span class="lib-meta">${p.is_public ? '공개' : '비공개'}</span>
    </a>`;
}

const NEW_PLAYLIST_TILE = `
    <button class="pl-new-tile" type="button" data-action="focus-create">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14"/><path d="M5 12h14"/></svg>
        <span>새 재생목록</span>
    </button>`;

function renderPlaylists(playlists) {
    playlistsSection.hidden = false;
    // 마지막 칸은 항상 «새 재생목록» 점선 타일.
    playlistList.innerHTML = playlists.map(playlistCard).join('') + NEW_PLAYLIST_TILE;
    updateSectionChrome('playlist-list', playlists.length, 'playlist-count');
}

function countPlaylistCards() {
    // 마지막 «새 재생목록» 타일은 개수에서 뺀다.
    return playlistList.querySelectorAll('.pl-card').length;
}

playlistList.addEventListener('click', async (e) => {
    // 점선 타일 → 인라인 생성 폼으로 포커스를 옮긴다(별도 모달 없이).
    if (e.target.closest('[data-action="focus-create"]')) {
        plNewName.focus();
        return;
    }
    // 카드 안 '삭제' 버튼(위임) — 링크 이동을 막고 확인 후 삭제.
    const btn = e.target.closest('[data-action="delete"]');
    if (!btn) return;
    e.preventDefault();
    if (!window.confirm('재생목록을 삭제할까요? 담긴 영상 자체는 삭제되지 않습니다.')) return;
    const card = btn.closest('.pl-card');
    btn.disabled = true;
    try {
        // 세션 만료로 401이면 조용히 실패하는 대신 로그인 페이지로 보낸다(다른 인증 액션과 동일).
        const res = await authRetryFetch(
            `/playlist/${encodeURIComponent(card.dataset.playlistId)}`,
            { method: 'DELETE' },
            { redirectOn401: true },
        );
        if (res.ok || res.status === 204) {
            card.remove();
            updateSectionChrome('playlist-list', countPlaylistCards(), 'playlist-count');
        }
    } finally {
        btn.disabled = false;
    }
});

// 인라인 생성
const plNewName = document.getElementById('pl-new-name');
const plCreateBtn = document.getElementById('pl-create-btn');

plCreateBtn.addEventListener('click', async () => {
    const name = plNewName.value.trim();
    if (!name) return;
    plCreateBtn.disabled = true;
    try {
        const res = await authRetryFetch('/playlist', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name }),
        }, { redirectOn401: true });
        if (!res.ok) return;
        const p = await res.json();
        playlistList.insertAdjacentHTML('afterbegin', playlistCard(p));
        updateSectionChrome('playlist-list', countPlaylistCards(), 'playlist-count');
        plNewName.value = '';
    } finally {
        plCreateBtn.disabled = false;
    }
});

plNewName.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') plCreateBtn.click();
});

// ── Boot ───────────────────────────────────────────────────────────
async function initLibrary() {
    const [historyRes, playlistsRes] = await Promise.all([
        authRetryFetch('/history'),
        authRetryFetch('/playlists'),
    ]);
    if (historyRes.status === 401 || playlistsRes.status === 401) {
        loginNeeded.hidden = false;
        return;
    }
    if (historyRes.ok) renderHistory((await historyRes.json()).history || []);
    if (playlistsRes.ok) renderPlaylists((await playlistsRes.json()).playlists || []);
}

initLibrary().catch(console.error);
