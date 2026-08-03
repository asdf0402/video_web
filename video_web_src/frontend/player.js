// 설정 페이지(vw_settings)의 재생 설정 — 기본 화질·재생 속도를 여기서 소비한다.
let vwSettings = {};
try {
    vwSettings = JSON.parse(localStorage.getItem('vw_settings') || '{}');
} catch {
    vwSettings = {};
}

const video = document.getElementById('player-video');
const screen = document.querySelector('.screen');
const btnPlay = document.getElementById('btn-play');
const btnMute = document.getElementById('btn-mute');
const btnFullscreen = document.getElementById('btn-fullscreen');
const volumeSlider = document.getElementById('volume-slider');
const progressFill = document.querySelector('.progress-fill');
const progressThumb = document.querySelector('.progress-thumb');
const progressWrap = document.querySelector('.progress-wrap');
// 클릭 위치 → 재생 위치 환산은 «트랙» 기준이어야 한다. 예전엔 좌우 12px 패딩까지 포함한
// 요소 폭으로 나눠서 채움 길이와 실제 탐색 지점이 어긋났다.
const progressTrack = document.querySelector('.progress-track');
const timeCurrent = document.getElementById('time-current');
const timeTotal = document.getElementById('time-total');
const commentInput = document.querySelector('.comment-input input');

let lastVolume = 1;

const iconPlay = `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>`;
const iconPause = `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>`;

function formatTime(sec) {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
}

function updateProgress() {
    if (!video.duration) return;
    const pct = (video.currentTime / video.duration) * 100;
    progressFill.style.width = pct + '%';
    progressThumb.style.left = pct + '%';   // 썸 위치 = 채움 비율
    timeCurrent.textContent = formatTime(video.currentTime);
}

// 저장된 재생 속도("1.25×" 형식). load()가 playbackRate를 리셋할 수 있어
// loadedmetadata마다 다시 적용한다 — 화질 전환·URL 갱신도 함께 커버된다.
const preferredRate = parseFloat(vwSettings.speed);
if (Number.isFinite(preferredRate) && preferredRate > 0) {
    video.defaultPlaybackRate = preferredRate;
}

video.addEventListener('loadedmetadata', () => {
    timeTotal.textContent = formatTime(video.duration);
    if (Number.isFinite(preferredRate) && preferredRate > 0) {
        video.playbackRate = preferredRate;
    }
});

video.addEventListener('timeupdate', updateProgress);

video.addEventListener('play', () => {
    btnPlay.innerHTML = iconPause;
    screen.classList.remove('paused');
});

video.addEventListener('pause', () => {
    btnPlay.innerHTML = iconPlay;
    screen.classList.add('paused');
});

video.addEventListener('ended', () => {
    // vw_settings.autoplay(다음 영상 자동 재생): 다음 영상 개념이 아직 없어 미적용.
    btnPlay.innerHTML = iconPlay;
    screen.classList.add('paused');
});

btnPlay.addEventListener('click', () => {
    video.paused ? video.play() : video.pause();
});

screen.addEventListener('click', (e) => {
    if (e.target.closest('.progress-wrap') || e.target.closest('.controls-row')) return;
    video.paused ? video.play() : video.pause();
});

btnMute.addEventListener('click', () => {
    if (video.muted) {
        video.muted = false;
        video.volume = lastVolume;
        volumeSlider.value = lastVolume;
    } else {
        lastVolume = video.volume || 1;
        video.muted = true;
        volumeSlider.value = 0;
    }
    btnMute.querySelector('.icon-vol-on').style.display = video.muted ? 'none' : '';
    btnMute.querySelector('.icon-vol-off').style.display = video.muted ? '' : 'none';
});

volumeSlider.addEventListener('input', () => {
    video.volume = volumeSlider.value;
    video.muted = volumeSlider.value == 0;
    btnMute.querySelector('.icon-vol-on').style.display = video.muted ? 'none' : '';
    btnMute.querySelector('.icon-vol-off').style.display = video.muted ? '' : 'none';
});

let isScrubbing = false;

function seekFromEvent(e) {
    if (!video.duration) return;
    const rect = progressTrack.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    video.currentTime = ratio * video.duration;
}

progressWrap.addEventListener('mousedown', (e) => {
    isScrubbing = true;
    seekFromEvent(e);
});

document.addEventListener('mousemove', (e) => {
    if (isScrubbing) seekFromEvent(e);
});

document.addEventListener('mouseup', () => {
    isScrubbing = false;
});

