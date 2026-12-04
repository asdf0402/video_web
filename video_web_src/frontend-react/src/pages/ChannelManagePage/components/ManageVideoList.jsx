import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import { fetchChannel } from '../../ChannelPage/channel.js'
import { VISIBILITY_OPTIONS } from '../visibility.js'
import VideoEditDialog from './VideoEditDialog.jsx'
import styles from '../style/ManageVideoList.module.css'

const POLL_INTERVAL_MS = 10_000

const STATUS_BADGE = {
  processing: { label: '처리 중', className: 'processing' },
  failed: { label: '변환 실패', className: 'failed' },
}

// 공개 영상은 배지를 달지 않고, 일부공개·비공개만 표시한다.
const VISIBILITY_LABEL = Object.fromEntries(
  VISIBILITY_OPTIONS.filter(({ value }) => value !== 'public').map(({ value, label }) => [value, label]),
)

// 내 동영상 — 채널 응답의 첫 페이지로 시작해 「더 보기」로 다음 페이지를 이어 받는다.
// 소유자에게는 비공개·처리 중·실패 영상도 모두 온다.
export default function ManageVideoList({ channelId, initial, onChanged }) {
  const { openLogin } = useSession()
  const showToast = useToast()
  const [videos, setVideos] = useState(initial.videos)
  const [total, setTotal] = useState(initial.total)
  const [loadedPages, setLoadedPages] = useState(1)
  const [loadingMore, setLoadingMore] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deletingId, setDeletingId] = useState(null)

  const processing = videos.some((video) => video.status === 'processing')

  // 처리 중인 영상이 있으면 지금까지 받은 페이지를 주기적으로 다시 받아 상태를 갱신한다.
  useEffect(() => {
    if (!processing) return
    const timer = setInterval(async () => {
      try {
        const pages = await Promise.all(
          Array.from({ length: loadedPages }, (_, index) => fetchChannel(channelId, index + 1)),
        )
        setVideos(pages.flatMap((page) => page.videos))
        setTotal(pages[0].total)
      } catch {
        // 다음 주기에 다시 시도한다.
      }
    }, POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [processing, loadedPages, channelId])

  async function loadMore() {
    if (loadingMore) return
    setLoadingMore(true)
    try {
      const data = await fetchChannel(channelId, loadedPages + 1)
      setVideos((current) => {
        const seen = new Set(current.map((video) => video.id))
        return [...current, ...data.videos.filter((video) => !seen.has(video.id))]
      })
      setTotal(data.videos.length === 0 ? videos.length : data.total)
      setLoadedPages((page) => page + 1)
    } catch {
      showToast('영상 목록을 더 불러오지 못했습니다.')
    } finally {
      setLoadingMore(false)
    }
  }

  async function remove(video) {
    if (deletingId || !window.confirm(`«${video.title}»을(를) 삭제할까요? 되돌릴 수 없습니다.`)) return
    setDeletingId(video.id)
    try {
      const response = await authFetch(`/video/${encodeURIComponent(video.id)}`, { method: 'DELETE' })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Delete failed')
      showToast('삭제되었습니다.')
      onChanged()
    } catch {
      showToast('삭제에 실패했습니다.')
    } finally {
      setDeletingId(null)
    }
  }

  if (videos.length === 0) return <p className={styles.empty}>아직 업로드한 영상이 없습니다.</p>

  return (
    <>
      <ul className={styles.list}>
        {videos.map((video) => {
          const ready = video.status === 'ready'
          const badge = STATUS_BADGE[video.status]
          const visibility = VISIBILITY_LABEL[video.visibility]
          return (
            <li key={video.id} className={styles.row}>
              <Link className={styles.thumb} to={`/video/${encodeURIComponent(video.id)}`} tabIndex={-1} aria-hidden="true">
                {video.thumbnail_url && <img src={video.thumbnail_url} alt="" loading="lazy" />}
              </Link>
              <div className={styles.info}>
                <div className={styles.titleRow}>
                  <Link className={styles.title} to={`/video/${encodeURIComponent(video.id)}`}>{video.title}</Link>
                  {badge && <span className={`${styles.badge} ${styles[badge.className]}`}>{badge.label}</span>}
                  {visibility && <span className={styles.badge}>{visibility}</span>}
                </div>
                <div className={styles.meta}>
                  {video.uploaded_at ? `${new Date(video.uploaded_at).toLocaleDateString('ko-KR')} 업로드` : ''}
                </div>
              </div>
              {/* 좋아요·댓글 수는 채널 응답에 없고, 처리 중·실패 영상은 조회수도 의미가 없어 «—»로 둔다. */}
              <div className={styles.stats}>
                <span>{ready ? (video.views ?? 0).toLocaleString('ko-KR') : '—'}<small>조회</small></span>
                <span>—<small>좋아요</small></span>
                <span>—<small>댓글</small></span>
              </div>
              <div className={styles.actions}>
                <button
                  className={styles.button}
                  type="button"
                  aria-label={`${video.title} 수정`}
                  onClick={() => setEditing(video)}
                >
                  수정
                </button>
                <button
                  className={`${styles.button} ${styles.danger}`}
                  type="button"
                  aria-label={`${video.title} 삭제`}
                  disabled={deletingId === video.id}
                  onClick={() => remove(video)}
                >
                  삭제
                </button>
              </div>
            </li>
          )
        })}
      </ul>

      {videos.length < total && (
        <button className={styles.more} type="button" disabled={loadingMore} onClick={loadMore}>
          {loadingMore ? '불러오는 중…' : '더 보기'}
        </button>
      )}

      {editing && (
        <VideoEditDialog
          video={editing}
          onClose={() => setEditing(null)}
          onSaved={(updated) => {
            setEditing(null)
            setVideos((current) => current.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)))
            showToast('수정되었습니다.')
          }}
        />
      )}
    </>
  )
}
