// 화면 표시용 포맷 함수 — 영상 카드, 플레이어, 라이브러리, 채널 소개 등에서 함께 쓴다.

export function formatViews(value) {
  const views = Number(value) || 0
  let count

  if (views >= 100_000_000) {
    const amount = views / 100_000_000
    count = `${Number.isInteger(amount) ? amount : amount.toFixed(1)}억`
  } else if (views >= 10_000) {
    const amount = views / 10_000
    count = `${Number.isInteger(amount) ? amount : amount.toFixed(1)}만`
  } else {
    count = views.toLocaleString('ko-KR')
  }

  return `조회수 ${count}회`
}

export function formatRelativeTime(value) {
  if (!value) return ''
  const uploadedAt = new Date(value).getTime()
  if (Number.isNaN(uploadedAt)) return ''

  const seconds = Math.max(0, Math.floor((Date.now() - uploadedAt) / 1000))
  if (seconds < 60) return '방금 전'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes}분 전`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}시간 전`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days}일 전`
  if (days < 30) return `${Math.floor(days / 7)}주 전`
  if (days < 365) return `${Math.floor(days / 30)}개월 전`
  return `${Math.floor(days / 365)}년 전`
}

export function formatDuration(value) {
  const seconds = Math.max(0, Math.floor(Number(value) || 0))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remainder = String(seconds % 60).padStart(2, '0')

  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, '0')}:${remainder}`
    : `${minutes}:${remainder}`
}
