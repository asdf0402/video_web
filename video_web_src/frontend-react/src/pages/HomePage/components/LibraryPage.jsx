import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import { formatDuration, formatRelativeTime } from '../../../utils/format.js'
import styles from '../style/LibraryPage.module.css'

// 섹션은 기본 한 줄만 보여주고, 한 줄(데스크톱 5칸)을 넘을 때만 「모두 보기」로 제자리에서 펼친다.
// 실제로 보이는 칸 수는 화면 폭에 따라 CSS(data-collapsed)가 정한다.
const ROW_SIZE = 5

function Section({ title, count, collapsible = false, children, headExtra = null }) {
  const [expanded, setExpanded] = useState(false)

  return (
    <section className={styles.section}>
      <div className={styles.sectionHead}>
        <h2>{title}</h2>
        {count > 0 && <span className={styles.count}>{count.toLocaleString('ko-KR')}개</span>}
        {collapsible && (
          <button className={styles.seeAll} type="button" onClick={() => setExpanded((value) => !value)}>
            {expanded ? '접기' : '모두 보기'}
          </button>
        )}
      </div>
      {headExtra}
      {typeof children === 'function' ? children(collapsible && !expanded) : children}
    </section>
  )
}

function Pending({ children }) {
  return <p className={styles.pending}>{children}</p>
}

function HistoryCard({ item }) {
  const percent = item.duration_sec > 0
    ? Math.min(100, Math.round((item.position_sec / item.duration_sec) * 100))
    : 0
  const meta = [
    `${formatDuration(item.position_sec)} / ${formatDuration(item.duration_sec)}`,
    formatRelativeTime(item.watched_at),
  ].filter(Boolean).join(' · ')

  return (
    <Link className={styles.card} to={`/video/${encodeURIComponent(item.id)}`}>
      <div className={styles.thumb}>
        {item.thumbnail_url && <img src={item.thumbnail_url} alt="" loading="lazy" />}
        {percent > 0 && (
          <div className={styles.progress} role="progressbar" aria-label="시청한 부분" aria-valuenow={percent}>
            <span style={{ width: `${percent}%` }} />
          </div>
        )}
      </div>
      <span className={styles.title}>{item.title}</span>
      <span className={styles.meta}>{meta}</span>
    </Link>
  )
}

