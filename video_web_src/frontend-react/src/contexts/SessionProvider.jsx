import { useCallback, useEffect, useMemo, useState } from 'react'
import { getSession, logout } from '../authSession.js'
import LoginDialog from '../shared_components/LoginDialog.jsx'
import { SessionContext } from './session.js'

// 세션 상태와 로그인 모달을 앱 전체에서 하나만 둔다. 어느 화면에서든 useSession()으로 쓴다.
export default function SessionProvider({ children }) {
  const [account, setAccount] = useState(undefined)
  const [loginOpen, setLoginOpen] = useState(false)

  const reload = useCallback(async () => {
    const next = await getSession().catch(() => null)
    setAccount(next)
    return next
  }, [])

  useEffect(() => {
    let active = true
    getSession().catch(() => null).then((next) => {
      if (active) setAccount(next)
    })
    return () => {
      active = false
    }
  }, [])

  const signOut = useCallback(async () => {
    await logout()
    setAccount(null)
  }, [])

  const updateAccount = useCallback((patch) => {
    setAccount((current) => current && { ...current, ...patch })
  }, [])

  const openLogin = useCallback(() => setLoginOpen(true), [])

  const requireLogin = useCallback(() => {
    if (account) return true
    // 세션 확인 중(undefined)에는 모달을 띄우지 않는다 — 곧 결과가 나온다.
    if (account === null) setLoginOpen(true)
    return false
  }, [account])

  const value = useMemo(
    () => ({ account, reload, signOut, updateAccount, openLogin, requireLogin }),
    [account, reload, signOut, updateAccount, openLogin, requireLogin],
  )

  return (
    <SessionContext.Provider value={value}>
      {children}
      {loginOpen && <LoginDialog onClose={() => setLoginOpen(false)} onSuccess={reload} />}
    </SessionContext.Provider>
  )
}