btnFullscreen.addEventListener('click', () => {
    if (!document.fullscreenElement) {
        screen.requestFullscreen();
    } else {
        document.exitFullscreen();
    }
});

document.addEventListener('fullscreenchange', () => {
    const isFs = !!document.fullscreenElement;
    btnFullscreen.querySelector('.icon-fs-enter').style.display = isFs ? 'none' : '';
    btnFullscreen.querySelector('.icon-fs-exit').style.display = isFs ? '' : 'none';
});

commentInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
        console.log(commentInput.value);
        commentInput.value = '';
    }
});

screen.classList.add('paused');

// === 영상 로드 / 메타데이터 / 화질 전환 ===
const btnQuality = document.getElementById('btn-quality');
const qualityLabel = document.getElementById('quality-label');
const qualityMenu = document.getElementById('quality-menu');

// presigned URL 만료(403) 시 새 URL로 재개하기 위한 현재 재생 상태.
let currentVideoId = null;
let currentResolution = null;
let isRefreshing = false;
let lastRefreshAt = 0;

function switchQuality(url, resolution) {
    currentResolution = resolution;
    // 현재 재생 위치와 상태를 보존한 뒤 소스를 교체하고 복원한다.
    const time = video.currentTime;
    const wasPlaying = !video.paused;
    video.src = url;
    video.load();
    const restore = () => {
        video.currentTime = time;
        if (wasPlaying) video.play();
        video.removeEventListener('loadedmetadata', restore);
    };
    video.addEventListener('loadedmetadata', restore);

    qualityLabel.textContent = resolution + 'p';
    qualityMenu.querySelectorAll('li').forEach((li) => {
        li.classList.toggle('active', Number(li.dataset.resolution) === resolution);
    });
}

function buildQualityMenu(qualities, activeResolution) {
    qualityMenu.innerHTML = '';
    if (!qualities.length) {
        btnQuality.hidden = true;
        return;
    }
    qualities.forEach((q) => {
        const li = document.createElement('li');
        li.textContent = q.resolution + 'p';
        li.dataset.resolution = q.resolution;
        if (q.resolution === activeResolution) li.classList.add('active');
        li.addEventListener('click', () => {
            switchQuality(q.url, q.resolution);
            qualityMenu.hidden = true;
        });
        qualityMenu.appendChild(li);
    });
    qualityLabel.textContent = activeResolution + 'p';
    btnQuality.hidden = false;
}

btnQuality.addEventListener('click', (e) => {
    e.stopPropagation();
    qualityMenu.hidden = !qualityMenu.hidden;
});

document.addEventListener('click', (e) => {
    if (!e.target.closest('.quality-wrap')) qualityMenu.hidden = true;
});

function populateMeta(data) {
    document.title = `${data.title} - video_web`;
    document.querySelector('.video-title').textContent = data.title || '';
    document.querySelector('.views').textContent = `조회수 ${(data.views || 0).toLocaleString()}회`;
    document.querySelector('.upload-date').textContent = data.uploaded_at
        ? new Date(data.uploaded_at).toLocaleDateString('ko-KR')
        : '';
    document.querySelector('.desc-text').textContent = data.description || '';
    document.querySelector('.channel-name').textContent = data.channel_name || '';
    if (data.channel_id) {
        document.getElementById('channel-link').href = `/channel/${encodeURIComponent(data.channel_id)}`;
    }
    if (data.channel_avatar) {
        const avatar = document.querySelector('.channel-avatar');
        // encodeURI로 "를 %22로 만들어 url("…") 밖으로 빠져나가는 CSS 주입을 막는다.
        avatar.style.backgroundImage = `url("${encodeURI(data.channel_avatar)}")`;
        avatar.style.backgroundSize = 'cover';
        avatar.style.backgroundPosition = 'center';
    }
    setLikeState(data.like_count || 0, !!data.liked);
    // 구독자 수·구독 여부는 재생 응답(PlaybackOut)에 없어 채널 엔드포인트에서 따로 받아온다.
    if (data.channel_id) loadSubscribeState(data.channel_id);
}

// === 구독 ===
const subBtn = document.getElementById('sub-btn');
const channelSubsEl = document.querySelector('.channel-subs');

function applySubState(subscribed) {
    subBtn.textContent = subscribed ? '구독중' : '구독';
    subBtn.classList.toggle('subscribed', subscribed);
    subBtn.setAttribute('aria-pressed', subscribed ? 'true' : 'false');
}

