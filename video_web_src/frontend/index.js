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
const profileBar = document.querySelector('#profile-bar');
const profilePanel = document.querySelector('#profile-panel');
const panelRows = document.querySelector('#pp-rows');
const panelName = document.querySelector('#pp-name');
const panelStatus = document.querySelector('#pp-status');
const navCategoryBtn = document.querySelector('.nav-item.category');
const navHomeBtn = document.querySelector('.nav-item.nav-home');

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

function formatDuration(sec) {
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    const pad = n => String(n).padStart(2, '0');
    return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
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
    // 재생시간 배지는 피드 응답에 duration_sec가 있을 때만 그린다(현재 VideoCardOut에는 없음).
    const duration = video.duration_sec != null
        ? `<span class="thumb-duration">${esc(formatDuration(video.duration_sec))}</span>`
        : '';
    card.innerHTML = `
        <figure class="thumbnail">
            ${thumb}
            ${duration}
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
        // 삭제된 영상이 캐시에 섞이면 total보다 적게(또는 0개) 올 수 있다.
        // 빈 페이지가 오면 서빙 가능한 영상을 소진한 것이므로 total을 내려 무한 요청을 막는다.
        if (data.videos.length === 0) totalVideos = grid.children.length;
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
    resetFeed();   // 새 필터로 1페이지부터 다시 로드
});

function resetFeed() {
    // 세대를 올려 진행 중이던 이전 fetch를 무효화하고, 그 요청이 잡고 있던 isLoading 잠금도
    // 강제로 푼다(안 풀면 새 loadMore가 즉시 리턴해 첫 페이지가 스킵됨).
    requestGen++;
    grid.innerHTML = '';
    currentPage = 1;
    totalVideos = Infinity;
    isLoading = false;
    loadMore();
}

// ── 가중치 프로파일 바 + 편집 팝오버 ───────────────────────────
// 프로파일 목록/활성 id/값은 WeightStore(weights-store.js)가 단일 소스로 들고 있고,
// 설정 화면도 같은 스토어를 읽는다. 이름은 사용자 입력이라 textContent로만 넣는다.
// Lucide sliders-horizontal
const SLIDERS_ICON = [
    'M4 21v-7', 'M4 10V3', 'M12 21v-9', 'M12 8V3', 'M20 21v-5', 'M20 12V3',
    'M1 14h6', 'M9 8h6', 'M17 16h6',
];
let panelOpen = false;
let categoryMode = false;

function svgIcon(paths, cls) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    if (cls) svg.setAttribute('class', cls);
    for (const d of paths) {
        const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        p.setAttribute('d', d);
        svg.appendChild(p);
    }
    return svg;
}

function renderProfileBar() {
    profileBar.textContent = '';
    const activeId = WeightStore.activeId();
    for (const p of WeightStore.profiles()) {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'profile-chip';
        chip.dataset.profileId = p.id;
        chip.setAttribute('aria-pressed', String(p.id === activeId));
        chip.appendChild(svgIcon(SLIDERS_ICON));
        const label = document.createElement('span');
        label.textContent = p.name;   // textContent라 XSS 안전
        chip.appendChild(label);
        profileBar.appendChild(chip);
    }
    const add = document.createElement('button');
    add.type = 'button';
    add.className = 'profile-add';
    add.dataset.action = 'add-profile';
    add.setAttribute('aria-label', '가중치 프로파일 추가');
    add.appendChild(svgIcon(['M12 5v14', 'M5 12h14']));
    profileBar.appendChild(add);
}

function renderPanel() {
    const active = WeightStore.active();
    if (!active) return;
    if (document.activeElement !== panelName) panelName.value = active.name;

    const names = WeightStore.categoryNames();
    panelRows.textContent = '';
    names.forEach((name, index) => {
        const row = document.createElement('div');
        row.className = 'pp-row';

        const label = document.createElement('span');
        label.className = 'pp-row-label';
        label.textContent = name;
        label.title = name;          // 48px 칸이라 잘리는 이름은 툴팁으로 보완

        // 세그먼트 위젯은 설정 화면과 공유한다(weight-segments.js).
        const seg = WeightSegments.build({
            index,
            value: active.weights[index],
            label: name,
            onChange: onWeightChange,
        });

        const value = document.createElement('span');
        value.className = 'pp-row-value';
        value.textContent = String(active.weights[index]);

        row.append(label, seg, value);
        panelRows.appendChild(row);
    });

    // 프로파일이 하나뿐이면 삭제할 수 없다.
    profilePanel.querySelector('[data-action="delete-profile"]')
        .hidden = WeightStore.profiles().length < 2;
}

function setPanelStatus(msg) { panelStatus.textContent = msg || ''; }

function openPanel() {
    panelOpen = true;
    profilePanel.hidden = false;
    setPanelStatus('');
    renderPanel();
}

function closePanel() {
    panelOpen = false;
    profilePanel.hidden = true;
}

profileBar.addEventListener('click', (e) => {
    if (e.target.closest('[data-action="add-profile"]')) {
        WeightStore.duplicateActive();
        openPanel();
        return;
    }
    const chip = e.target.closest('.profile-chip');
    if (!chip) return;
    const id = chip.dataset.profileId;
    if (id === WeightStore.activeId()) {
        // 같은 칩 재클릭 → 토글
        panelOpen ? closePanel() : openPanel();
    } else {
        WeightStore.setActive(id);
        openPanel();
    }
});

panelName.addEventListener('input', () => WeightStore.rename(panelName.value));

// 위젯은 값 변경만 알려 온다. 스토어에 쓰면 subscribe가 renderPanel을 다시 부르므로
// 노드가 갈린다 — 키보드로 연속 조작할 수 있도록 같은 자리 세그먼트에 포커스를 되돌린다.
function onWeightChange(index, next) {
    const hadFocus = panelRows.querySelector(`.wseg[data-index="${index}"]`) === document.activeElement;
    WeightStore.setWeight(index, next);
    if (hadFocus) panelRows.querySelector(`.wseg[data-index="${index}"]`)?.focus();
}

profilePanel.addEventListener('click', async (e) => {
    const action = e.target.closest('[data-action]')?.dataset.action;
    if (action === 'close-panel') closePanel();
    else if (action === 'reset-weights') WeightStore.setAllWeights(5);
    else if (action === 'delete-profile') {
        if (WeightStore.removeActive()) setPanelStatus('');
    } else if (action === 'save-weights') {
        // PUT은 서버가 새 가중치로 추천을 재계산해 캐시에 채울 때까지 대기한다.
        setPanelStatus('영상을 사용자에 맞게 재조정하고 있어요…');
        const result = await WeightStore.save();
        if (result === 'unauthorized') { setPanelStatus('로그인이 필요합니다.'); return; }
        if (result === 'error') { setPanelStatus('저장에 실패했습니다.'); return; }
        closePanel();
        showToast('추천 설정을 저장했습니다.');
        resetFeed();
    }
});

// 팝오버 바깥 클릭 / Esc 로 닫기
document.addEventListener('click', (e) => {
    if (!panelOpen) return;
    if (profilePanel.contains(e.target) || profileBar.contains(e.target)) return;
    closePanel();
});
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && panelOpen) closePanel();
});

WeightStore.subscribe(() => {
    renderProfileBar();
    if (panelOpen) renderPanel();
});

// ── 카테고리 모드 ──────────────────────────────────────────────
// 「카테고리」를 누르면 프로파일 바가 카테고리 칩 줄로 바뀌고 편집 패널이 닫힌다.
// 내비 활성 표시도 「홈」에서 「카테고리」로 옮긴다(속성만 바꾸고 클래스는 건드리지 않는다).
function setCategoryMode(on) {
    categoryMode = on;
    profileBar.hidden = on;
    chipBar.hidden = !on;
    if (on) closePanel();
    (on ? navCategoryBtn : navHomeBtn).setAttribute('aria-current', 'page');
    (on ? navHomeBtn : navCategoryBtn).removeAttribute('aria-current');
    // 카테고리 모드를 벗어나면 필터를 풀고 개인화 피드로 되돌린다.
    if (!on && currentCategory !== null) {
        currentCategory = null;
        chipBar.querySelector('.chip.active')?.classList.remove('active');
        chipBar.querySelector('.chip')?.classList.add('active');
        resetFeed();
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

navCategoryBtn.addEventListener('click', () => setCategoryMode(!categoryMode));
navHomeBtn.addEventListener('click', () => {
    if (categoryMode) setCategoryMode(false);
    else window.scrollTo({ top: 0, behavior: 'smooth' });
});

// ── Bottom nav routing (data-route가 있는 버튼만) ──────────────
document.getElementById('nav_under').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-route]');
    if (btn) location.href = btn.dataset.route;
});

// ── Boot ───────────────────────────────────────────────────────
loadCategories();
loadMore();
WeightStore.init().then(renderProfileBar);
