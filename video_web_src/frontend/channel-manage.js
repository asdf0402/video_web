/* channel-manage.js — 채널 관리 화면(소유자 전용).
 *
 * 이 페이지에 닿았다는 것 자체가 서버가 소유권을 확인했다는 뜻이다
 * (GET /channel/{id}/manage 가 아니면 리다이렉트한다). 프런트는 인가를 다시 판단하지
 * 않고, 각 변경 요청은 기존 라우트가 개별적으로 다시 소유자 검사를 한다.
 */
const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// /channel/{id}/manage → id
const CH_ID = decodeURIComponent(window.location.pathname.split('/')[2] ?? '');

function showToast(msg) {
    const t = document.createElement('div');
    t.className = 'toast';
    t.textContent = msg;
    document.body.appendChild(t);
    requestAnimationFrame(() => t.classList.add('visible'));
    setTimeout(() => { t.classList.remove('visible'); setTimeout(() => t.remove(), 300); }, 3000);
}

// 상태 배지 색은 브랜드로 흡수하지 않는다(처리 중/실패는 상태색).
const STATUS_BADGES = {
    processing: '<span class="manage-status processing">처리 중</span>',
    failed: '<span class="manage-status failed">변환 실패</span>',
};

// 좋아요·댓글 수는 ChannelVideoOut에 없고, 처리 중·실패 영상은 조회수도 의미가 없다.
// 값이 없는 자리는 «—»로 비워 둔다(있는 척하지 않는다).
const NO_VALUE = '—';

function manageRow(v) {
    const date = v.uploaded_at ? new Date(v.uploaded_at).toLocaleDateString('ko-KR') : '';
    const badge = STATUS_BADGES[v.status] || '';
    const ready = v.status === 'ready';
    const views = ready ? (v.views || 0).toLocaleString() : NO_VALUE;
    // 썸네일은 <img>로 넣는다. background-image로 넣으면 URL이 CSS 문맥에 들어가
    // esc()(HTML 이스케이프)만으로는 url("…") 밖으로 빠져나가는 주입을 막지 못한다.
    const thumb = v.thumbnail_url
        ? `<img src="${esc(v.thumbnail_url)}" alt="" loading="lazy">`
        : '';
    return `
    <div class="manage-video-row">
        <div class="manage-thumb">${thumb}</div>
        <div class="manage-video-info">
            <div class="manage-video-title">${esc(v.title)}${badge}</div>
            <div class="manage-video-meta">${esc(date)} 업로드</div>
        </div>
        <div class="manage-video-stats">
            <span>${esc(views)}<small>조회</small></span>
            <span>${NO_VALUE}<small>좋아요</small></span>
            <span>${NO_VALUE}<small>댓글</small></span>
        </div>
        <div class="manage-row-actions">
            <button class="manage-btn" type="button" data-action="edit" data-id="${esc(v.id)}">수정</button>
            <button class="manage-btn danger" type="button" data-action="delete" data-id="${esc(v.id)}">삭제</button>
        </div>
    </div>`;
}

