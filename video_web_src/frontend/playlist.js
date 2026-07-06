const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// URL 경로(/playlist/{id})에서 재생목록 id를 읽어 같은 경로를 JSON으로 fetch한다(채널 페이지 패턴).
const PL_ID = decodeURIComponent(location.pathname.split('/')[2] ?? '');

// 401이면 /refresh 후 한 번 재시도한다(파일별 관례).
async function authRetryFetch(url, opts) {
    let res = await fetch(url, opts);
    if (res.status === 401) {
        const r = await fetch('/refresh', { method: 'POST' });
        if (r.ok) res = await fetch(url, opts);
    }
    return res;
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

const grid = document.querySelector('#video-grid');
const emptyEl = document.querySelector('#playlist-empty');
const deleteBtn = document.querySelector('#playlist-delete');

function createCard(video, isOwner) {
    const card = document.createElement('a');
    card.className = 'video-card';
    card.href = `/video/${encodeURIComponent(video.id)}`;
    card.target = '_blank';
    card.rel = 'noopener';
    const thumb = video.thumbnail_url
        ? `<img src="${esc(video.thumbnail_url)}" alt="${esc(video.title)}">`
        : `<div class="thumbnail-placeholder" aria-hidden="true"></div>`;
    const avatar = video.channel_avatar
        ? `<img class="card-avatar" src="${esc(video.channel_avatar)}" alt="${esc(video.channel_name)}">`
        : `<div class="card-avatar card-avatar-placeholder" aria-hidden="true"></div>`;
    const sub = [formatViews(video.views), formatRelativeTime(video.uploaded_at)]
        .filter(Boolean)
        .join(' · ');
    const remove = isOwner
        ? `<button class="card-remove" type="button" data-action="remove" data-id="${esc(video.id)}">제거</button>`
        : '';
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
            ${remove}
        </div>
    `;
    return card;
}

function renderMeta(data) {
    document.title = `${data.name} - video_web`;
    document.querySelector('#playlist-name').textContent = data.name;
    document.querySelector('#playlist-meta').textContent =
        `${data.is_public ? '공개' : '비공개'} · ${data.video_count}개 영상`;
    deleteBtn.hidden = !data.is_owner;
}

async function loadPlaylist() {
    if (!PL_ID) {
        location.href = '/';
        return;
    }
    const res = await authRetryFetch(`/playlist/${encodeURIComponent(PL_ID)}`, {
        headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
        document.querySelector('#playlist-name').textContent =
            res.status === 404 ? '재생목록을 찾을 수 없습니다.' : '재생목록을 불러오지 못했습니다.';
        return;
    }
    const data = await res.json();
    renderMeta(data);
    grid.innerHTML = '';
    data.videos.forEach(v => grid.appendChild(createCard(v, data.is_owner)));
    emptyEl.hidden = data.videos.length > 0;
}

// 소유자용: 카드의 '제거' 버튼(위임) → DELETE /playlist/{id}/video/{vid} 후 카드만 걷어낸다.
grid.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-action="remove"]');
    if (!btn) return;
    e.preventDefault();
    btn.disabled = true;
    try {
        const res = await authRetryFetch(
            `/playlist/${encodeURIComponent(PL_ID)}/video/${encodeURIComponent(btn.dataset.id)}`,
            { method: 'DELETE' },
        );
        if (!res.ok) return;
        const data = await res.json();
        btn.closest('.video-card')?.remove();
        document.querySelector('#playlist-meta').textContent =
            document.querySelector('#playlist-meta').textContent
                .replace(/\d+개 영상/, `${data.video_count}개 영상`);
        emptyEl.hidden = grid.children.length > 0;
    } finally {
        btn.disabled = false;
    }
});

deleteBtn.addEventListener('click', async () => {
    if (!window.confirm('재생목록을 삭제할까요? 담긴 영상 자체는 삭제되지 않습니다.')) return;
    const res = await authRetryFetch(`/playlist/${encodeURIComponent(PL_ID)}`, { method: 'DELETE' });
    if (res.ok || res.status === 204) location.href = '/library';
});

loadPlaylist().catch(console.error);
