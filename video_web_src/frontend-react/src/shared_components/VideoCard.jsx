import { Link } from 'react-router'
import { formatDuration, formatRelativeTime, formatViews } from '../utils/format.js'
import styles from './style/VideoCard.module.css'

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
