import { useEffect, useId, useRef, useState } from 'react'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import styles from '../style/SaveToPlaylistDialog.module.css'

// 「저장」 모달 — 내 재생목록 체크 리스트(이 영상이 담겼는지) + 새 재생목록 만들기.
export default function SaveToPlaylistDialog({ videoId, onClose }) {
  const { openLogin } = useSession()
  const showToast = useToast()
  const dialogRef = useRef(null)
  const titleId = useId()
  // status: 'loading' | 'ready' | 'error'
  const [status, setStatus] = useState('loading')
  const [playlists, setPlaylists] = useState([])
  const [pendingIds, setPendingIds] = useState(() => new Set())
  const [newName, setNewName] = useState('')
  const [creating, setCreating] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  function close() {
    dialogRef.current.close()
    onClose()
  }

  // 세션이 만료돼 있으면 모달을 닫고 로그인 모달로 넘긴다.
  function needLogin() {
    close()
    openLogin()
  }

  // 부모가 넘기는 콜백은 렌더마다 새 함수일 수 있어, 목록 요청 effect가 그 때문에 다시 돌지 않도록
  // 최신 콜백을 ref로 읽는다.
  const callbacks = useRef({ onClose, openLogin })
  useEffect(() => {
    callbacks.current = { onClose, openLogin }
  })

  useEffect(() => {
    const controller = new AbortController()
    authFetch(`/playlists?video=${encodeURIComponent(videoId)}`, { signal: controller.signal })
      .then(async (response) => {
        if (response.status === 401) {
          dialogRef.current?.close()
          callbacks.current.onClose()
          callbacks.current.openLogin()
          return
        }
        if (!response.ok) throw new Error('Playlists request failed')
        setPlaylists((await response.json()).playlists)
        setStatus('ready')
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('error')
      })
    return () => controller.abort()
  }, [videoId])

  function setPending(id, pending) {
    setPendingIds((current) => {
      const next = new Set(current)
      if (pending) next.add(id)
      else next.delete(id)
      return next
    })
  }

  function updatePlaylist(id, patch) {
    setPlaylists((current) => current.map((item) => (item.id === id ? { ...item, ...patch } : item)))
  }

  // 체크 → 추가, 해제 → 제거. 화면은 먼저 바꾸고, 실패하면 되돌린다.
  async function toggle(playlist) {
    const add = !playlist.contains_video
    updatePlaylist(playlist.id, { contains_video: add })
    setPending(playlist.id, true)
    try {
      const response = await authFetch(
        `/playlist/${encodeURIComponent(playlist.id)}/video/${encodeURIComponent(videoId)}`,
        { method: add ? 'POST' : 'DELETE' },
      )
      if (response.status === 401) {
        needLogin()
        return
      }
      if (!response.ok) throw new Error('Toggle failed')
      const data = await response.json()
      updatePlaylist(playlist.id, { contains_video: data.contains, video_count: data.video_count })
    } catch {
      updatePlaylist(playlist.id, { contains_video: !add })
      showToast('재생목록을 바꾸지 못했습니다.')
    } finally {
      setPending(playlist.id, false)
    }
  }

  // 새 재생목록을 만들고 곧바로 이 영상을 담는다.
  async function create(event) {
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
        needLogin()
        return
      }
      if (!response.ok) throw new Error('Create failed')
      const playlist = await response.json()
      const added = await authFetch(
        `/playlist/${encodeURIComponent(playlist.id)}/video/${encodeURIComponent(videoId)}`,
        { method: 'POST' },
      )
      const state = added.ok ? await added.json() : null
      setPlaylists((current) => [
        ...current,
        { ...playlist, contains_video: Boolean(state?.contains), video_count: state?.video_count ?? 0 },
      ])
      setNewName('')
      if (state) showToast(`「${playlist.name}」에 저장했습니다.`)
    } catch {
      showToast('재생목록을 만들지 못했습니다.')
    } finally {
      setCreating(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      onClick={(event) => {
        // 바깥(backdrop) 클릭으로 닫는다 — dialog 자체가 클릭 대상이면 카드 밖이다.
        if (event.target === dialogRef.current) close()
      }}
    >
      <div className={styles.card}>
        <div className={styles.head}>
          <h2 id={titleId}>재생목록에 저장</h2>
          <button className={styles.close} type="button" aria-label="닫기" onClick={close}>✕</button>
        </div>

        {status === 'loading' && <p className={styles.message} role="status">불러오는 중…</p>}
        {status === 'error' && <p className={styles.message} role="alert">재생목록을 불러오지 못했습니다.</p>}
        {status === 'ready' && (
          playlists.length > 0 ? (
            <ul className={styles.list}>
              {playlists.map((playlist) => (
                <li key={playlist.id}>
                  <label>
                    <input
                      type="checkbox"
                      checked={Boolean(playlist.contains_video)}
                      disabled={pendingIds.has(playlist.id)}
                      onChange={() => toggle(playlist)}
                    />
                    <span className={styles.name}>{playlist.name}</span>
                    {!playlist.is_public && <span className={styles.badge}>비공개</span>}
                    <span className={styles.count}>{playlist.video_count}개</span>
                  </label>
                </li>
              ))}
            </ul>
          ) : (
            <p className={styles.message}>재생목록이 없습니다. 아래에서 만들어 보세요.</p>
          )
        )}

        <form className={styles.create} onSubmit={create}>
          <input
            aria-label="새 재생목록 이름"
            placeholder="새 재생목록 이름"
            maxLength={100}
            value={newName}
            onChange={(event) => setNewName(event.target.value)}
          />
          <button type="submit" disabled={creating || !newName.trim()}>만들기</button>
        </form>
      </div>
    </dialog>
  )
}
