import { useCallback, useEffect, useRef, useState } from 'react'
import VideoCard from '../../../shared_components/VideoCard.jsx'
import { fetchChannel } from '../channel.js'
import styles from '../style/ChannelVideos.module.css'

// 동영상 탭 — 첫 페이지는 채널 응답에 담겨 오므로 바로 그리고, 2페이지부터 스크롤 끝에서 이어 받는다.
// 채널 화면이라 카드의 채널 아바타·이름 줄은 생략된다(응답에 channel_name이 없음).
export default function ChannelVideos({ channelId, initial }) {
  const [videos, setVideos] = useState(initial.videos)
  const [total, setTotal] = useState(initial.total)
  const [nextPage, setNextPage] = useState(2)
  // status: 'idle' | 'loading' | 'error'
  const [status, setStatus] = useState('idle')
  const endRef = useRef(null)
  const loading = useRef(false)

  const hasMore = videos.length < total

  const loadMore = useCallback(async () => {
    if (loading.current || !hasMore) return
    loading.current = true
    setStatus('loading')
    try {
      const data = await fetchChannel(channelId, nextPage)
      setVideos((current) => {
        const seen = new Set(current.map((video) => video.id))
        return [...current, ...data.videos.filter((video) => !seen.has(video.id))]
      })
      // 빈 페이지가 오면 더 이상 받을 영상이 없다(그 사이 삭제 등) — 무한 요청을 막는다.
      setTotal(data.videos.length === 0 ? 0 : data.total)
      setNextPage((page) => page + 1)
      setStatus('idle')
    } catch {
      setStatus('error')
    } finally {
      loading.current = false
    }
  }, [channelId, nextPage, hasMore])

  useEffect(() => {
    if (!hasMore || status !== 'idle') return
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) loadMore()
    })
    observer.observe(endRef.current)
    return () => observer.disconnect()
  }, [hasMore, status, loadMore])

  if (videos.length === 0) {
    return <p className={styles.empty}>아직 올린 영상이 없습니다.</p>
  }

  return (
    <>
      <div className={styles.grid}>
        {videos.map((video) => <VideoCard key={video.id} video={video} />)}
      </div>
      {status === 'loading' && <p className={styles.status} role="status">영상을 불러오는 중…</p>}
      {status === 'error' && (
        <div className={styles.status}>
          <p role="alert">영상을 불러오지 못했어요.</p>
          <button type="button" onClick={loadMore}>다시 시도</button>
        </div>
      )}
      <div ref={endRef} className={styles.end} aria-hidden="true" />
    </>
  )
}
