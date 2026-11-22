import { useEffect, useState } from 'react'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import styles from '../style/ManageForm.module.css'

async function readError(response, fallback) {
  const data = await response.json().catch(() => ({}))
  return typeof data.detail === 'string' ? data.detail : fallback
}

// 채널 정보 수정 — 바뀐 필드만 PATCH /channel/{id} 로 보낸다.
// 채널 이름은 계정 이름(User.name)과 같은 값이라 바꾸면 계정 이름도 바뀌고,
// 아바타도 계정 프로필 아바타와 같은 이미지다.
export default function ChannelInfoForm({ channel, onSaved }) {
  const { reload, openLogin } = useSession()
  const showToast = useToast()
  // 저장 성공 시 비교 기준을 새 값으로 맞춘다.
  const [saved, setSaved] = useState({ name: channel.name ?? '', description: channel.description ?? '' })
  const [name, setName] = useState(saved.name)
  const [description, setDescription] = useState(saved.description)
  const [avatar, setAvatar] = useState(null)
  const [preview, setPreview] = useState(null)
  const [fileKey, setFileKey] = useState(0)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview)
  }, [preview])

  function pickAvatar(file) {
    setAvatar(file)
    setPreview(file ? URL.createObjectURL(file) : null)
  }

  const changed = name.trim() !== saved.name || description !== saved.description || Boolean(avatar)

  async function handleSubmit(event) {
    event.preventDefault()
    if (pending) return
    setError('')
    const trimmed = name.trim()
    if (!trimmed) {
      setError('채널 이름을 입력해 주세요.')
      return
    }
    if (!changed) {
      showToast('변경된 내용이 없습니다.')
      return
    }

    const form = new FormData()
    if (trimmed !== saved.name) form.append('name', trimmed)
    if (description !== saved.description) form.append('description', description)
    if (avatar) form.append('avatar', avatar)

    setPending(true)
    try {
      const response = await authFetch(`/channel/${encodeURIComponent(channel.id)}`, { method: 'PATCH', body: form })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) {
        setError(await readError(response, `수정에 실패했습니다. (${response.status})`))
        return
      }
      const data = await response.json()
      setSaved({ name: data.name, description: data.description ?? '' })
      setName(data.name)
      setDescription(data.description ?? '')
      pickAvatar(null)
      setFileKey((value) => value + 1)
      onSaved({ name: data.name, description: data.description, avatar_url: data.avatar_url })
      // 계정 이름·아바타가 함께 바뀌므로 헤더의 계정 메뉴도 새 값으로 맞춘다.
      reload()
      showToast('채널 정보가 수정되었습니다.')
    } catch {
      setError('서버에 연결할 수 없습니다.')
    } finally {
      setPending(false)
    }
  }

  const shownAvatar = preview ?? channel.avatar_url

  return (
    <form className={styles.form} onSubmit={handleSubmit}>
      <label className={styles.field}>
        <span className={styles.label}>채널 이름</span>
        <input
          className={styles.input}
          maxLength={50}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <small className={styles.hint}>계정 이름도 함께 바뀝니다.</small>
      </label>

      <label className={styles.field}>
        <span className={styles.label}>채널 설명</span>
        <textarea
          className={`${styles.input} ${styles.textarea}`}
          rows={3}
          maxLength={1000}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>

      <div className={styles.field}>
        <span className={styles.label} id="channel-avatar-label">아바타 이미지</span>
        <div className={styles.avatarRow}>
          {shownAvatar
            ? <img className={styles.avatar} src={shownAvatar} alt="" />
            : <span className={styles.avatar} aria-hidden="true">{(name[0] ?? '?').toUpperCase()}</span>}
          <input
            key={fileKey}
            className={styles.file}
            type="file"
            accept="image/*"
            aria-labelledby="channel-avatar-label"
            onChange={(event) => pickAvatar(event.target.files[0] ?? null)}
          />
        </div>
      </div>

      {error && <p className={styles.error} role="alert">{error}</p>}

      <button className={styles.submit} type="submit" disabled={pending || !changed}>
        {pending ? '저장 중…' : '저장'}
      </button>
    </form>
  )
}
