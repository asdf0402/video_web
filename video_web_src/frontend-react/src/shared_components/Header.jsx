import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { getSession, logout } from '../authSession.js'
import AccountMenu from './AccountMenu.jsx'
import ChannelCreateDialog from './ChannelCreateDialog.jsx'
import LoginDialog from './LoginDialog.jsx'
import styles from './style/Header.module.css'

// onSessionChange에는 아이디(비로그인 null)만 넘긴다 — 페이지는 로그인 여부만 알면 된다.
export default function Header({ onSessionChange }) {
  const navigate = useNavigate()
  // undefined = 확인 중, null = 비로그인, object = /me 응답(MeOut)
  const [account, setAccount] = useState(undefined)
  const [dialog, setDialog] = useState(null)

  const applySession = useCallback((next) => {
    setAccount(next)
    onSessionChange?.(next?.username ?? null)
  }, [onSessionChange])

  const reloadSession = useCallback(async () => {
    applySession(await getSession().catch(() => null))
  }, [applySession])

  useEffect(() => {
    let active = true

    getSession().catch(() => null).then((next) => {
      if (active) applySession(next)
    })

    return () => {
      active = false
    }
  }, [applySession])

  async function handleAction(action) {
    if (action === 'channel') {
      if (account.channel_id) navigate(`/channel/${encodeURIComponent(account.channel_id)}`)
      else setDialog('channel')
    } else if (action === 'settings') {
      navigate('/setting')
    } else if (action === 'switch' || action === 'logout') {
      await logout()
      applySession(null)
      if (action === 'switch') setDialog('login')
    }
  }

  function handleChannelCreated(channel) {
    setDialog(null)
    // 헤더 메뉴가 「내 채널」로 바뀌도록 세션도 갱신해 둔다.
    setAccount((current) => current && { ...current, channel_id: channel.id })
    navigate(`/channel/${encodeURIComponent(channel.id)}`)
  }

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

      {account ? (
        <AccountMenu account={account} onAction={handleAction} />
      ) : (
        <button
          className={styles.login}
          type="button"
          aria-haspopup="dialog"
          disabled={account === undefined}
          onClick={() => setDialog('login')}
        >
          로그인
        </button>
      )}

      {dialog === 'login' && (
        <LoginDialog onClose={() => setDialog(null)} onSuccess={reloadSession} />
      )}
      {dialog === 'channel' && account && (
        <ChannelCreateDialog
          account={account}
          onClose={() => setDialog(null)}
          onCreated={handleChannelCreated}
        />
      )}
    </header>
  )
}