function setSubscriberCount(n) {
    channelSubsEl.textContent = `구독자 ${(n ?? 0).toLocaleString()}명`;
}

async function loadSubscribeState(channelId) {
    try {
        const res = await fetch(`/channel/${encodeURIComponent(channelId)}`, {
            headers: { Accept: 'application/json' },
        });
        if (!res.ok) return;
        const ch = await res.json();
        setSubscriberCount(ch.subscribe_num);
        // 자기 채널은 구독할 수 없으므로 소유자에게는 버튼을 숨긴다.
        if (ch.is_owner) return;
        applySubState(!!ch.is_subscribed);
        subBtn.hidden = false;
        subBtn.onclick = async () => {
            subBtn.disabled = true;
            try {
                const r = await fetch(`/channel/${encodeURIComponent(channelId)}/subscribe`, {
                    method: subBtn.classList.contains('subscribed') ? 'DELETE' : 'POST',
                });
                if (r.status === 401) { location.href = '/login-page'; return; }
                if (!r.ok) return;
                const d = await r.json();
                applySubState(!!d.subscribed);
                setSubscriberCount(d.subscribe_num);
            } catch (err) {
                console.error(err);
            } finally {
                subBtn.disabled = false;
            }
        };
    } catch {
        /* 구독 정보를 못 받아도 재생 자체는 계속된다 */
    }
}

// === 좋아요 ===
const likeBtn = document.getElementById('like-btn');
const likeCountEl = document.getElementById('like-count');
let currentLiked = false;

function setLikeState(count, liked) {
    currentLiked = liked;
    likeCountEl.textContent = count > 0 ? count.toLocaleString() : '';
    likeBtn.classList.toggle('liked', liked);
    likeBtn.setAttribute('aria-pressed', liked ? 'true' : 'false');
}

likeBtn.addEventListener('click', async () => {
    if (!currentVideoId) return;
    likeBtn.disabled = true;
    try {
        const res = await fetch(`/video/${encodeURIComponent(currentVideoId)}/like`, {
            method: currentLiked ? 'DELETE' : 'POST',
        });
        if (res.status === 401) {
            location.href = '/login-page';
            return;
        }
        if (!res.ok) return;
        const data = await res.json();
        setLikeState(data.like_count || 0, !!data.liked);
    } catch (err) {
        console.error(err);
    } finally {
        likeBtn.disabled = false;
    }
});

function showError(message) {
    document.querySelector('.video-title').textContent = message;
}

// === 처리 중/실패 상태 안내 ===
const statusNotice = document.getElementById('player-status-notice');

function showStatusNotice(message) {
    statusNotice.textContent = message;
    statusNotice.hidden = false;
}

// 처리 중 영상: ~10초 간격으로 상태를 재조회해 ready가 되면 새로고침한다
// (새 로드가 소스/화질/이어보기를 전부 다시 구성한다). failed로 끝나면 안내만 바꾼다.
// count=0: 상태 폴링은 시청이 아니므로 조회수/시청기록을 남기지 않는다
// (ready 후의 location.reload()가 정상 시청 1회로 집계된다).
function pollUntilReady() {
    setTimeout(async () => {
        try {
            const res = await fetch(`/video/${encodeURIComponent(currentVideoId)}?count=0`, {
                headers: { Accept: 'application/json' },
            });
            if (res.ok) {
                const data = await res.json();
                if (data.status === 'ready') {
                    location.reload();
                    return;
                }
                if (data.status === 'failed') {
                    showStatusNotice('영상 변환에 실패했습니다.\n영상을 다시 업로드해 주세요.');
                    return;
                }
            }
        } catch { /* 일시적 실패는 다음 폴링에서 재시도 */ }
        pollUntilReady();
    }, 10000);
}

// === 재생목록 저장 모달 ===
const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

// 인증 재시도는 공용 authRetryFetch(authfetch.js) 사용.

const saveBtn = document.getElementById('save-btn');
const saveModal = document.getElementById('save-modal');
const saveList = document.getElementById('save-playlist-list');
const saveNewName = document.getElementById('save-new-name');
const saveCreateBtn = document.getElementById('save-create-btn');

function savePlaylistRow(p) {
    const checked = p.contains_video ? ' checked' : '';
    return `<li><label>
        <input type="checkbox" data-playlist-id="${esc(p.id)}"${checked}>
        <span>${esc(p.name)}</span>
        <span class="save-count">${esc(p.video_count)}개</span>
    </label></li>`;
}

