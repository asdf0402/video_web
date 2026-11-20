import { Link } from 'react-router'
import styles from './Header.module.css'

export default function Header() {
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

      <button className={styles.login} type="button" disabled>
        로그인
      </button>
    </header>
  )
}
