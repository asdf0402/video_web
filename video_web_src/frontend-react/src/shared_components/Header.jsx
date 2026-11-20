import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { getSessionUsername } from '../authSession.js'
import LoginDialog from './LoginDialog.jsx'
import styles from './style/Header.module.css'

export default function Header({ onSessionChange }) {
  const [username, setUsername] = useState(undefined)
  const [loginOpen, setLoginOpen] = useState(false)
  const updateSession = useCallback((account) => {
    setUsername(account)
    onSessionChange?.(account)
  }, [onSessionChange])

  useEffect(() => {
    let active = true

    getSessionUsername().catch(() => null).then((account) => {
      if (active) updateSession(account)
    })

    return () => {
      active = false
    }
  }, [updateSession])

  return (
    <header className={styles.header}>
      <Link className={styles.brand} to="/">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="m10 8 6 4-6 4V8z" />
          <rect x="2" y="4" width="20" height="16" rx="3" />
        </svg>
        <span>video_web</span>
      </Link>

      <div className={styles.search}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="11" cy="11" r="8" />
          <path d="m21 21-4.3-4.3" />
        </svg>
        <input type="search" aria-label="검색" placeholder="검색..." />
      </div>

      {username ? (
        <span className={styles.account} role="status" title={username}>{username}</span>
      ) : (
        <button
          className={styles.login}
          type="button"
          aria-haspopup="dialog"
          disabled={username === undefined}
          onClick={() => setLoginOpen(true)}
        >
          로그인
        </button>
      )}

      {loginOpen && (
        <LoginDialog onClose={() => setLoginOpen(false)} onSuccess={updateSession} />
      )}
    </header>
  )
}