async function openSaveModal() {
    if (!currentVideoId) return;
    const res = await authRetryFetch(
        `/playlists?video=${encodeURIComponent(currentVideoId)}`,
        undefined,
        { redirectOn401: true },
    );
    if (!res.ok) return;
    const data = await res.json();
    saveList.innerHTML = data.playlists.length
        ? data.playlists.map(savePlaylistRow).join('')
        : '<li class="save-empty">재생목록이 없습니다. 아래에서 만들어 보세요.</li>';
    saveModal.hidden = false;
}

saveBtn.addEventListener('click', () => { openSaveModal().catch(console.error); });

document.getElementById('save-close').addEventListener('click', () => { saveModal.hidden = true; });
saveModal.addEventListener('click', (e) => {
    if (e.target === saveModal) saveModal.hidden = true;
});

// 체크 토글 → 재생목록에 추가/제거. 실패하면 체크 상태를 되돌린다.
saveList.addEventListener('change', async (e) => {
    const box = e.target.closest('input[data-playlist-id]');
    if (!box) return;
    const pid = box.dataset.playlistId;
    const add = box.checked;
    box.disabled = true;
    try {
        const res = await authRetryFetch(
            `/playlist/${encodeURIComponent(pid)}/video/${encodeURIComponent(currentVideoId)}`,
            { method: add ? 'POST' : 'DELETE' },
        );
        if (!res.ok) {
            box.checked = !add;
            return;
        }
        const data = await res.json();
        const count = box.closest('label').querySelector('.save-count');
        if (count) count.textContent = `${data.video_count}개`;
    } catch (err) {
        console.error(err);
        box.checked = !add;
    } finally {
        box.disabled = false;
    }
});

// 인라인 생성: 새 재생목록을 만들고 곧바로 현재 영상을 담는다(체크된 행으로 추가).
saveCreateBtn.addEventListener('click', async () => {
    const name = saveNewName.value.trim();
    if (!name) return;
    saveCreateBtn.disabled = true;
    try {
        const res = await authRetryFetch('/playlist', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name }),
        });
        if (!res.ok) return;
        const playlist = await res.json();
        const addRes = await authRetryFetch(
            `/playlist/${encodeURIComponent(playlist.id)}/video/${encodeURIComponent(currentVideoId)}`,
            { method: 'POST' },
        );
        const state = addRes.ok ? await addRes.json() : { video_count: 0 };
        saveList.querySelector('.save-empty')?.remove();
        saveList.insertAdjacentHTML('beforeend', savePlaylistRow({
            id: playlist.id, name: playlist.name,
            video_count: state.video_count, contains_video: addRes.ok,
        }));
        saveNewName.value = '';
    } catch (err) {
        console.error(err);
    } finally {
        saveCreateBtn.disabled = false;
    }
});

saveNewName.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') saveCreateBtn.click();
});

// 저장된 기본 화질("1080p" 형식)에 맞는 화질을 고른다. "자동"이나 형식이 다른 값
// (예: 과거에 저장된 "4K (2160p)")은 null을 돌려줘 기존 기본 동작을 유지한다.
// 매칭은 선호 이하 중 최고 화질, 그것도 없으면 가장 낮은 화질.
function pickPreferredQuality(qualities) {
    const match = /^(\d{3,4})p$/.exec(String(vwSettings.quality || '').trim());
    if (!match || !qualities.length) return null;
    const pref = Number(match[1]);
    return qualities.find((q) => q.resolution <= pref) || qualities[qualities.length - 1];
}

