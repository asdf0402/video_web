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
    <div class="playlist-card" data-route="playlist" data-id="${esc(p.id)}">
        <div class="playlist-thumb">
            <div class="playlist-count-badge">${esc(p.count)}<small>개</small></div>
        </div>
        <div class="playlist-info">
            <div class="playlist-name">${esc(p.title)}</div>
            <div class="playlist-meta">최근 업데이트 ${esc(p.update)}</div>
        </div>
    </div>`;
}

const STATUS_BADGES = {
    processing: '<span class="manage-status processing">처리 중</span>',
    failed: '<span class="manage-status failed">변환 실패</span>',
};

function manageRow(v) {
    const date = v.uploaded_at
        ? new Date(v.uploaded_at).toLocaleDateString('ko-KR')
        : '';
    const badge = STATUS_BADGES[v.status] || '';
    return `
    <div class="manage-video-row">
        <div class="manage-thumb"></div>
        <div class="manage-video-info">
            <div class="manage-video-title">${esc(v.title)}${badge}</div>
            <div class="manage-video-meta">${esc(date)} 업로드</div>
        </div>
        <div class="manage-video-stats">
            <span>${(v.views || 0).toLocaleString()}<small>조회수</small></span>
        </div>
        <button class="manage-btn" type="button" data-action="edit" data-id="${esc(v.id)}">수정</button>
    </div>`;
}

function renderManagePanel() {
    return `
        <div class="manage-section-bar">
            <h2 class="manage-section-title">영상 관리</h2>
            <button class="manage-btn primary" type="button" data-route="upload">+ 업로드</button>
        </div>
        <div class="manage-video-list"></div>`;
}

async function loadManageVideos() {
    const container = document.querySelector('.manage-video-list');
    if (!container) return;
    const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}?page=1`, { headers: { Accept: 'application/json' } });
    if (!res.ok) {
        container.innerHTML = '<p style="padding:1rem;color:#888">영상 목록을 불러올 수 없습니다.</p>';
        return;
    }
    const data = await res.json();
    container.innerHTML = data.videos.length
        ? data.videos.map(manageRow).join('')
        : '<p style="padding:1rem;color:#888">업로드된 영상이 없습니다.</p>';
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
        avatarEl.style.cssText = `background-image:url("${ch.avatar_url}");background-size:cover;background-position:center`;
        avatarEl.textContent = '';
    } else {
        avatarEl.textContent = (ch.name?.[0] ?? '?').toUpperCase();
    }
    document.getElementById('channel-name').textContent = ch.name;
    document.getElementById('channel-subs').textContent = `구독자 ${(ch.subscribe_num ?? 0).toLocaleString()}명`;
    document.getElementById('channel-count').textContent = `영상 ${ch.video_count}개`;
    document.getElementById('channel-desc').textContent = ch.description;

    document.getElementById('about-desc').textContent = ch.description;
    document.getElementById('about-subs').textContent = '';
    document.getElementById('about-views').textContent = '';
    document.getElementById('about-since').textContent = ch.created_at
        ? new Date(ch.created_at).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' })
        : '';
    const linkEl = document.getElementById('about-link');
    if (linkEl) linkEl.hidden = true;

    document.getElementById('playlist-grid').innerHTML =
        '<p style="padding:1rem;color:#888">플레이리스트가 없습니다.</p>';
    document.getElementById('board-list').innerHTML =
        '<p style="padding:1rem;color:#888">게시물이 없습니다.</p>';

    if (IS_OWNER) {
        document.getElementById('tab-manage').innerHTML = renderManagePanel();
        setupUpload();
        loadManageVideos();
    } else {
        document.getElementById('tabbtn-manage')?.remove();
        document.getElementById('tab-manage')?.remove();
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

// ── Upload ─────────────────────────────────────────────────────
function setupUpload() {
    const modal = document.getElementById('upload-modal');
    const dropZone = document.getElementById('drop-zone');
    const videoInput = document.getElementById('video-file');
    const fileInfo = document.getElementById('file-info');
    const thumbInput = document.getElementById('thumb-file');
    const thumbPreview = document.getElementById('thumb-preview');
    const titleInput = document.getElementById('up-title');
    const descInput = document.getElementById('up-desc');
    const visibilityInput = document.getElementById('up-visibility');
    const errorEl = document.getElementById('upload-error');
    const submitBtn = document.getElementById('upload-submit');
    const progressEl = document.getElementById('upload-progress');
    const progressFill = document.getElementById('upload-progress-fill');
    const progressPct = document.getElementById('upload-progress-pct');

    function showError(msg) {
        errorEl.textContent = msg;
        errorEl.hidden = false;
    }
    function clearError() { errorEl.hidden = true; }

    function formatSize(bytes) {
        if (bytes >= 1024 * 1024 * 1024) return (bytes / 1024 / 1024 / 1024).toFixed(1) + ' GB';
        if (bytes >= 1024 * 1024) return (bytes / 1024 / 1024).toFixed(1) + ' MB';
        return Math.max(1, Math.round(bytes / 1024)) + ' KB';
    }

    function showFile(file) {
        if (!file) return;
        fileInfo.innerHTML = `${esc(file.name)}<small>${esc(formatSize(file.size))}</small>`;
        fileInfo.hidden = false;
    }

    function openModal() {
        clearError();
        modal.hidden = false;
    }
    function closeModal() {
        modal.hidden = true;
    }

    document.getElementById('tab-manage')?.addEventListener('click', e => {
        if (e.target.closest('[data-route="upload"]')) openModal();
    });

    modal.querySelector('[data-action="close-upload"]').addEventListener('click', closeModal);
    modal.addEventListener('click', e => { if (e.target === modal) closeModal(); });
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && !modal.hidden) closeModal();
    });

    dropZone.addEventListener('click', () => videoInput.click());
    dropZone.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); videoInput.click(); }
    });
    videoInput.addEventListener('change', () => showFile(videoInput.files[0]));

    dropZone.addEventListener('dragover', e => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });
    dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
    dropZone.addEventListener('drop', e => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        if (file && file.type.startsWith('video/')) {
            videoInput.files = e.dataTransfer.files;
            showFile(file);
        }
    });

    thumbInput.addEventListener('change', () => {
        const file = thumbInput.files[0];
        if (file) {
            thumbPreview.src = URL.createObjectURL(file);
            thumbPreview.hidden = false;
        } else {
            thumbPreview.hidden = true;
        }
    });

    submitBtn.addEventListener('click', () => {
        clearError();
        const videoFile = videoInput.files[0];
        const title = titleInput.value.trim();

        if (!videoFile) { showError('동영상 파일을 선택해주세요.'); return; }
        if (!title) { showError('제목을 입력해주세요.'); return; }

        const form = new FormData();
        form.append('file', videoFile);
        form.append('title', title);
        form.append('description', descInput.value.trim());
        form.append('visibility', visibilityInput.value);
        form.append('channel', CH_ID ?? '');
        if (thumbInput.files[0]) form.append('thumbnail', thumbInput.files[0]);

        submitBtn.disabled = true;
        submitBtn.textContent = '업로드 중...';
        progressEl.hidden = false;
        progressFill.style.width = '0%';
        progressPct.textContent = '0%';

        const xhr = new XMLHttpRequest();
        xhr.open('POST', '/channel/upload');

        xhr.upload.addEventListener('progress', e => {
            if (!e.lengthComputable) return;
            const pct = Math.round((e.loaded / e.total) * 100);
            progressFill.style.width = pct + '%';
            progressPct.textContent = pct + '%';
        });

        function restoreButton() {
            submitBtn.disabled = false;
            submitBtn.textContent = '업로드';
            progressEl.hidden = true;
        }

        xhr.addEventListener('load', () => {
            if (xhr.status >= 200 && xhr.status < 300) {
                showToast('업로드 접수됨, 처리 중입니다.');
                closeModal();
                setTimeout(() => location.reload(), 800);
            } else {
                let detail = `업로드에 실패했습니다. (${xhr.status})`;
                try {
                    const data = JSON.parse(xhr.responseText);
                    if (data.detail) detail = data.detail;
                } catch { /* 본문이 JSON이 아니면 기본 메시지 유지 */ }
                showError(detail);
                restoreButton();
            }
        });

        xhr.addEventListener('error', () => {
            showError('서버에 연결할 수 없습니다.');
            restoreButton();
        });

        xhr.send(form);
    });
}

// ── Boot ───────────────────────────────────────────────────────
if (!CH_ID) {
    location.href = '/';
} else {
    initChannel();
}
