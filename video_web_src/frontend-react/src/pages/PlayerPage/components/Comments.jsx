import { useEffect, useState } from 'react'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import { formatRelativeTime } from '../../../utils/format.js'
import styles from '../style/Comments.module.css'

const MAX_LENGTH = 1000

function Avatar({ src, name }) {
  return src
    ? <img className={styles.avatar} src={src} alt="" />
    : <span className={styles.avatar} aria-hidden="true">{name?.[0]?.toUpperCase()}</span>
}

// 댓글 — 읽기는 비로그인도, 쓰기·삭제는 로그인 필요. 서버는 최신순 최대 50개를 준다.
// 처리 중/실패 영상(enabled=false)은 서버가 댓글을 열지 않으므로 안내만 보여준다.
export default function Comments({ videoId, enabled }) {
  const { account, requireLogin, openLogin } = useSession()
  const showToast = useToast()
  // status: 'loading' | 'ready' | 'error'
  const [status, setStatus] = useState('loading')
  const [comments, setComments] = useState([])
  const [text, setText] = useState('')
  const [posting, setPosting] = useState(false)
  const [deletingId, setDeletingId] = useState(null)

  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    authFetch(`/video/${encodeURIComponent(videoId)}/comments`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error('Comments request failed')
        setComments((await response.json()).comments)
        setStatus('ready')
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('error')
      })
    return () => controller.abort()
  }, [videoId, enabled])

  async function submit(event) {
    event.preventDefault()
    const value = text.trim()
    if (!value || posting || !requireLogin()) return
    setPosting(true)
    try {
      const response = await authFetch(`/video/${encodeURIComponent(videoId)}/comments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: value }),
      })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Post failed')
      const comment = await response.json()
      setComments((current) => [comment, ...current])
      setText('')
    } catch {
      showToast('댓글을 등록하지 못했습니다.')
    } finally {
      setPosting(false)
    }
  }

  async function remove(comment) {
    if (deletingId || !window.confirm('댓글을 삭제할까요?')) return
    setDeletingId(comment.id)
    try {
      const response = await authFetch(
        `/video/${encodeURIComponent(videoId)}/comments/${encodeURIComponent(comment.id)}`,
        { method: 'DELETE' },
      )
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Delete failed')
      setComments((current) => current.filter((item) => item.id !== comment.id))
    } catch {
      showToast('댓글을 삭제하지 못했습니다.')
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <aside className={styles.comments} aria-labelledby="comments-title">
      <h2 id="comments-title" className={styles.header}>
        댓글 {enabled && status === 'ready' && <span className={styles.total}>{comments.length.toLocaleString('ko-KR')}</span>}
      </h2>

      {!enabled ? (
        <p className={styles.message}>영상 처리가 끝나면 댓글을 볼 수 있어요.</p>
      ) : (
        <>
          <form className={styles.form} onSubmit={submit}>
            <Avatar src={account?.avatar_url} name={account?.username} />
            <div className={styles.field}>
              <textarea
                aria-label="댓글 추가"
                placeholder={account ? '댓글 추가...' : '로그인하고 댓글을 남겨 보세요'}
                rows={1}
                maxLength={MAX_LENGTH}
                value={text}
                onFocus={() => {
                  if (account === null) openLogin()
                }}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                  // Enter로 등록, Shift+Enter로 줄바꿈. 한글 조합 중 Enter는 무시한다.
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    submit(event)
                  }
                }}
              />
              {text.trim() && (
                <div className={styles.formActions}>
                  <button type="button" onClick={() => setText('')}>취소</button>
                  <button type="submit" disabled={posting}>{posting ? '등록 중…' : '댓글'}</button>
                </div>
              )}
            </div>
          </form>

          {status === 'loading' && <p className={styles.message} role="status">댓글을 불러오는 중…</p>}
          {status === 'error' && <p className={styles.message} role="alert">댓글을 불러오지 못했습니다.</p>}
          {status === 'ready' && comments.length === 0 && <p className={styles.message}>첫 댓글을 남겨 보세요.</p>}

          <ul className={styles.list}>
            {comments.map((comment) => (
              <li key={comment.id} className={styles.item}>
                <Avatar src={comment.author_avatar} name={comment.author_name} />
                <div className={styles.body}>
                  <div className={styles.meta}>
                    <span className={styles.author}>{comment.author_name}</span>
                    <span className={styles.time}>{formatRelativeTime(comment.created_at)}</span>
                    {account?.username === comment.user_id && (
                      <button
                        className={styles.delete}
                        type="button"
                        aria-label="댓글 삭제"
                        disabled={deletingId === comment.id}
                        onClick={() => remove(comment)}
                      >
                        삭제
                      </button>
                    )}
                  </div>
                  <p className={styles.text}>{comment.text}</p>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </aside>
  )
}
