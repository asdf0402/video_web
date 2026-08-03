let state;
try {
    state = JSON.parse(localStorage.getItem('vw_settings') || '{}');
} catch {
    state = {};
}

function persistState() {
    localStorage.setItem('vw_settings', JSON.stringify(state));
}

// ── Toggle persistence ────────────────────────────────────────────
document.querySelectorAll('.toggle input[data-toggle-key]').forEach(el => {
    const key = el.dataset.toggleKey;
    if (key in state) el.checked = state[key];
    el.addEventListener('change', () => {
        state[key] = el.checked;
        persistState();
    });
});

// ── Section nav (desktop sidebar) ─────────────────────────────────
document.querySelectorAll('.section-nav-item').forEach(el => {
    el.addEventListener('click', () => selectSection(el.dataset.target));
});

function selectSection(key) {
    document.querySelectorAll('.section-nav-item').forEach(el => {
        el.classList.toggle('active', el.dataset.target === key);
    });
    document.querySelectorAll('.main-content .acc-card').forEach(el => {
        el.classList.toggle('active', el.dataset.section === key);
    });
}

// ── Accordion (mobile) ────────────────────────────────────────────
document.querySelectorAll('.acc-trigger').forEach(btn => {
    btn.addEventListener('click', () => {
        const body = btn.nextElementSibling;
        const isOpen = btn.getAttribute('aria-expanded') === 'true';
        btn.setAttribute('aria-expanded', String(!isOpen));
        body.classList.toggle('open', !isOpen);
    });
});

// ── Row modal delegation ──────────────────────────────────────────
document.querySelectorAll('.row[data-modal]').forEach(el => {
    el.addEventListener('click', () => openModal(el.dataset.modal));
});

// ── Bottom action rows ────────────────────────────────────────────
document.querySelector('[data-action="logout"]')
    ?.addEventListener('click', handleLogout);
document.querySelector('[data-action="delete-account"]')
    ?.addEventListener('click', () => openModal('delete_account'));

// ── Header back ───────────────────────────────────────────────────
document.querySelector('[data-action="back"]')
    ?.addEventListener('click', () => history.back());

// ── Bottom nav routing ────────────────────────────────────────────
document.getElementById('nav_under')?.addEventListener('click', e => {
    const btn = e.target.closest('[data-route]');
    if (btn) location.href = btn.dataset.route;
});

// 인증 재시도는 공용 authRetryFetch(authfetch.js) 사용.

// ── 프로필 카드 (/me) ─────────────────────────────────────────────
function renderProfile(me) {
    document.querySelector('.profile-name').textContent = me.name || me.username;
    document.querySelector('.profile-email').textContent = me.email;
    const emailSub = document.getElementById('email-row-sub');
    if (emailSub) emailSub.textContent = me.email;
    const avatar = document.querySelector('.profile-avatar');
    if (me.avatar_url) {
        // encodeURI로 "를 %22로 만들어 url("…") 밖으로 빠져나가는 CSS 주입을 막는다.
        avatar.style.backgroundImage = `url("${encodeURI(me.avatar_url)}")`;
        avatar.classList.add('has-image');
    } else {
        const initial = (me.name || me.username || '?').trim()[0] || '?';
        document.querySelector('.profile-avatar-initial').textContent = initial.toUpperCase();
    }
}

function renderLoggedOut() {
    document.querySelector('.profile-name').textContent = '로그인이 필요합니다';
    document.querySelector('.profile-email').textContent = '여기를 눌러 로그인하세요';
    const card = document.querySelector('.profile-card');
    card.style.cursor = 'pointer';
    card.addEventListener('click', () => { location.href = '/login-page'; });
}

async function loadMe() {
    try {
        const res = await authRetryFetch('/me');
        if (!res.ok) {
            renderLoggedOut();
            return;
        }
        renderProfile(await res.json());
    } catch {
        renderLoggedOut();
    }
}

// ── Modal ─────────────────────────────────────────────────────────
const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC_MAP[c]);

const MODALS = {
    quality:        { title: '기본 화질',       options: ['자동', '1080p', '720p', '480p', '360p'], stateKey: 'quality', valEl: 'val-quality', default: '자동' },
    speed:          { title: '재생 속도',        options: ['0.25×', '0.5×', '0.75×', '1.0×', '1.25×', '1.5×', '2.0×'], stateKey: 'speed', valEl: 'val-speed', default: '1.0×' },
    email:          { title: '이메일 변경', form: {
        fields: [
            { name: 'new_email', label: '새 이메일', type: 'email' },
            { name: 'password',  label: '비밀번호 확인', type: 'password' },
        ],
        submit: '변경',
        onSubmit: submitEmailChange,
    } },
    password:       { title: '비밀번호 변경', form: {
        fields: [
            { name: 'current_password', label: '현재 비밀번호', type: 'password' },
            { name: 'new_password',     label: '새 비밀번호', type: 'password' },
            { name: 'confirm',          label: '새 비밀번호 확인', type: 'password' },
        ],
        submit: '변경',
        onSubmit: submitPasswordChange,
    } },
    delete_account: { title: '계정 탈퇴', form: {
        desc: '탈퇴하면 채널과 업로드한 영상, 댓글, 시청 기록이 모두 삭제되며 되돌릴 수 없습니다.',
        fields: [
            { name: 'password', label: '비밀번호 확인', type: 'password' },
        ],
        submit: '탈퇴하기',
        danger: true,
        onSubmit: submitAccountDelete,
    } },
    connected:      { title: '연결된 계정',      info: '계정 연결 기능은 준비 중입니다.' },
    data:           { title: '데이터 및 쿠키',   info: '쿠키 및 데이터 설정 기능은 준비 중입니다.' },
    terms:          { title: '이용약관',         info: '이용약관 페이지는 준비 중입니다.' },
    privacy_policy: { title: '개인정보처리방침', info: '개인정보처리방침 페이지는 준비 중입니다.' },
};

