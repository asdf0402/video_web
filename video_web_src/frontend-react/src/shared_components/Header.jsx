import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useSession } from '../contexts/session.js'
import AccountMenu from './AccountMenu.jsx'
import ChannelCreateDialog from './ChannelCreateDialog.jsx'
import styles from './style/Header.module.css'

// 세션 상태와 로그인 모달은 SessionProvider가 들고 있고, 헤더는 그것을 보여주고 조작만 한다.
export default function Header() {
  const navigate = useNavigate()
  const { account, signOut, updateAccount, openLogin } = useSession()
  const [channelDialogOpen, setChannelDialogOpen] = useState(false)

  async function handleAction(action) {
    if (action === 'channel') {
      if (account.channel_id) navigate(`/channel/${encodeURIComponent(account.channel_id)}`)
      else setChannelDialogOpen(true)
    } else if (action === 'settings') {
      navigate('/setting')
    } else if (action === 'switch' || action === 'logout') {
      await signOut()
      if (action === 'switch') openLogin()
    }
  }

  function handleChannelCreated(channel) {
    setChannelDialogOpen(false)
    // 헤더 메뉴가 「내 채널」로 바뀌도록 세션도 갱신해 둔다.
    updateAccount({ channel_id: channel.id })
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
          onClick={openLogin}
        >
          로그인
        </button>
      )}

      {channelDialogOpen && account && (
        <ChannelCreateDialog
          account={account}
          onClose={() => setChannelDialogOpen(false)}
          onCreated={handleChannelCreated}
        />
      )}
    </header>
  )
}
