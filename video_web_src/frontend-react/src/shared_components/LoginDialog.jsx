import { useEffect, useId, useRef, useState } from 'react'
import styles from './style/LoginDialog.module.css'

const tabs = [
  { id: 'login', label: '로그인' },
  { id: 'signup', label: '회원가입' },
]

async function readError(response, fallback) {
  const data = await response.json().catch(() => ({}))
  return typeof data.detail === 'string' ? data.detail : fallback
}

export default function LoginDialog({ onClose, onSuccess }) {
  const dialogRef = useRef(null)
  const titleId = useId()
  const [mode, setMode] = useState('login')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  // 가입 직후 로그인 탭으로 돌아올 때 아이디를 미리 채워 둔다.
  const [loginUsername, setLoginUsername] = useState('')

  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  function closeDialog() {
    dialogRef.current.close()
    onClose()
  }

  function switchMode(next) {
    if (pending || next === mode) return
    setMode(next)
    setError('')
    setNotice('')
  }

  async function submit(event, request) {
    event.preventDefault()
    if (pending) return

    setPending(true)
    setError('')
    setNotice('')

    try {
      await request(new FormData(event.currentTarget))
    } catch {
      setError('서버에 연결할 수 없습니다.')
    } finally {
      setPending(false)
    }
  }

  async function login(formData) {
    const username = formData.get('username').trim()
    const password = formData.get('password')
    if (!username || !password) {
      setError('아이디와 비밀번호를 입력해 주세요.')
      return
    }

    const response = await fetch('/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
    if (!response.ok) {
      setError(await readError(response, '로그인에 실패했습니다.'))
      return
    }

    closeDialog()
    onSuccess()
  }

  async function signup(formData) {
    const account = {
      username: formData.get('username').trim(),
      name: formData.get('name').trim(),
      email: formData.get('email').trim(),
      password: formData.get('password'),
    }
    if (Object.values(account).some((value) => !value)) {
      setError('모든 항목을 입력해 주세요.')
      return
    }

    const response = await fetch('/sign-in', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(account),
    })
    if (!response.ok) {
      setError(await readError(response, '가입에 실패했습니다.'))
      return
    }

    setLoginUsername(account.username)
    setMode('login')
    setNotice('가입 완료! 로그인해 주세요.')
  }

  const signingUp = mode === 'signup'

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        if (!pending) closeDialog()
      }}
    >
      <h2 id={titleId} className={styles.title}>계정</h2>

      <div className={styles.tabs} role="tablist" aria-label="계정">
        {tabs.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={mode === id}
            disabled={pending}
            onClick={() => switchMode(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {/* 탭마다 key를 달리해 전환 시 입력값과 브라우저 자동완성 상태를 새로 시작한다. */}
      <form
        key={mode}
        className={styles.form}
        role="tabpanel"
        onSubmit={(event) => submit(event, signingUp ? signup : login)}
      >
        <label className={styles.field}>
          아이디
          <input
            name="username"
            autoComplete={signingUp ? 'off' : 'username'}
            defaultValue={signingUp ? '' : loginUsername}
            required
          />
        </label>

        {signingUp && (
          <>
            <label className={styles.field}>
              이름
              <input name="name" autoComplete="name" required />
            </label>
            <label className={styles.field}>
              이메일
              <input name="email" type="email" autoComplete="email" required />
            </label>
          </>
        )}

        <label className={styles.field}>
          비밀번호
          <input
            name="password"
            type="password"
            autoComplete={signingUp ? 'new-password' : 'current-password'}
            autoFocus={!signingUp && Boolean(loginUsername)}
            required
          />
        </label>

        {notice && <p className={styles.notice} role="status">{notice}</p>}
        {error && <p className={styles.error} role="alert">{error}</p>}

        <div className={styles.actions}>
          <button type="button" onClick={closeDialog} disabled={pending}>닫기</button>
          <button type="submit" disabled={pending}>
            {signingUp
              ? (pending ? '가입 중…' : '가입하기')
              : (pending ? '로그인 중…' : '로그인')}
          </button>
        </div>
      </form>
    </dialog>
  )
}
