import { useEffect, useId, useRef, useState } from 'react'
import styles from './style/LoginDialog.module.css'

export default function LoginDialog({ onClose, onSuccess }) {
  const dialogRef = useRef(null)
  const titleId = useId()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  function closeDialog() {
    dialogRef.current.close()
    onClose()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (pending) return

    const formData = new FormData(event.currentTarget)
    const username = formData.get('username').trim()
    const password = formData.get('password')

    if (!username) {
      setError('아이디를 입력해 주세요.')
      return
    }

    setPending(true)
    setError('')

    try {
      const response = await fetch('/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })

      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        setError(typeof data.detail === 'string' ? data.detail : '로그인에 실패했습니다.')
        return
      }

      const account = await response.json()
      closeDialog()
      onSuccess(account.username)
    } catch {
      setError('서버에 연결할 수 없습니다.')
    } finally {
      setPending(false)
    }
  }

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
      <h2 id={titleId}>로그인</h2>
      <form className={styles.form} onSubmit={handleSubmit}>
        <label className={styles.field}>
          아이디
          <input name="username" autoComplete="username" required />
        </label>

        <label className={styles.field}>
          비밀번호
          <input name="password" type="password" autoComplete="current-password" required />
        </label>

        {error && <p className={styles.error} role="alert">{error}</p>}

        <div className={styles.actions}>
          <button type="button" onClick={closeDialog} disabled={pending}>닫기</button>
          <button type="submit" disabled={pending}>
            {pending ? '로그인 중…' : '로그인'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
