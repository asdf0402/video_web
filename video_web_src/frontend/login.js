document.getElementById('backBtn').addEventListener('click', () => history.back());

const tabs = document.querySelectorAll('.tab-btn');
const formLogin = document.getElementById('form-login');
const formSignup = document.getElementById('form-signup');

tabs.forEach(tab => {
    tab.addEventListener('click', () => {
        tabs.forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        const isLogin = tab.dataset.tab === 'login';
        formLogin.hidden = !isLogin;
        formSignup.hidden = isLogin;
    });
});

function showToast(msg) {
    const toast = document.getElementById('toast');
    toast.textContent = msg;
    toast.classList.add('visible');
    setTimeout(() => toast.classList.remove('visible'), 2500);
}

function showError(id, msg) {
    const el = document.getElementById(id);
    el.textContent = msg;
    el.hidden = false;
}

function clearError(id) {
    document.getElementById(id).hidden = true;
}

document.getElementById('login-submit').addEventListener('click', async () => {
    const username = document.getElementById('login-username').value.trim();
    const password = document.getElementById('login-password').value;
    clearError('login-error');

    if (!username || !password) {
        showError('login-error', '아이디와 비밀번호를 입력해주세요.');
        return;
    }

    const btn = document.getElementById('login-submit');
    btn.disabled = true;
    btn.textContent = '로그인 중...';

    let redirecting = false;
    try {
        const res = await fetch('/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password }),
        });
        const data = await res.json();
        if (!res.ok) {
            showError('login-error', data.detail || '로그인에 실패했습니다.');
        } else {
            showToast('로그인 성공!');
            redirecting = true;
            setTimeout(() => { location.href = '/'; }, 800);
        }
    } catch {
        showError('login-error', '서버에 연결할 수 없습니다.');
    } finally {
        if (!redirecting) {
            btn.disabled = false;
            btn.textContent = '로그인';
        }
    }
});

document.getElementById('signup-submit').addEventListener('click', async () => {
    const username = document.getElementById('signup-username').value.trim();
    const name = document.getElementById('signup-name').value.trim();
    const email = document.getElementById('signup-email').value.trim();
    const password = document.getElementById('signup-password').value;
    clearError('signup-error');

    if (!username || !name || !email || !password) {
        showError('signup-error', '모든 항목을 입력해주세요.');
        return;
    }

    const btn = document.getElementById('signup-submit');
    btn.disabled = true;
    btn.textContent = '가입 중...';

    try {
        const res = await fetch('/sign-in', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, name, email, password }),
        });
        const data = await res.json();
        if (!res.ok) {
            showError('signup-error', data.detail || '가입에 실패했습니다.');
        } else {
            showToast('가입 완료! 로그인해주세요.');
            ['signup-username', 'signup-name', 'signup-email', 'signup-password'].forEach(id => {
                document.getElementById(id).value = '';
            });
            document.querySelector('[data-tab="login"]').click();
        }
    } catch {
        showError('signup-error', '서버에 연결할 수 없습니다.');
    } finally {
        btn.disabled = false;
        btn.textContent = '가입하기';
    }
});