// ── 채널 정보 수정 ──────────────────────────────────────────────
function setupChannelEdit(ch) {
    const nameInput = document.getElementById('ch-edit-name');
    const descInput = document.getElementById('ch-edit-desc');
    const avatarInput = document.getElementById('ch-edit-avatar');
    const errorEl = document.getElementById('ch-edit-error');
    const submitBtn = document.getElementById('ch-edit-submit');

    // 사용자 입력을 innerHTML로 보간하지 않고 .value로 프리필한다.
    nameInput.value = ch.name || '';
    descInput.value = ch.description || '';

    submitBtn.addEventListener('click', async () => {
        errorEl.hidden = true;
        const name = nameInput.value.trim();
        if (!name) {
            errorEl.textContent = '채널 이름을 입력해주세요.';
            errorEl.hidden = false;
            return;
        }

        // 바뀐 필드만 PATCH로 보낸다.
        const form = new FormData();
        if (name !== ch.name) form.append('name', name);
        if (descInput.value !== ch.description) form.append('description', descInput.value);
        if (avatarInput.files[0]) form.append('avatar', avatarInput.files[0]);
        if ([...form.keys()].length === 0) {
            showToast('변경된 내용이 없습니다.');
            return;
        }

        submitBtn.disabled = true;
        try {
            const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}`, {
                method: 'PATCH',
                body: form,
            });
            if (res.status === 401) {
                location.href = '/login-page';
                return;
            }
            if (!res.ok) {
                let detail = `수정에 실패했습니다. (${res.status})`;
                try {
                    const data = await res.json();
                    if (typeof data.detail === 'string') detail = data.detail;
                } catch { /* JSON 아님 — 기본 메시지 유지 */ }
                errorEl.textContent = detail;
                errorEl.hidden = false;
                return;
            }
            const data = await res.json();
            // 상단 바 표기를 즉시 갱신하고, 이후 비교 기준(ch)도 맞춘다.
            ch.name = data.name;
            ch.description = data.description;
            document.getElementById('mg-channel-name').textContent = data.name;
            avatarInput.value = '';
            showToast('채널 정보가 수정되었습니다.');
        } catch (err) {
            console.error(err);
            errorEl.textContent = '서버에 연결할 수 없습니다.';
            errorEl.hidden = false;
        } finally {
            submitBtn.disabled = false;
        }
    });
}

// 수정 모달 프리필용 — 관리 목록의 영상 메타를 id로 찾는다(loadManageVideos가 채운다).
const MANAGE_VIDEOS = new Map();
let managePage = 1;

// reset=true: 첫 로드/수정 저장 후(1페이지부터 다시). false: '더 보기'로 다음 페이지 누적.
// 영상이 많은 채널도 뒷페이지 영상을 관리할 수 있도록 페이지네이션한다(백엔드 ?page= 재사용).
async function loadManageVideos(reset = true) {
    const container = document.getElementById('manage-video-list');
    const moreBtn = document.getElementById('manage-more');
    if (!container) return;
    if (reset) {
        managePage = 1;
        MANAGE_VIDEOS.clear();
        container.innerHTML = '';
    }
    const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}?page=${managePage}`, { headers: { Accept: 'application/json' } });
    if (!res.ok) {
        container.innerHTML = '<p class="mg-empty">영상 목록을 불러올 수 없습니다.</p>';
        if (moreBtn) moreBtn.hidden = true;
        return;
    }
    const data = await res.json();
    data.videos.forEach(v => MANAGE_VIDEOS.set(v.id, v));
    if (data.total === 0) {
        container.innerHTML = '<p class="mg-empty">아직 업로드한 영상이 없습니다.</p>';
    } else {
        container.insertAdjacentHTML('beforeend', data.videos.map(manageRow).join(''));
    }
    managePage++;
    if (moreBtn) moreBtn.hidden = MANAGE_VIDEOS.size >= data.total;
}

// ── 영상 정보 수정 모달 ─────────────────────────────────────────
function setupEditModal() {
    const modal = document.getElementById('edit-modal');
    const titleInput = document.getElementById('edit-video-title');
    const descInput = document.getElementById('edit-video-desc');
    const visibilityInput = document.getElementById('edit-video-visibility');
    const errorEl = document.getElementById('edit-error');
    const submitBtn = document.getElementById('edit-submit');
    let editingId = null;

    function openModal(video) {
        editingId = video.id;
        titleInput.value = video.title || '';
        descInput.value = video.description || '';
        visibilityInput.value = video.visibility || 'public';
        errorEl.hidden = true;
        modal.hidden = false;
    }
    function closeModal() { modal.hidden = true; }

    // 관리 목록의 '수정' 버튼(위임) → 프리필된 모달을 연다.
    document.getElementById('manage-video-list').addEventListener('click', e => {
        const btn = e.target.closest('[data-action="edit"]');
        if (!btn) return;
        const video = MANAGE_VIDEOS.get(btn.dataset.id);
        if (video) openModal(video);
    });

    modal.querySelector('[data-action="close-edit"]').addEventListener('click', closeModal);
    modal.addEventListener('click', e => { if (e.target === modal) closeModal(); });
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && !modal.hidden) closeModal();
    });

    submitBtn.addEventListener('click', async () => {
        const title = titleInput.value.trim();
        if (!title) {
            errorEl.textContent = '제목을 입력해주세요.';
            errorEl.hidden = false;
            return;
        }
        submitBtn.disabled = true;
        try {
            const res = await fetch(`/video/${encodeURIComponent(editingId)}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    title,
                    description: descInput.value,
                    visibility: visibilityInput.value,
                }),
            });
            if (res.status === 401) {
                location.href = '/login-page';
                return;
            }
            if (!res.ok) {
                let detail = `수정에 실패했습니다. (${res.status})`;
                try {
                    const data = await res.json();
                    if (data.detail) detail = typeof data.detail === 'string' ? data.detail : detail;
                } catch { /* JSON 아님 — 기본 메시지 유지 */ }
                errorEl.textContent = detail;
                errorEl.hidden = false;
                return;
            }
            showToast('수정되었습니다.');
            closeModal();
            loadManageVideos();
        } catch (err) {
            console.error(err);
            errorEl.textContent = '서버에 연결할 수 없습니다.';
            errorEl.hidden = false;
        } finally {
            submitBtn.disabled = false;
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

    document.querySelector('[data-action="open-upload"]').addEventListener('click', openModal);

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

// ── 영상 삭제 ───────────────────────────────────────────────────
function setupDelete() {
    document.getElementById('manage-video-list').addEventListener('click', async (e) => {
        const btn = e.target.closest('[data-action="delete"]');
        if (!btn) return;
        const video = MANAGE_VIDEOS.get(btn.dataset.id);
        if (!window.confirm(`«${video?.title ?? '이 영상'}»을(를) 삭제할까요? 되돌릴 수 없습니다.`)) return;
        btn.disabled = true;
        try {
            const res = await fetch(`/video/${encodeURIComponent(btn.dataset.id)}`, { method: 'DELETE' });
            if (res.status === 401) { location.href = '/login-page'; return; }
            if (!res.ok && res.status !== 204) {
                showToast('삭제에 실패했습니다.');
                return;
            }
            showToast('삭제되었습니다.');
            loadManageVideos();
        } catch (err) {
            console.error(err);
            showToast('서버에 연결할 수 없습니다.');
        } finally {
            btn.disabled = false;
        }
    });
}

// ── Boot ───────────────────────────────────────────────────────
async function initManage() {
    document.getElementById('back-link').href = `/channel/${encodeURIComponent(CH_ID)}`;

    let ch;
    try {
        const res = await fetch(`/channel/${encodeURIComponent(CH_ID)}?page=1`, { headers: { Accept: 'application/json' } });
        if (!res.ok) throw new Error();
        ch = await res.json();
    } catch {
        showToast('채널 정보를 불러올 수 없습니다.');
        return;
    }

    document.getElementById('mg-channel-name').textContent = ch.name || '';
    document.getElementById('stat-views').textContent = (ch.total_views ?? 0).toLocaleString();
    document.getElementById('stat-subs').textContent = (ch.subscribe_num ?? 0).toLocaleString();
    document.getElementById('stat-videos').textContent = (ch.video_count ?? 0).toLocaleString();
    // 증감 지표는 서버에 기간별 집계가 없어 «변화 없음»으로 둔다.

    setupChannelEdit(ch);
    setupEditModal();
    setupUpload();
    setupDelete();
    loadManageVideos();
    document.getElementById('manage-more').addEventListener('click', () => {
        loadManageVideos(false).catch(console.error);
    });
}

if (!CH_ID) {
    location.href = '/';
} else {
    initManage().catch(console.error);
}