function PlaylistCard({ playlist, onDelete }) {
  const [deleting, setDeleting] = useState(false)

  async function handleDelete() {
    if (!window.confirm('재생목록을 삭제할까요? 담긴 영상 자체는 삭제되지 않습니다.')) return
    setDeleting(true)
    try {
      await onDelete(playlist)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className={styles.card}>
      <div className={styles.thumb}>
        <div className={styles.countOverlay}>영상 {playlist.video_count}개</div>
        <button
          className={styles.delete}
          type="button"
          aria-label={`${playlist.name} 재생목록 삭제`}
          disabled={deleting}
          onClick={handleDelete}
        >
          삭제
        </button>
      </div>
      <Link className={`${styles.title} ${styles.cardLink}`} to={`/playlist/${encodeURIComponent(playlist.id)}`}>
        {playlist.name}
      </Link>
      <span className={styles.meta}>{playlist.is_public ? '공개' : '비공개'}</span>
    </div>
  )
}

export default function LibraryPage() {
  const { account, openLogin } = useSession()
  const showToast = useToast()
  // status: 'loading' | 'ready' | 'login' | 'error'
  const [status, setStatus] = useState('loading')
  const [history, setHistory] = useState([])
  const [playlists, setPlaylists] = useState([])
  const [newName, setNewName] = useState('')
  const [creating, setCreating] = useState(false)
  const nameRef = useRef(null)

  // 계정이 바뀌면 HomeContent가 통째로 다시 마운트되므로(key), 여기서는 로그인 상태일 때 한 번만 불러온다.
  useEffect(() => {
    if (!account) return

    const controller = new AbortController()
    const { signal } = controller

    Promise.all([authFetch('/history', { signal }), authFetch('/playlists', { signal })])
      .then(async ([historyResponse, playlistsResponse]) => {
        if (historyResponse.status === 401 || playlistsResponse.status === 401) {
          setStatus('login')
          return
        }
        if (!historyResponse.ok || !playlistsResponse.ok) throw new Error('Library request failed')
        const [historyData, playlistsData] = await Promise.all([historyResponse.json(), playlistsResponse.json()])
        setHistory(historyData.history ?? [])
        setPlaylists(playlistsData.playlists ?? [])
        setStatus('ready')
      })
      .catch(() => {
        if (!signal.aborted) setStatus('error')
      })

    return () => controller.abort()
  }, [account])

  async function createPlaylist(event) {
    event.preventDefault()
    const name = newName.trim()
    if (!name || creating) return

    setCreating(true)
    try {
      const response = await authFetch('/playlist', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
      })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Create failed')
      const playlist = await response.json()
      setPlaylists((current) => [playlist, ...current])
      setNewName('')
    } catch {
      showToast('재생목록을 만들지 못했습니다.')
    } finally {
      setCreating(false)
    }
  }

  async function deletePlaylist(playlist) {
    try {
      const response = await authFetch(`/playlist/${encodeURIComponent(playlist.id)}`, { method: 'DELETE' })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Delete failed')
      setPlaylists((current) => current.filter((item) => item.id !== playlist.id))
      showToast('재생목록을 삭제했습니다.')
    } catch {
      showToast('재생목록을 삭제하지 못했습니다.')
    }
  }

  const view = account === null ? 'login' : status

  if (view === 'login') {
    return (
      <main className={styles.main}>
        <div className={styles.loginNeeded}>
          <p>로그인이 필요합니다</p>
          <button type="button" onClick={openLogin}>로그인하기</button>
        </div>
      </main>
    )
  }

  if (view === 'loading') {
    return <main className={styles.main}><p role="status">라이브러리를 불러오는 중…</p></main>
  }

  if (view === 'error') {
    return <main className={styles.main}><p role="alert">라이브러리를 불러오지 못했어요.</p></main>
  }

  // 섹션 순서는 사용 빈도 순으로 고정 — 내 재생목록 → 나중에 볼 동영상 → 시청 기록 → 좋아요 → 댓글
  return (
    <main className={styles.main}>
      <Section
        title="내 재생목록"
        count={playlists.length}
        collapsible={playlists.length > ROW_SIZE}
        headExtra={(
          <form className={styles.create} onSubmit={createPlaylist}>
            <input
              ref={nameRef}
              aria-label="새 재생목록 이름"
              placeholder="새 재생목록 이름"
              maxLength={100}
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
            />
            <button type="submit" disabled={creating || !newName.trim()}>만들기</button>
          </form>
        )}
      >
        {(collapsed) => (
          <div className={styles.grid} data-collapsed={collapsed || undefined}>
            {playlists.map((playlist) => (
              <PlaylistCard key={playlist.id} playlist={playlist} onDelete={deletePlaylist} />
            ))}
            {/* 마지막 칸은 항상 「새 재생목록」 점선 타일 — 누르면 위 입력창으로 포커스를 옮긴다. */}
            <button className={styles.newTile} type="button" onClick={() => nameRef.current.focus()}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
              <span>새 재생목록</span>
            </button>
          </div>
        )}
      </Section>

      <Section title="나중에 볼 동영상">
        <Pending>나중에 볼 동영상 기능은 준비 중입니다.</Pending>
      </Section>

      <Section title="시청 기록" count={history.length} collapsible={history.length > ROW_SIZE}>
        {(collapsed) => (history.length > 0 ? (
          <div className={styles.grid} data-collapsed={collapsed || undefined}>
            {history.map((item) => <HistoryCard key={item.id} item={item} />)}
          </div>
        ) : (
          <p className={styles.empty}>아직 시청한 영상이 없습니다.</p>
        ))}
      </Section>

      <Section title="좋아요 누른 영상">
        <Pending>좋아요 누른 영상 목록은 준비 중입니다.</Pending>
      </Section>

      <Section title="댓글을 단 영상">
        <Pending>댓글을 단 영상 목록은 준비 중입니다.</Pending>
      </Section>
    </main>
  )
}
