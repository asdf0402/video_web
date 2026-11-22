import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import styles from '../style/ChannelPlaylists.module.css'

// 재생목록 탭 — 채널 소유자의 공개 재생목록. 탭을 처음 열 때 그려지며(lazy) 그때 한 번 불러온다.
export default function ChannelPlaylists({ channelId }) {
  // status: 'loading' | 'ready' | 'error'
  const [state, setState] = useState({ status: 'loading', playlists: [] })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    fetch(`/channel/${encodeURIComponent(channelId)}/playlists`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error('Playlists request failed')
        setState({ status: 'ready', playlists: (await response.json()).playlists })
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ status: 'error', playlists: [] })
      })
    return () => controller.abort()
  }, [channelId, attempt])

  if (state.status === 'loading') return <p className={styles.message} role="status">재생목록을 불러오는 중…</p>
  if (state.status === 'error') {
    return (
      <div className={styles.message}>
        <p role="alert">재생목록을 불러올 수 없습니다.</p>
        <button
          type="button"
          onClick={() => {
            setState({ status: 'loading', playlists: [] })
            setAttempt((value) => value + 1)
          }}
        >
          다시 시도
        </button>
      </div>
    )
  }
  if (state.playlists.length === 0) return <p className={styles.message}>공개한 재생목록이 없습니다.</p>

  return (
    <div className={styles.grid}>
      {state.playlists.map((playlist) => (
        <Link key={playlist.id} className={styles.card} to={`/playlist/${encodeURIComponent(playlist.id)}`}>
          <div className={styles.thumb}>
            <div className={styles.countBadge}>
              {playlist.video_count}
              <small>개</small>
            </div>
          </div>
          <div className={styles.info}>
            <div className={styles.name}>{playlist.name}</div>
            <div className={styles.meta}>영상 {playlist.video_count}개</div>
          </div>
        </Link>
      ))}
    </div>
  )
}
