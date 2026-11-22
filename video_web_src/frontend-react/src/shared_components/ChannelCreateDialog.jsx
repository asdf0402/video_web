import { useEffect, useId, useRef, useState } from 'react'
import { authFetch } from '../authSession.js'
import styles from './style/ChannelCreateDialog.module.css'

// 채널 이름은 서버에서 계정 이름(User.name)을 단일 소스로 쓰므로 여기서는 보여주기만 한다.
// 아바타를 고르면 계정 프로필 아바타도 같이 바뀐다(채널·유저 아바타 공유).
export default function ChannelCreateDialog({ account, onClose, onCreated }) {
  const dialogRef = useRef(null)
  const titleId = useId()
  const [avatar, setAvatar] = useState(null)
  const [preview, setPreview] = useState(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  // 미리보기 URL이 바뀌거나 모달이 닫히면 이전 object URL을 해제한다.
  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview)
  }, [preview])

  function pickAvatar(file) {
    setAvatar(file)
    setPreview(file ? URL.createObjectURL(file) : null)
  }

  function closeDialog() {
    dialogRef.current.close()
    onClose()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (pending) return

    setPending(true)
    setError('')

    const form = new FormData()
    if (avatar) form.append('avatar', avatar)

    try {
      const response = await authFetch('/channel', { method: 'POST', body: form })
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        setError(typeof data.detail === 'string' ? data.detail : '채널 생성에 실패했습니다.')
        return
      }
      const channel = await response.json()
      closeDialog()
      onCreated(channel)
    } catch {
      setError('서버에 연결할 수 없습니다.')
    } finally {
      setPending(false)
    }
  }

  const name = account.name || account.username
  const shownAvatar = preview ?? account.avatar_url

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        if (!pending) closeDialog()
      }}
    >
      <h2 id={titleId}>채널 만들기</h2>
      <form className={styles.form} onSubmit={handleSubmit}>
        <label className={styles.avatarPick}>
          {shownAvatar
            ? <img className={styles.avatar} src={shownAvatar} alt="" />
            : <span className={styles.avatar} aria-hidden="true">{name[0]?.toUpperCase()}</span>}
          <span className={styles.hint}>사진 선택</span>
          <input
            className={styles.file}
            type="file"
            accept="image/*"
            disabled={pending}
            onChange={(event) => pickAvatar(event.target.files[0] ?? null)}
          />
        </label>

        <div className={styles.field}>
          <span>채널 이름</span>
          <output className={styles.name}>{name}</output>
          <small>채널 이름은 계정 이름을 따릅니다.</small>
        </div>

        {error && <p className={styles.error} role="alert">{error}</p>}

        <div className={styles.actions}>
          <button type="button" onClick={closeDialog} disabled={pending}>취소</button>
          <button type="submit" disabled={pending}>{pending ? '만드는 중…' : '만들기'}</button>
        </div>
      </form>
    </dialog>
  )
}
