import { useEffect, useRef } from 'react'
import VideoCard from '../../../shared_components/VideoCard.jsx'
import styles from '../style/VideoFeed.module.css'

// videos: 보여줄 영상 배열. onMore: 목록 끝이 보이면 호출(무한 스크롤, 없으면 생략).
export default function VideoFeed({ videos, onMore }) {
  const end = useRef(null)

  useEffect(() => {
    if (!onMore) return
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) onMore()
    })
    observer.observe(end.current)
    return () => observer.disconnect()
  }, [onMore])

  return (
    <>
      <div className={styles.grid}>
        {videos.map((video) => <VideoCard key={video.id} video={video} openInNewTab />)}
      </div>
      {videos.length === 0 && <p>표시할 영상이 없습니다.</p>}
      <div ref={end} className={styles.end} aria-hidden="true" />
    </>
  )
}
