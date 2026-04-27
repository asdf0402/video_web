const state = JSON.parse(localStorage.getItem('vw_settings') || '{}');

function saveToggle(key, val) {
    state[key] = val;
    localStorage.setItem('vw_settings', JSON.stringify(state));
}

document.querySelectorAll('.toggle input').forEach(el => {
    const key = el.getAttribute('onchange')?.match(/saveToggle\('(\w+)'/)?.[1];
    if (key && key in state) el.checked = state[key];
});

// 모바일: 아코디언 펼치기/접기
function toggleAcc(btn) {
    const body = btn.nextElementSibling;
    const isOpen = btn.getAttribute('aria-expanded') === 'true';
    btn.setAttribute('aria-expanded', !isOpen);
    body.classList.toggle('open', !isOpen);
}

// 데스크톱: 사이드바에서 섹션 선택
function selectSection(key) {
    document.querySelectorAll('.section-nav-item').forEach(el => {
        el.classList.toggle('active', el.dataset.target === key);
    });
    document.querySelectorAll('.main-content .acc-card').forEach(el => {
        el.classList.toggle('active', el.dataset.section === key);
    });
}

const MODALS = {
    quality: { title: '기본 화질', options: ['자동', '4K (2160p)', '1080p', '720p', '480p', '360p'], stateKey: 'quality', valEl: 'val-quality', default: '자동' },
    speed: { title: '재생 속도', options: ['0.25×', '0.5×', '0.75×', '1.0×', '1.25×', '1.5×', '2.0×'], stateKey: 'speed', valEl: 'val-speed', default: '1.0×' },
    email: { title: '이메일 주소', info: '이메일 변경 기능은 준비 중입니다.' },
    password: { title: '비밀번호 변경', info: '비밀번호 변경 기능은 준비 중입니다.' },
    connected: { title: '연결된 계정', info: 'Google, Apple 계정이 연결되어 있습니다.' },
    history: { title: '시청 기록', info: '시청 기록 관리 기능은 준비 중입니다.' },
    data: { title: '데이터 및 쿠키', info: '쿠키 및 데이터 설정 기능은 준비 중입니다.' },
    terms: { title: '이용약관', info: '이용약관 페이지는 준비 중입니다.' },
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
            <div class="modal-option ${opt === current ? 'selected' : ''}" onclick="selectOption('${key}','${opt}')">
                ${opt}
                ${opt === current ? `<svg class="modal-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>` : ''}
            </div>`).join('');
    } else {
        body.innerHTML = `<p class="modal-info">${m.info}</p>`;
    }
    document.getElementById('modal').classList.add('open');
}

function selectOption(key, val) {
    const m = MODALS[key];
    state[m.stateKey] = val;
    localStorage.setItem('vw_settings', JSON.stringify(state));
    document.getElementById(m.valEl).textContent = val;
    closeModal();
}

function closeModal() { document.getElementById('modal').classList.remove('open'); }
function closeModalOnBg(e) { if (e.target === document.getElementById('modal')) closeModal(); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

if (state.quality) document.getElementById('val-quality').textContent = state.quality;
if (state.speed) document.getElementById('val-speed').textContent = state.speed;

function handleLogout() {
    if (confirm('로그아웃 하시겠습니까?')) alert('로그아웃 되었습니다.');
}
function handleDeleteAccount() {
    if (confirm('정말로 계정을 탈퇴하시겠습니까?\n이 작업은 되돌릴 수 없습니다.')) alert('탈퇴 처리 중... (준비 중)');
}
