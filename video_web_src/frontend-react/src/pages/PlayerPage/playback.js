// 재생 데이터(GET /video/{id}) 헬퍼 — 페이지 로드, URL 만료 복구, 처리 상태 폴링이 함께 쓴다.
import { authFetch } from '../../authSession.js'

/**
 * @param {string} videoId
 * @param {{ count?: boolean, signal?: AbortSignal }} options
 *   count=false(기본): 새 시청으로 세지 않는 재조회(count=0) — 조회수·시청 기록을 남기지 않는다.
 */
export async function fetchPlayback(videoId, { count = false, signal } = {}) {
  const query = count ? '' : '?count=0'
  // 같은 경로가 화면(HTML)도 주므로 Accept로 JSON을 요청한다. 로그인 사용자는 좋아요·이어보기
  // 정보가 달라지므로 만료된 access 토큰은 갱신 후 다시 받는다(authFetch).
  const response = await authFetch(`/video/${encodeURIComponent(videoId)}${query}`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    const error = new Error('Playback request failed')
    error.status = response.status
    throw error
  }
  return response.json()
}

// 설정 화면이 localStorage `vw_settings`에 저장한 재생 설정 — 화질("1080p")·속도("1.25×").
export function readPlaybackSettings() {
  try {
    const settings = JSON.parse(localStorage.getItem('vw_settings') || '{}')
    const speed = Number.parseFloat(settings.speed)
    const match = /^(\d{3,4})p$/.exec(String(settings.quality || '').trim())
    return {
      speed: Number.isFinite(speed) && speed > 0 ? speed : null,
      quality: match ? Number(match[1]) : null,
    }
  } catch {
    return { speed: null, quality: null }
  }
}

/**
 * 시작 화질을 고른다. 선호 화질이 있으면 그 이하 중 가장 높은 화질(없으면 가장 낮은 화질),
 * 없으면("자동") 서버 기본값(default_url, 보통 가장 높은 화질).
 * qualities는 서버가 높은 화질부터 내려준다.
 */
export function pickInitialSource(playback, preferredResolution) {
  const qualities = playback.qualities ?? []
  if (preferredResolution && qualities.length) {
    const preferred = qualities.find((quality) => quality.resolution <= preferredResolution)
      ?? qualities[qualities.length - 1]
    return { url: preferred.url, resolution: preferred.resolution }
  }
  const first = qualities[0]
  const url = playback.default_url ?? first?.url ?? null
  const resolution = qualities.find((quality) => quality.url === url)?.resolution ?? first?.resolution ?? null
  return { url, resolution }
}
