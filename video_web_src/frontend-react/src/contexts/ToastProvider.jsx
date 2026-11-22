import { useCallback, useEffect, useState } from 'react'
import { ToastContext } from './toast.js'
import styles from './style/Toast.module.css'

const DURATION_MS = 3000

export default function ToastProvider({ children }) {
  // id는 같은 문구를 연달아 띄워도 타이머가 새로 시작되도록 구분하는 값이다.
  const [toast, setToast] = useState(null)

  const showToast = useCallback((message) => {
    setToast({ id: Date.now(), message })
  }, [])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), DURATION_MS)
    return () => clearTimeout(timer)
  }, [toast])

  return (
    <ToastContext.Provider value={showToast}>
      {children}
      {/* 스크린리더가 문구를 읽도록 status 영역은 항상 두고 내용만 바꾼다. */}
      <div className={styles.region} role="status" aria-live="polite">
        {toast && <div key={toast.id} className={styles.toast}>{toast.message}</div>}
      </div>
    </ToastContext.Provider>
  )
}