function openModal(key) {
    const m = MODALS[key];
    if (!m) return;
    document.getElementById('modal-title').textContent = m.title;
    const body = document.getElementById('modal-body');
    if (m.options) {
        const current = state[m.stateKey] || m.default;
        body.innerHTML = m.options.map(opt => `
            <div class="modal-option${opt === current ? ' selected' : ''}"
                 data-modal-key="${esc(key)}" data-modal-val="${esc(opt)}">
                ${esc(opt)}
                ${opt === current
                    ? `<svg class="modal-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`
                    : ''}
            </div>`).join('');
    } else if (m.form) {
        body.innerHTML = `
            <form class="modal-form" data-form-key="${esc(key)}">
                ${m.form.desc ? `<p class="modal-desc">${esc(m.form.desc)}</p>` : ''}
                ${m.form.fields.map(f => `
                    <div class="modal-field">
                        <label for="mf-${esc(f.name)}">${esc(f.label)}</label>
                        <input class="modal-input" id="mf-${esc(f.name)}" type="${esc(f.type)}"
                               data-field="${esc(f.name)}" autocomplete="off" required>
                    </div>`).join('')}
                <p class="modal-error" hidden></p>
                <button type="submit" class="modal-submit${m.form.danger ? ' modal-submit--danger' : ''}">${esc(m.form.submit)}</button>
            </form>`;
    } else {
        body.innerHTML = `<p class="modal-info">${esc(m.info)}</p>`;
    }
    document.getElementById('modal').classList.add('open');
}

// Event delegation on modal body — avoids inline onclick with interpolated values.
document.getElementById('modal-body').addEventListener('click', e => {
    const opt = e.target.closest('[data-modal-key]');
    if (!opt) return;
    selectOption(opt.dataset.modalKey, opt.dataset.modalVal);
});

// Form modals: submit도 같은 위임 패턴으로 처리한다(폼이 모달마다 새로 그려지므로).
document.getElementById('modal-body').addEventListener('submit', async e => {
    const formEl = e.target.closest('form[data-form-key]');
    if (!formEl) return;
    e.preventDefault();
    const m = MODALS[formEl.dataset.formKey];
    if (!m?.form) return;
    const values = {};
    formEl.querySelectorAll('input[data-field]').forEach(input => {
        values[input.dataset.field] = input.value;
    });
    const errEl = formEl.querySelector('.modal-error');
    const btn = formEl.querySelector('.modal-submit');
    errEl.hidden = true;
    btn.disabled = true;
    try {
        await m.form.onSubmit(values, errEl);
    } catch {
        showFormError(errEl, '요청에 실패했습니다. 잠시 후 다시 시도해 주세요.');
    } finally {
        btn.disabled = false;
    }
});

function showFormError(errEl, msg) {
    errEl.textContent = msg;
    errEl.hidden = false;
}

async function readErrorDetail(res, fallback) {
    try {
        const data = await res.json();
        return data.detail || fallback;
    } catch {
        return fallback;
    }
}

function selectOption(key, val) {
    const m = MODALS[key];
    if (!m?.stateKey) return;
    state[m.stateKey] = val;
    persistState();
    const valEl = document.getElementById(m.valEl);
    if (valEl) valEl.textContent = val;
    closeModal();
}

function closeModal() { document.getElementById('modal').classList.remove('open'); }

document.getElementById('modal').addEventListener('click', e => {
    if (e.target === document.getElementById('modal')) closeModal();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

if (state.quality) document.getElementById('val-quality').textContent = state.quality;
if (state.speed)   document.getElementById('val-speed').textContent   = state.speed;

// ── 계정 액션 ─────────────────────────────────────────────────────
async function submitPasswordChange(values, errEl) {
    if (!values.new_password.trim()) {
        showFormError(errEl, '새 비밀번호를 입력하세요.');
        return;
    }
    if (values.new_password !== values.confirm) {
        showFormError(errEl, '새 비밀번호가 일치하지 않습니다.');
        return;
    }
    if (new TextEncoder().encode(values.new_password).length > 72) {
        showFormError(errEl, '비밀번호는 72바이트를 초과할 수 없습니다.');
        return;
    }
    const res = await authRetryFetch('/me/password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            current_password: values.current_password,
            new_password: values.new_password,
        }),
    });
    if (res.status === 401) {
        location.href = '/login-page';
        return;
    }
    if (!res.ok) {
        showFormError(errEl, await readErrorDetail(res, '비밀번호 변경에 실패했습니다.'));
        return;
    }
    closeModal();
    alert('비밀번호가 변경되었습니다.');
}

async function submitEmailChange(values, errEl) {
    const res = await authRetryFetch('/me/email', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ new_email: values.new_email, password: values.password }),
    });
    if (res.status === 401) {
        location.href = '/login-page';
        return;
    }
    if (!res.ok) {
        showFormError(errEl, await readErrorDetail(res, '이메일 변경에 실패했습니다.'));
        return;
    }
    const data = await res.json();
    document.querySelector('.profile-email').textContent = data.email;
    const emailSub = document.getElementById('email-row-sub');
    if (emailSub) emailSub.textContent = data.email;
    closeModal();
    alert('이메일이 변경되었습니다.');
}

// ── 추천 카테고리 가중치 ──────────────────────────────────────
// 값은 홈의 프로파일 바와 같은 소스(WeightStore)를 읽는다 — 한쪽에서 바꾸면 다른 쪽에도
// 반영된다. 저장 전 값은 localStorage 초안이고, 「저장」에서 PUT /me/category-weights 로
// 커밋한다(비로그인은 401이면 안내). 카테고리명은 textContent로만 넣어 XSS를 피한다.
const weightsPanel = document.getElementById('recommend-weights');
const saveWeightsBtn = document.getElementById('save-weights');
const weightsStatus = document.getElementById('weights-status');

function setWeightsStatus(msg) {
    if (weightsStatus) weightsStatus.textContent = msg;
}

// 위젯은 값 변경만 알려 온다. 스토어에 쓰면 subscribe가 renderWeightRows를 다시 부르는데,
// 그때 노드를 새로 만들면 포커스가 날아가 방향키 연속 조작이 끊긴다 — 아래 «값만 갱신» 경로가
// 그 경우를 받아낸다.
function onWeightChange(index, next) {
    WeightStore.setWeight(index, next);
}

function renderWeightRows() {
    const active = WeightStore.active();
    const names = WeightStore.categoryNames();
    if (!active || !names.length) {
        weightsPanel.textContent = '가중치를 불러오지 못했습니다.';
        return;
    }
    // 조작 중(포커스가 안에 있을 때)에는 노드를 새로 만들지 않고 값만 갱신한다.
    if (weightsPanel.childElementCount === names.length && weightsPanel.contains(document.activeElement)) {
        [...weightsPanel.children].forEach((row, i) => {
            WeightSegments.paint(row.querySelector('.wseg'), active.weights[i]);
            row.querySelector('.weight-value').textContent = String(active.weights[i]);
        });
        return;
    }

    weightsPanel.textContent = '';
    names.forEach((name, index) => {
        const row = document.createElement('div');
        row.className = 'weight-row';

        const label = document.createElement('span');
        label.className = 'weight-label';
        label.textContent = name;  // textContent라 XSS 안전

        // 세그먼트 위젯은 홈 팝오버와 공유한다(weight-segments.js).
        const seg = WeightSegments.build({
            index,
            value: active.weights[index],
            label: name,
            onChange: onWeightChange,
        });

        const val = document.createElement('span');
        val.className = 'weight-value';
        val.textContent = String(active.weights[index]);

        row.append(label, seg, val);
        weightsPanel.appendChild(row);
    });
}

async function saveCategoryWeights() {
    // PUT은 서버가 새 가중치로 추천을 재계산해 캐시에 채울 때까지 대기하므로, 그동안 안내 문구를 띄운다.
    setWeightsStatus('영상을 사용자에 맞게 재조정하고 있어요…');
    const result = await WeightStore.save();
    if (result === 'unauthorized') { setWeightsStatus('로그인이 필요합니다.'); return; }
    if (result === 'error') { setWeightsStatus('저장에 실패했습니다.'); return; }
    setWeightsStatus('저장되었습니다.');
}

if (weightsPanel) {
    saveWeightsBtn?.addEventListener('click', saveCategoryWeights);
    WeightStore.subscribe(renderWeightRows);
    WeightStore.init().then(renderWeightRows);
}

async function submitAccountDelete(values, errEl) {
    const res = await authRetryFetch('/me', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password: values.password }),
    });
    if (res.status === 401) {
        location.href = '/login-page';
        return;
    }
    if (!res.ok) {
        showFormError(errEl, await readErrorDetail(res, '계정 탈퇴에 실패했습니다.'));
        return;
    }
    alert('탈퇴가 완료되었습니다.');
    location.href = '/';
}

async function handleLogout() {
    if (!confirm('로그아웃 하시겠습니까?')) return;
    try {
        await fetch('/logout', { method: 'POST' });
    } catch {
        // 네트워크 오류여도 홈으로 이동 — 쿠키가 남았으면 다음 요청에서 다시 시도된다.
    }
    location.href = '/';
}

loadMe();
