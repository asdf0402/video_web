// ── 공용 인증 UI ───────────────────────────────────────────────
// <header> 안에 로그인 버튼 + 유저 드롭다운 메뉴를 주입하고, 로그인
// 상태를 백엔드(/me, /refresh, /logout)와 동기화한다.
// 자체 완결형 IIFE — 페이지 스크립트(index.js 등)의 전역 esc와
// 충돌하지 않도록 모든 식별자를 내부 스코프에 둔다.
(function () {
    const ESC_MAP = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' };
    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

    const header = document.querySelector('header');
    if (!header) return;

    // ── 마크업 주입 ─────────────────────────────────────────────
    const authBtn = document.createElement('button');
    authBtn.className = 'auth-btn';
    authBtn.id = 'auth-btn';
    authBtn.type = 'button';
    authBtn.hidden = true;

    const userMenu = document.createElement('div');
    userMenu.id = 'user-menu';
    userMenu.hidden = true;
    userMenu.innerHTML = `
        <div class="user-menu-header">
            <div class="user-menu-avatar" id="user-menu-avatar"></div>
            <div class="user-menu-info">
                <span class="user-menu-name" id="user-menu-name"></span>
                <span class="user-menu-email" id="user-menu-email"></span>
            </div>
        </div>
        <hr class="user-menu-divider">
        <button class="user-menu-item" data-action="go-channel">내 채널</button>
        <button class="user-menu-item" data-action="go-setting">설정</button>
        <button class="user-menu-item" data-action="switch-account">다른 계정으로 전환</button>
        <hr class="user-menu-divider">
        <button class="user-menu-item user-menu-item--danger" data-action="logout">로그아웃</button>
    `;

    header.appendChild(authBtn);
    header.appendChild(userMenu);

    const userMenuAvatar = userMenu.querySelector('#user-menu-avatar');
    const userMenuName = userMenu.querySelector('#user-menu-name');
    const userMenuEmail = userMenu.querySelector('#user-menu-email');
    let currentUser = null;

    // ── 채널 생성 모달 ──────────────────────────────────────────
    function showChannelCreateModal(defaultName) {
        const overlay = document.createElement('div');
        overlay.className = 'ch-modal-overlay';
        overlay.innerHTML = `
            <div class="ch-modal-box" role="dialog" aria-modal="true">
                <h2 class="ch-modal-title">채널 만들기</h2>
                <label class="ch-avatar-pick" tabindex="0" aria-label="아바타 선택">
                    <div class="ch-avatar-preview" id="ch-av-preview"></div>
                    <input type="file" id="ch-av-input" accept="image/*" hidden>
                    <span class="ch-avatar-hint">사진 선택</span>
                </label>
                <label class="ch-field-label">채널 이름
                    <input class="ch-name-input" id="ch-name-input" type="text"
                           value="${esc(defaultName)}" maxlength="50" autocomplete="off">
                </label>
                <p class="ch-name-error" id="ch-name-error" hidden></p>
                <div class="ch-modal-actions">
                    <button class="ch-btn" data-r="cancel">취소</button>
                    <button class="ch-btn ch-btn--primary" data-r="submit">만들기</button>
                </div>
            </div>`;
        document.body.appendChild(overlay);

        const avatarInput = overlay.querySelector('#ch-av-input');
        const avatarPreview = overlay.querySelector('#ch-av-preview');
        const nameInput = overlay.querySelector('#ch-name-input');
        const nameError = overlay.querySelector('#ch-name-error');
        const avatarLabel = overlay.querySelector('.ch-avatar-pick');

        if (currentUser?.avatar_url) {
            avatarPreview.style.backgroundImage = `url(${currentUser.avatar_url})`;
        }

        avatarLabel.addEventListener('click', () => avatarInput.click());
        avatarLabel.addEventListener('keydown', e => {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); avatarInput.click(); }
        });
        avatarInput.addEventListener('change', () => {
            const file = avatarInput.files[0];
            if (file) {
                avatarPreview.style.backgroundImage = `url(${URL.createObjectURL(file)})`;
                avatarPreview.textContent = '';
            }
        });

        overlay.addEventListener('click', async e => {
            const r = e.target.closest('[data-r]')?.dataset.r;
            if (!r) return;
            if (r === 'cancel') { overlay.remove(); return; }
            if (r === 'submit') {
                const name = nameInput.value.trim();
                if (!name) {
                    nameError.textContent = '채널 이름을 입력해주세요.';
                    nameError.hidden = false;
                    return;
                }
                const submitBtn = overlay.querySelector('[data-r="submit"]');
                submitBtn.disabled = true;
                submitBtn.textContent = '만드는 중...';

                const form = new FormData();
                form.append('name', name);
                if (avatarInput.files[0]) form.append('avatar', avatarInput.files[0]);

                const res = await fetch('/channel', { method: 'POST', body: form });
                if (res.ok) {
                    const ch = await res.json();
                    overlay.remove();
                    location.href = `/channel/${encodeURIComponent(ch.id)}`;
                } else {
                    let msg = '채널 생성에 실패했습니다.';
                    try { const d = await res.json(); if (d.detail) msg = d.detail; } catch { /* ignore */ }
                    nameError.textContent = msg;
                    nameError.hidden = false;
                    submitBtn.disabled = false;
                    submitBtn.textContent = '만들기';
                }
            }
        });
    }

    // ── 상태 동기화 ─────────────────────────────────────────────
    async function fetchMe() {
        const res = await fetch('/me');
        return res.ok ? res.json() : null;
    }

    async function loadAuthState() {
        let me = await fetchMe();
        if (!me) {
            const r = await fetch('/refresh', { method: 'POST' });
            if (r.ok) me = await fetchMe();
        }
        currentUser = me;
        if (me) {
            if (me.avatar_url) {
                authBtn.innerHTML = `<img src="${esc(me.avatar_url)}" alt="${esc(me.username)}">`;
                userMenuAvatar.innerHTML = `<img src="${esc(me.avatar_url)}" alt="${esc(me.username)}">`;
            } else {
                const initial = me.username[0].toUpperCase();
                authBtn.textContent = initial;
                userMenuAvatar.textContent = initial;
            }
            authBtn.classList.add('avatar-mode');
            authBtn.title = me.username;
            userMenuName.textContent = me.name || me.username;
            userMenuEmail.textContent = me.email || '';
        } else {
            authBtn.textContent = '로그인';
            authBtn.classList.remove('avatar-mode');
        }
        authBtn.hidden = false;
    }

    // ── 이벤트 ──────────────────────────────────────────────────
    authBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (currentUser) {
            userMenu.hidden = !userMenu.hidden;
        } else {
            location.href = '/login-page';
        }
    });

    userMenu.addEventListener('click', async (e) => {
        const action = e.target.closest('[data-action]')?.dataset.action;
        if (!action) return;
        userMenu.hidden = true;

        if (action === 'go-channel') {
            if (currentUser?.channel_id) {
                location.href = `/channel/${encodeURIComponent(currentUser.channel_id)}`;
            } else {
                showChannelCreateModal(currentUser?.name || currentUser?.username || '');
            }
        } else if (action === 'go-setting') {
            location.href = '/setting';
        } else if (action === 'switch-account') {
            await fetch('/logout', { method: 'POST' });
            location.href = '/login-page';
        } else if (action === 'logout') {
            await fetch('/logout', { method: 'POST' });
            location.reload();
        }
    });

    document.addEventListener('click', () => { userMenu.hidden = true; });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') userMenu.hidden = true;
    });

    loadAuthState();
})();
