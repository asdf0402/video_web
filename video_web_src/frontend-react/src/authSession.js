// 공용 인증 헬퍼 — 기존 authfetch.js + auth.js의 상태 동기화 부분을 옮긴 것.
//
// refresh 토큰은 서버에서 회전(rotate)되는 1회용이라, 동시에 난 401 두 개가 각자
// /refresh를 부르면 늦은 쪽이 이미 소비된 토큰으로 401을 받아 정상 세션인데도
// 로그아웃처럼 보인다. 진행 중인 refresh Promise를 공유(single-flight)해
// 앱 전체에서 /refresh가 한 번만 나가게 한다.
let refreshRequest
let sessionRequest

function refreshOnce() {
  refreshRequest ??= fetch('/refresh', { method: 'POST' }).finally(() => {
    refreshRequest = undefined
  })
  return refreshRequest
}

/** fetch와 같지만 401이면 /refresh 후 한 번 재시도한다. */
export async function authFetch(url, options) {
  let response = await fetch(url, options)
  if (response.status === 401) {
    const refresh = await refreshOnce()
    if (refresh.ok) response = await fetch(url, options)
  }
  return response
}

/** 로그인 사용자 정보(MeOut) 또는 비로그인이면 null. 동시 호출은 요청 하나를 공유한다. */
export function getSession() {
  sessionRequest ??= readSession().finally(() => {
    sessionRequest = undefined
  })
  return sessionRequest
}

async function readSession() {
  const response = await authFetch('/me')
  return response.ok ? response.json() : null
}

export async function getSessionUsername() {
  return (await getSession())?.username ?? null
}

/** 쿠키 삭제 + 서버측 refresh 세션 폐기. 네트워크 실패여도 화면은 로그아웃 상태로 돌린다. */
export async function logout() {
  try {
    await fetch('/logout', { method: 'POST' })
  } catch {
    // 서버에 닿지 못해도 사용자가 의도한 건 로그아웃이므로 무시한다.
  }
}
