const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// 401이면 /refresh 후 한 번 재시도한다(파일별 관례).
async function authRetryFetch(url, opts) {
    let res = await fetch(url, opts);
    if (res.status === 401) {
        const r = await fetch('/refresh', { method: 'POST' });
        if (r.ok) res = await fetch(url, opts);
    }
    return res;
}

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

const loginNeeded = document.getElementById('login-needed');
const historySection = document.getElementById('history-section');
const playlistsSection = document.getElementById('playlists-section');
const historyList = document.getElementById('history-list');
const playlistList = document.getElementById('playlist-list');

// ── 시청 기록 ──────────────────────────────────────────────────────
function historyRow(item) {
    const pct = item.duration_sec > 0
        ? Math.min(100, Math.round((item.position_sec / item.duration_sec) * 100))
        : 0;
    const thumb = item.thumbnail_url
        ? `<img src="${esc(item.thumbnail_url)}" alt="">`
        : '';
    const progress = pct > 0
        ? `<div class="history-progress"><span style="width:${pct}%"></span></div>`
        : '';
    const sub = [esc(item.channel_name), esc(formatRelativeTime(item.watched_at))]
        .filter(Boolean)
        .join(' · ');
    return `
    <a class="history-row" href="/video/${encodeURIComponent(item.id)}">
        <div class="history-thumb">${thumb}${progress}</div>
        <div class="history-info">
            <span class="history-title">${esc(item.title)}</span>
            <span class="history-sub">${sub}</span>
        </div>
    </a>`;
}

function renderHistory(items) {
    historySection.hidden = false;
    historyList.innerHTML = items.map(historyRow).join('');
    document.getElementById('history-empty').hidden = items.length > 0;
}

// ── 내 재생목록 ────────────────────────────────────────────────────
function playlistCard(p) {
    return `
    <a class="pl-card" href="/playlist/${encodeURIComponent(p.id)}" data-playlist-id="${esc(p.id)}">
        <div class="pl-name">${esc(p.name)}</div>
        <div class="pl-meta">${p.is_public ? '공개' : '비공개'} · 영상 ${esc(p.video_count)}개</div>
        <button class="pl-delete" type="button" data-action="delete" aria-label="재생목록 삭제">삭제</button>
    </a>`;
}

function renderPlaylists(playlists) {
    playlistsSection.hidden = false;
    playlistList.innerHTML = playlists.map(playlistCard).join('');
    document.getElementById('playlist-empty').hidden = playlists.length > 0;
}

// 카드 안 '삭제' 버튼(위임) — 링크 이동을 막고 확인 후 삭제.
playlistList.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-action="delete"]');
    if (!btn) return;
    e.preventDefault();
    if (!window.confirm('재생목록을 삭제할까요? 담긴 영상 자체는 삭제되지 않습니다.')) return;
    const card = btn.closest('.pl-card');
    btn.disabled = true;
    try {
        const res = await authRetryFetch(
            `/playlist/${encodeURIComponent(card.dataset.playlistId)}`,
            { method: 'DELETE' },
        );
        if (res.ok || res.status === 204) {
            card.remove();
            document.getElementById('playlist-empty').hidden = playlistList.children.length > 0;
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
        });
        if (!res.ok) return;
        const p = await res.json();
        document.getElementById('playlist-empty').hidden = true;
        playlistList.insertAdjacentHTML('afterbegin', playlistCard(p));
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
