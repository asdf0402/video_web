import { createContext, useContext } from 'react'

export const ToastContext = createContext(null)

/** 화면 하단에 잠깐 뜨는 알림. showToast('저장했습니다.') */
export function useToast() {
  const showToast = useContext(ToastContext)
  if (!showToast) throw new Error('useToast는 ToastProvider 안에서만 쓸 수 있습니다.')
  return showToast
}
