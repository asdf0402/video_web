import { createContext, useContext } from 'react'

export const SessionContext = createContext(null)

/**
 * 앱 전역 로그인 세션.
 * - account: undefined = 확인 중, null = 비로그인, object = /me 응답(MeOut)
 * - reload(): /me를 다시 읽는다(로그인 직후 등)
 * - signOut(): 로그아웃 후 비로그인 상태로
 * - updateAccount(patch): 서버 응답으로 이미 아는 변경을 반영(채널 생성 등)
 * - openLogin(): 로그인 모달을 연다
 * - requireLogin(): 로그인 상태면 true, 아니면 로그인 모달을 열고 false
 *   — 좋아요·구독·저장처럼 로그인이 필요한 버튼에서 먼저 호출한다.
 *   API가 401을 돌려줬을 때(세션 만료)도 openLogin()으로 같은 모달을 띄운다.
 */
export function useSession() {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession은 SessionProvider 안에서만 쓸 수 있습니다.')
  return session
}
