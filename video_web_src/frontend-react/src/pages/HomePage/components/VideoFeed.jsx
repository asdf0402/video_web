import { useEffect, useRef } from 'react'
import VideoCard from '../../../shared_components/VideoCard.jsx'
import styles from '../style/VideoFeed.module.css'

export default function VideoFeed({ feed, onMore }) {
  const end = useRef(null)
  const { videos, status, hasMore } = feed

  useEffect(() => {
    if (status !== 'ready' || !hasMore) return
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) onMore()
    })
    observer.observe(end.current)
    return () => observer.disconnect()
  }, [status, hasMore, onMore])

  return (
    <>
      <div className={styles.grid}>
        {videos.map((video) => <VideoCard key={video.id} video={video} openInNewTab />)}
      </div>
      {(status === 'idle' || status === 'loading') && <p role="status">영상을 불러오는 중…</p>}
      {status === 'ready' && videos.length === 0 && <p>표시할 영상이 없습니다.</p>}
      {status === 'error' && (
        <div>
          <p role="alert">영상을 불러오지 못했어요.</p>
          <button type="button" onClick={onMore}>다시 시도</button>
        </div>
      )}
      <div ref={end} className={styles.end} aria-hidden="true" />
    </>
  )
}
