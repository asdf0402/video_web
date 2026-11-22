import { useEffect, useId, useRef, useState } from 'react'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { VISIBILITY_OPTIONS } from '../visibility.js'
import styles from '../style/ManageDialog.module.css'
import formStyles from '../style/ManageForm.module.css'

// 영상 정보 수정 모달 — 제목·설명·공개 범위를 PATCH /video/{id} 로 저장한다.
export default function VideoEditDialog({ video, onClose, onSaved }) {
  const { openLogin } = useSession()
  const dialogRef = useRef(null)
  const titleId = useId()
  const [title, setTitle] = useState(video.title ?? '')
  const [description, setDescription] = useState(video.description ?? '')
  const [visibility, setVisibility] = useState(video.visibility ?? 'public')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  function close() {
    if (pending) return
    dialogRef.current.close()
    onClose()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (pending) return
    const trimmed = title.trim()
    if (!trimmed) {
      setError('제목을 입력해 주세요.')
      return
    }
    setPending(true)
    setError('')
    try {
      const response = await authFetch(`/video/${encodeURIComponent(video.id)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: trimmed, description, visibility }),
      })
      if (response.status === 401) {
        dialogRef.current.close()
        onClose()
        openLogin()
        return
      }
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        setError(typeof data.detail === 'string' ? data.detail : `수정에 실패했습니다. (${response.status})`)
        return
      }
      const updated = await response.json()
      dialogRef.current.close()
      onSaved(updated)
    } catch {
      setError('서버에 연결할 수 없습니다.')
    } finally {
      setPending(false)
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
    >
      <div className={styles.head}>
        <h2 id={titleId}>동영상 정보 수정</h2>
        <button className={styles.close} type="button" aria-label="닫기" onClick={close}>×</button>
      </div>
      <form className={styles.body} onSubmit={handleSubmit}>
        <label className={formStyles.field}>
          <span className={formStyles.label}>제목 *</span>
          <input className={formStyles.input} maxLength={100} value={title} onChange={(event) => setTitle(event.target.value)} />
        </label>
        <label className={formStyles.field}>
          <span className={formStyles.label}>설명</span>
          <textarea
            className={`${formStyles.input} ${formStyles.textarea}`}
            rows={4}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>
        <label className={formStyles.field}>
          <span className={formStyles.label}>공개 범위</span>
          <select className={formStyles.input} value={visibility} onChange={(event) => setVisibility(event.target.value)}>
            {VISIBILITY_OPTIONS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        {error && <p className={formStyles.error} role="alert">{error}</p>}
        <button className={`${formStyles.submit} ${styles.submit}`} type="submit" disabled={pending}>
          {pending ? '저장 중…' : '저장'}
        </button>
      </form>
    </dialog>
  )
}
