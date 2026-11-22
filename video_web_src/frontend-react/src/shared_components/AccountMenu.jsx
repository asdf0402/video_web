import { useEffect, useId, useRef, useState } from 'react'
import styles from './style/AccountMenu.module.css'

function Avatar({ account, className }) {
  return account.avatar_url
    ? <img className={className} src={account.avatar_url} alt="" />
    : <span className={className} aria-hidden="true">{account.username[0]?.toUpperCase()}</span>
}

// 헤더 우측 아바타 버튼 + 드롭다운. 동작(이동·로그아웃 등)은 Header가 onAction으로 받는다.
export default function AccountMenu({ account, onAction }) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef(null)
  const buttonRef = useRef(null)
  const menuId = useId()

  useEffect(() => {
    if (!open) return

    function handlePointer(event) {
      if (!rootRef.current.contains(event.target)) setOpen(false)
    }
    function handleKey(event) {
      if (event.key !== 'Escape') return
      setOpen(false)
      buttonRef.current.focus()
    }

    document.addEventListener('pointerdown', handlePointer)
    document.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('pointerdown', handlePointer)
      document.removeEventListener('keydown', handleKey)
    }
  }, [open])

  function select(action) {
    setOpen(false)
    onAction(action)
  }

  const items = [
    { action: 'channel', label: account.channel_id ? '내 채널' : '채널 만들기' },
    { action: 'settings', label: '설정' },
    { action: 'switch', label: '다른 계정으로 전환' },
  ]

  return (
    <div ref={rootRef} className={styles.root}>
      <button
        ref={buttonRef}
        className={styles.trigger}
        type="button"
        aria-label={`${account.username} 계정 메뉴`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        title={account.username}
        onClick={() => setOpen((value) => !value)}
      >
        <Avatar account={account} className={styles.avatar} />
      </button>

      {open && (
        <div id={menuId} className={styles.menu} role="menu" aria-label="계정 메뉴">
          <div className={styles.profile}>
            <Avatar account={account} className={styles.avatar} />
            <div className={styles.info}>
              <span className={styles.name}>{account.name || account.username}</span>
              {account.email && <span className={styles.email}>{account.email}</span>}
            </div>
          </div>
          <hr className={styles.divider} />
          {items.map(({ action, label }) => (
            <button key={action} className={styles.item} type="button" role="menuitem" onClick={() => select(action)}>
              {label}
            </button>
          ))}
          <hr className={styles.divider} />
          <button className={`${styles.item} ${styles.danger}`} type="button" role="menuitem" onClick={() => select('logout')}>
            로그아웃
          </button>
        </div>
      )}
    </div>
  )
}
