import { useEffect, useId, useRef, useState } from 'react'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import { VISIBILITY_OPTIONS } from '../visibility.js'
import styles from '../style/ManageDialog.module.css'
import formStyles from '../style/ManageForm.module.css'

function formatSize(bytes) {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

async function readError(xhr) {
  try {
    const data = JSON.parse(xhr.responseText)
    if (typeof data.detail === 'string') return data.detail
  } catch {
    // 본문이 JSON이 아니면 기본 메시지를 쓴다.
  }
  return `업로드에 실패했습니다. (${xhr.status})`
}

// 동영상 업로드 모달 — 드래그 앤 드롭/클릭으로 파일을 고르고, 진행률을 보여주며 올린다.
// fetch는 업로드 진행률을 알려 주지 않아 XMLHttpRequest를 쓴다.
// 서버는 원본만 받고 바로 202를 주며, 변환(트랜스코딩)은 백그라운드에서 이어진다.
export default function UploadDialog({ channelId, onClose, onUploaded }) {
  const { openLogin } = useSession()
  const showToast = useToast()
  const dialogRef = useRef(null)
  const fileRef = useRef(null)
  const xhrRef = useRef(null)
  const titleId = useId()
  const [file, setFile] = useState(null)
  const [dragOver, setDragOver] = useState(false)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [visibility, setVisibility] = useState('public')
  const [thumbnail, setThumbnail] = useState(null)
  const [thumbnailPreview, setThumbnailPreview] = useState(null)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState('')
  const uploading = progress !== null

  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => {
      dialog.close()
      // 모달이 사라지면(다른 화면으로 이동 등) 진행 중인 업로드도 멈춘다.
      xhrRef.current?.abort()
    }
  }, [])

  useEffect(() => () => {
    if (thumbnailPreview) URL.revokeObjectURL(thumbnailPreview)
  }, [thumbnailPreview])

  function close() {
    if (uploading && !window.confirm('업로드를 취소할까요?')) return
    xhrRef.current?.abort()
    dialogRef.current.close()
    onClose()
  }

  function pickFile(next) {
    if (!next) return
    if (!next.type.startsWith('video/')) {
      setError('동영상 파일만 업로드할 수 있습니다.')
      return
    }
    setError('')
    setFile(next)
    // 제목이 비어 있으면 파일 이름(확장자 제외)으로 채워 둔다.
    setTitle((current) => current || next.name.replace(/\.[^.]+$/, '').slice(0, 100))
  }

  function pickThumbnail(next) {
    setThumbnail(next)
    setThumbnailPreview(next ? URL.createObjectURL(next) : null)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (uploading) return
    setError('')
    const trimmed = title.trim()
    if (!file) {
      setError('동영상 파일을 선택해 주세요.')
      return
    }
    if (!trimmed) {
      setError('제목을 입력해 주세요.')
      return
    }

    // XHR은 401 때 토큰을 갱신하지 못하므로, 올리기 전에 세션을 확인해 만료된 토큰을 미리 갱신한다.
    const session = await authFetch('/me').catch(() => null)
    if (session?.status === 401) {
      openLogin()
      return
    }

    const form = new FormData()
    form.append('file', file)
    form.append('title', trimmed)
    form.append('description', description.trim())
    form.append('visibility', visibility)
    form.append('channel', channelId)
    if (thumbnail) form.append('thumbnail', thumbnail)

    const xhr = new XMLHttpRequest()
    xhrRef.current = xhr
    xhr.open('POST', '/channel/upload')
    xhr.upload.addEventListener('progress', (progressEvent) => {
      if (progressEvent.lengthComputable) {
        setProgress(Math.round((progressEvent.loaded / progressEvent.total) * 100))
      }
    })
    xhr.addEventListener('load', async () => {
      xhrRef.current = null
      if (xhr.status >= 200 && xhr.status < 300) {
        showToast('업로드 접수됨, 처리 중입니다.')
        dialogRef.current?.close()
        onClose()
        onUploaded()
        return
      }
      setProgress(null)
      if (xhr.status === 401) {
        openLogin()
        return
      }
      setError(await readError(xhr))
    })
    xhr.addEventListener('error', () => {
      xhrRef.current = null
      setProgress(null)
      setError('서버에 연결할 수 없습니다.')
    })
    setProgress(0)
    xhr.send(form)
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
        <h2 id={titleId}>동영상 업로드</h2>
        <button className={styles.close} type="button" aria-label="닫기" onClick={close}>×</button>
      </div>
      <form className={styles.body} onSubmit={handleSubmit}>
        <div
          className={styles.dropZone}
          data-dragover={dragOver || undefined}
          role="button"
          tabIndex={0}
          aria-label="동영상 파일 선택"
          onClick={() => !uploading && fileRef.current.click()}
          onKeyDown={(event) => {
            if ((event.key === 'Enter' || event.key === ' ') && !uploading) {
              event.preventDefault()
              fileRef.current.click()
            }
          }}
          onDragOver={(event) => {
            event.preventDefault()
            setDragOver(true)
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(event) => {
            event.preventDefault()
            setDragOver(false)
            if (!uploading) pickFile(event.dataTransfer.files[0])
          }}
        >
          <input
            ref={fileRef}
            type="file"
            accept="video/*"
            hidden
            onChange={(event) => pickFile(event.target.files[0])}
          />
          <svg className={styles.dropIcon} viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5" /><path d="m5 12 7-7 7 7" /></svg>
          <p className={styles.dropText}>동영상을 끌어다 놓거나 클릭하여 선택</p>
          <p className={styles.dropHint}>MP4, WebM, MOV 등</p>
        </div>

        {file && (
          <div className={styles.fileInfo}>
            {file.name}
            <small>{formatSize(file.size)}</small>
          </div>
        )}

        <label className={formStyles.field}>
          <span className={formStyles.label}>제목 *</span>
          <input
            className={formStyles.input}
            maxLength={100}
            placeholder="제목을 입력하세요"
            value={title}
            disabled={uploading}
            onChange={(event) => setTitle(event.target.value)}
          />
        </label>
        <label className={formStyles.field}>
          <span className={formStyles.label}>설명</span>
          <textarea
            className={`${formStyles.input} ${formStyles.textarea}`}
            rows={4}
            placeholder="동영상 설명 (선택)"
            value={description}
            disabled={uploading}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>
        <div className={formStyles.field}>
          <span className={formStyles.label} id="upload-thumbnail-label">썸네일</span>
          <input
            className={formStyles.file}
            type="file"
            accept="image/*"
            aria-labelledby="upload-thumbnail-label"
            disabled={uploading}
            onChange={(event) => pickThumbnail(event.target.files[0] ?? null)}
          />
          {thumbnailPreview && <img className={styles.thumbPreview} src={thumbnailPreview} alt="썸네일 미리보기" />}
          {!thumbnail && <small className={formStyles.hint}>고르지 않으면 영상에서 자동으로 뽑습니다.</small>}
        </div>
        <label className={formStyles.field}>
          <span className={formStyles.label}>공개 범위</span>
          <select
            className={formStyles.input}
            value={visibility}
            disabled={uploading}
            onChange={(event) => setVisibility(event.target.value)}
          >
            {VISIBILITY_OPTIONS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>

        {uploading && (
          <div className={styles.progress}>
            <div
              className={styles.progressTrack}
              role="progressbar"
              aria-label="업로드 진행률"
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <span style={{ width: `${progress}%` }} />
            </div>
            <span className={styles.progressValue}>{progress}%</span>
          </div>
        )}

        {error && <p className={formStyles.error} role="alert">{error}</p>}

        <button className={`${formStyles.submit} ${styles.submit}`} type="submit" disabled={uploading}>
          {uploading ? '업로드 중…' : '업로드'}
        </button>
      </form>
    </dialog>
  )
}
