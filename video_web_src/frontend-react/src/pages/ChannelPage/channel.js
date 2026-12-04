// 채널 데이터(GET /channel/{id}) 헬퍼 — 첫 화면과 동영상 탭 무한 스크롤이 함께 쓴다.
import { authFetch } from '../../authSession.js'

/**
 * 채널 상세 + 동영상 한 페이지(12개). 같은 경로가 화면(HTML)도 주므로 Accept로 JSON을 요청한다.
 * 소유자 여부·구독 여부가 로그인에 따라 달라지므로 만료된 토큰은 갱신 후 다시 받는다(authFetch).
 */
export async function fetchChannel(channelId, page = 1, { signal } = {}) {
  const response = await authFetch(`/channel/${encodeURIComponent(channelId)}?page=${page}`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    const error = new Error('Channel request failed')
    error.status = response.status
    throw error
  }
  return response.json()
}