async function loadVideo() {
    const id = decodeURIComponent(location.pathname.split('/')[2] ?? '');
    if (!id) {
        showError('영상을 찾을 수 없습니다.');
        return;
    }
    currentVideoId = id;
    try {
        const res = await fetch(`/video/${encodeURIComponent(id)}`, { headers: { Accept: 'application/json' } });
        if (!res.ok) {
            showError(res.status === 404 ? '영상을 찾을 수 없습니다.' : '영상을 불러오지 못했습니다.');
            return;
        }
        const data = await res.json();
        populateMeta(data);

        // 처리 중/실패 영상: 재생 소스가 없으므로 상태 안내를 띄운다.
        // 처리 중이면 ~10초 간격으로 재조회해 ready가 되는 순간 새로고침한다.
        if (data.status === 'processing') {
            showStatusNotice('영상을 처리 중입니다.\n처리가 끝나면 자동으로 재생됩니다.');
            pollUntilReady();
            return;
        }
        if (data.status === 'failed') {
            showStatusNotice('영상 변환에 실패했습니다.\n영상을 다시 업로드해 주세요.');
            return;
        }

        const qualities = data.qualities || [];
        // 설정의 기본 화질이 있으면 그 화질로 시작하고, 없으면(자동) 기존 기본 동작.
        const preferred = pickPreferredQuality(qualities);
        const initial = preferred || qualities[0];
        const startUrl = preferred ? preferred.url : (data.default_url || (initial && initial.url));
        if (!startUrl) {
            showError('재생할 수 있는 영상이 없습니다.');
            return;
        }
        currentResolution = initial ? initial.resolution : null;
        video.src = startUrl;
        video.load();
        // 이어보기: 서버가 내려준 저장 위치로 메타데이터 로드 후 한 번 이동한다.
        const resume = Number(data.resume_position_sec) || 0;
        if (resume > 0) {
            const seekToResume = () => {
                if (video.duration && resume < video.duration) video.currentTime = resume;
                video.removeEventListener('loadedmetadata', seekToResume);
            };
            video.addEventListener('loadedmetadata', seekToResume);
        }
        buildQualityMenu(qualities, initial ? initial.resolution : null);
    } catch (err) {
        console.error(err);
        showError('영상을 불러오지 못했습니다.');
    }
}

// presigned URL 만료 등으로 소스 로드가 실패(403)하면 새 URL을 받아
// 같은 화질·재생위치·재생상태로 재개한다.
async function refreshAndResume() {
    if (isRefreshing || !currentVideoId) return;
    // 같은 오류로 error 이벤트가 연쇄 발생할 수 있어 짧은 쿨다운으로 루프를 막는다.
    const now = Date.now();
    if (now - lastRefreshAt < 3000) return;
    lastRefreshAt = now;
    isRefreshing = true;
    const time = video.currentTime;
    const wasPlaying = !video.paused;
    try {
        // count=0: presigned URL 만료 복구는 같은 시청의 연장 — 조회수/시청기록 중복 방지.
        const res = await fetch(`/video/${encodeURIComponent(currentVideoId)}?count=0`, { headers: { Accept: 'application/json' } });
        if (!res.ok) return;
        const data = await res.json();
        const qualities = data.qualities || [];
        let url = null;
        if (currentResolution != null) {
            const match = qualities.find((q) => q.resolution === currentResolution);
            url = match ? match.url : null;
        }
        url = url || data.default_url || (qualities[0] && qualities[0].url);
        if (!url) return;
        video.src = url;
        video.load();
        const restore = () => {
            video.currentTime = time;
            if (wasPlaying) video.play();
            video.removeEventListener('loadedmetadata', restore);
        };
        video.addEventListener('loadedmetadata', restore);
        buildQualityMenu(qualities, currentResolution);
    } catch (err) {
        console.error(err);
    } finally {
        isRefreshing = false;
    }
}

video.addEventListener('error', refreshAndResume);

// === 시청 위치(이어보기) 보고 ===
// 재생 중 현재 위치를 주기적으로 서버에 저장한다. 비로그인(401)이면 이후 보고를 멈춘다.
// 모든 실패는 무시 — 시청 경험을 방해하지 않는다.
let lastReportAt = 0;
let reportingDisabled = false;

function reportProgress() {
    if (reportingDisabled || !currentVideoId) return;
    const position = Math.floor(video.currentTime || 0);
    if (position <= 0) return;
    lastReportAt = Date.now();
    fetch(`/video/${encodeURIComponent(currentVideoId)}/progress`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ position_sec: position }),
    }).then((res) => {
        if (res.status === 401) reportingDisabled = true;
    }).catch(() => {});
}

video.addEventListener('timeupdate', () => {
    // ~10초 간격으로만 보고해 서버 부하를 줄인다.
    if (!video.paused && Date.now() - lastReportAt >= 10000) reportProgress();
});

video.addEventListener('pause', reportProgress);

// 페이지 이탈 시 마지막 위치를 보낸다. sendBeacon은 언로드 중에도 전송이 보장된다.
function reportProgressBeacon() {
    if (reportingDisabled || !currentVideoId) return;
    const position = Math.floor(video.currentTime || 0);
    if (position <= 0) return;
    const blob = new Blob([JSON.stringify({ position_sec: position })], { type: 'application/json' });
    navigator.sendBeacon(`/video/${encodeURIComponent(currentVideoId)}/progress`, blob);
}

window.addEventListener('pagehide', reportProgressBeacon);
document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') reportProgressBeacon();
});

loadVideo();
