import { useEffect, useState } from 'react'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import VideoCard from '../../../shared_components/VideoCard.jsx'
import styles from '../style/PlaylistDetail.module.css'

// 재생목록 상세 — 주소는 /playlist/:id 이지만 홈 안(하단 내비 유지)에서 보여준다.
// 비공개 재생목록은 소유자가 아니면 서버가 404를 준다.
export default function PlaylistDetail({ playlistId, onBack, onDeleted }) {
  const { account, openLogin } = useSession()
  const showToast = useToast()
  // status: 'loading' | 'ready' | 'missing' | 'error'
  const [state, setState] = useState({ playlistId, status: 'loading', playlist: null })
  const [busy, setBusy] = useState(false)

  // 다른 재생목록으로 이동하면 이전 결과를 보여주지 않는다(렌더 중 파생 — effect에서 setState하지 않음).
  const current = state.playlistId === playlistId ? state : { playlistId, status: 'loading', playlist: null }
  const { status, playlist } = current

  useEffect(() => {
    // 세션 확인이 끝난 뒤에 불러와야 비공개 재생목록을 소유자에게 보여줄 수 있다.
    if (account === undefined) return
    const controller = new AbortController()
    const { signal } = controller

    authFetch(`/playlist/${encodeURIComponent(playlistId)}`, {
      headers: { Accept: 'application/json' },
      signal,
    })
      .then(async (response) => {
        if (response.status === 404 || response.status === 422) {
          setState({ playlistId, status: 'missing', playlist: null })
          return
        }
        if (!response.ok) throw new Error('Playlist request failed')
        setState({ playlistId, status: 'ready', playlist: await response.json() })
      })
      .catch(() => {
        if (!signal.aborted) setState({ playlistId, status: 'error', playlist: null })
      })

    return () => controller.abort()
  }, [playlistId, account])

  useEffect(() => {
    if (!playlist) return
    const previous = document.title
    document.title = `${playlist.name} - video_web`
    return () => {
      document.title = previous
    }
  }, [playlist])

  async function removeVideo(video) {
    if (busy) return
    setBusy(true)
    try {
      const response = await authFetch(
        `/playlist/${encodeURIComponent(playlistId)}/video/${encodeURIComponent(video.id)}`,
        { method: 'DELETE' },
      )
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Remove failed')
      const { video_count: videoCount } = await response.json()
      setState((previous) => ({
        ...previous,
        playlist: {
          ...previous.playlist,
          video_count: videoCount,
          videos: previous.playlist.videos.filter((item) => item.id !== video.id),
        },
      }))
    } catch {
      showToast('영상을 제거하지 못했습니다.')
    } finally {
      setBusy(false)
    }
  }

  async function deletePlaylist() {
    if (busy || !window.confirm('재생목록을 삭제할까요? 담긴 영상 자체는 삭제되지 않습니다.')) return
    setBusy(true)
    try {
      const response = await authFetch(`/playlist/${encodeURIComponent(playlistId)}`, { method: 'DELETE' })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Delete failed')
      showToast('재생목록을 삭제했습니다.')
      onDeleted()
    } catch {
      showToast('재생목록을 삭제하지 못했습니다.')
    } finally {
      setBusy(false)
    }
  }

  const backButton = (
    <button className={styles.back} type="button" onClick={onBack}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>
      라이브러리
    </button>
  )

  if (status !== 'ready') {
    return (
      <main className={styles.main}>
        {backButton}
        {status === 'loading' && <p role="status">재생목록을 불러오는 중…</p>}
        {status === 'missing' && <p className={styles.message}>재생목록을 찾을 수 없습니다.</p>}
        {status === 'error' && <p className={styles.message} role="alert">재생목록을 불러오지 못했습니다.</p>}
      </main>
    )
  }

  return (
    <main className={styles.main}>
      {backButton}
      <div className={styles.head}>
        <h1>{playlist.name}</h1>
        <span className={styles.meta}>
          {playlist.is_public ? '공개' : '비공개'} · {playlist.video_count}개 영상
        </span>
        {playlist.is_owner && (
          <button className={styles.deletePlaylist} type="button" disabled={busy} onClick={deletePlaylist}>
            재생목록 삭제
          </button>
        )}
      </div>

      {playlist.videos.length > 0 ? (
        <div className={styles.grid}>
          {playlist.videos.map((video) => (
            <VideoCard
              key={video.id}
              video={video}
              openInNewTab
              action={playlist.is_owner && (
                <button
                  className={styles.remove}
                  type="button"
                  aria-label={`${video.title} 재생목록에서 제거`}
                  disabled={busy}
                  onClick={() => removeVideo(video)}
                >
                  제거
                </button>
              )}
            />
          ))}
        </div>
      ) : (
        <p className={styles.message}>재생목록에 담긴 영상이 없습니다.</p>
      )}
    </main>
  )
}
