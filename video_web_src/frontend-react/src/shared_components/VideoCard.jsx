import { Link } from 'react-router'
import styles from './style/VideoCard.module.css'

function formatViews(value) {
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

function formatRelativeTime(value) {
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

function formatDuration(value) {
  const seconds = Math.max(0, Math.floor(Number(value) || 0))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remainder = String(seconds % 60).padStart(2, '0')

  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, '0')}:${remainder}`
    : `${minutes}:${remainder}`
}

export default function VideoCard({ video, openInNewTab = false }) {
  const uploaded = formatRelativeTime(video.uploaded_at)
  const details = [formatViews(video.views), uploaded].filter(Boolean).join(' · ')

  const avatar = video.channel_avatar
    ? <img className={styles.avatar} src={video.channel_avatar} alt="" loading="lazy" />
    : <span className={styles.avatar} aria-hidden="true" />

  return (
    <article className={styles.card}>
      <div className={styles.thumbnail}>
        {video.thumbnail_url && <img src={video.thumbnail_url} alt="" loading="lazy" />}
        {video.duration_sec != null && (
          <span className={styles.duration}>{formatDuration(video.duration_sec)}</span>
        )}
      </div>

      <div className={styles.metadata}>
        {video.channel_name && (
          video.channel_id == null ? avatar : (
            <Link
              className={styles.avatarLink}
              to={`/channel/${encodeURIComponent(video.channel_id)}`}
              aria-label={`${video.channel_name} 채널로 이동`}
            >
              {avatar}
            </Link>
          )
        )}

        <div className={styles.info}>
          {video.id == null ? (
            <span className={styles.title}>{video.title}</span>
          ) : (
            <Link
              className={styles.videoLink}
              to={`/video/${encodeURIComponent(video.id)}`}
              target={openInNewTab ? '_blank' : undefined}
              rel={openInNewTab ? 'noopener' : undefined}
            >
              <span className={styles.title}>{video.title}</span>
            </Link>
          )}
          {video.channel_name && <span className={styles.details}>{video.channel_name}</span>}
          <span className={styles.details}>{details}</span>
        </div>
      </div>
    </article>
  )
}
