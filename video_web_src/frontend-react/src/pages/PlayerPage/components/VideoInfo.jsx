import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import SaveToPlaylistDialog from './SaveToPlaylistDialog.jsx'
import styles from '../style/VideoInfo.module.css'

// 재생 응답에는 구독 정보가 없어 채널 엔드포인트에서 따로 받는다.
// 구독 정보를 못 받아도 재생에는 지장이 없으므로 실패는 조용히 넘긴다.
function useChannelSubscription(channelId, account) {
  const [state, setState] = useState(null)

  useEffect(() => {
    if (!channelId || account === undefined) return
    const controller = new AbortController()
    authFetch(`/channel/${encodeURIComponent(channelId)}`, {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((channel) => {
        if (channel) {
          setState({
            subscribed: channel.is_subscribed,
            count: channel.subscribe_num,
            isOwner: channel.is_owner,
          })
        }
      })
      .catch(() => {})
    return () => controller.abort()
  }, [channelId, account])

  return [state, setState]
}

export default function VideoInfo({ videoId, playback }) {
  const { account, requireLogin, openLogin } = useSession()
  const showToast = useToast()
  const [like, setLike] = useState({ liked: Boolean(playback.liked), count: playback.like_count ?? 0 })
  const [subscription, setSubscription] = useChannelSubscription(playback.channel_id, account)
  const [busy, setBusy] = useState(null)
  const [saveOpen, setSaveOpen] = useState(false)
  const ready = playback.status === 'ready'

  // 재생 데이터는 세션 확인 뒤에 받으므로 처음 값은 이미 맞다. 이 화면에서 로그인/로그아웃해
  // 계정이 바뀐 경우에만 좋아요 여부를 서버 기준으로 다시 맞춘다.
  const loadedFor = useRef(account?.username ?? null)
  useEffect(() => {
    const current = account?.username ?? null
    if (account === undefined || !ready || current === loadedFor.current) return
    loadedFor.current = current
    const controller = new AbortController()
    authFetch(`/video/${encodeURIComponent(videoId)}?count=0`, {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((latest) => {
        if (latest) setLike({ liked: Boolean(latest.liked), count: latest.like_count ?? 0 })
      })
      .catch(() => {})
    return () => controller.abort()
  }, [account, videoId, ready])

  async function toggleLike() {
    if (busy || !requireLogin()) return
    setBusy('like')
    try {
      const response = await authFetch(`/video/${encodeURIComponent(videoId)}/like`, {
        method: like.liked ? 'DELETE' : 'POST',
      })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Like failed')
      const data = await response.json()
      setLike({ liked: data.liked, count: data.like_count })
    } catch {
      showToast('좋아요를 반영하지 못했습니다.')
    } finally {
      setBusy(null)
    }
  }

  async function toggleSubscribe() {
    if (busy || !subscription || !requireLogin()) return
    setBusy('subscribe')
    try {
      const response = await authFetch(`/channel/${encodeURIComponent(playback.channel_id)}/subscribe`, {
        method: subscription.subscribed ? 'DELETE' : 'POST',
      })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Subscribe failed')
      const data = await response.json()
      setSubscription((current) => ({ ...current, subscribed: data.subscribed, count: data.subscribe_num }))
    } catch {
      showToast('구독을 반영하지 못했습니다.')
    } finally {
      setBusy(null)
    }
  }

  async function share() {
    try {
      await navigator.clipboard.writeText(window.location.href)
      showToast('링크를 복사했습니다.')
    } catch {
      showToast('링크를 복사하지 못했습니다.')
    }
  }

  function openSave() {
    if (requireLogin()) setSaveOpen(true)
  }

  const uploadedAt = playback.uploaded_at ? new Date(playback.uploaded_at).toLocaleDateString('ko-KR') : ''

  return (
    <section className={styles.info}>
      <h1 className={styles.title}>{playback.title}</h1>

      <div className={styles.channelRow}>
        {playback.channel_id && (
          <Link className={styles.channel} to={`/channel/${encodeURIComponent(playback.channel_id)}`}>
            {playback.channel_avatar
              ? <img className={styles.avatar} src={playback.channel_avatar} alt="" />
              : <span className={styles.avatar} aria-hidden="true" />}
            <span className={styles.channelText}>
              <span className={styles.channelName}>{playback.channel_name}</span>
              {subscription && (
                <span className={styles.subscribers}>구독자 {subscription.count.toLocaleString('ko-KR')}명</span>
              )}
            </span>
          </Link>
        )}

        {/* 자기 채널은 구독할 수 없으므로 소유자에게는 버튼을 숨긴다. */}
        {subscription && !subscription.isOwner && (
          <button
            className={styles.subscribe}
            type="button"
            aria-pressed={subscription.subscribed}
            disabled={busy === 'subscribe'}
            onClick={toggleSubscribe}
          >
            {subscription.subscribed ? '구독중' : '구독'}
          </button>
        )}

        {ready && (
          <div className={styles.actions}>
            <button
              className={styles.action}
              type="button"
              aria-pressed={like.liked}
              aria-label={`좋아요 ${like.count}개`}
              disabled={busy === 'like'}
              onClick={toggleLike}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M7 10v12M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z" />
              </svg>
              {like.count > 0 && <span>{like.count.toLocaleString('ko-KR')}</span>}
            </button>
            <button className={styles.action} type="button" onClick={share}>공유</button>
            <button className={styles.action} type="button" aria-haspopup="dialog" onClick={openSave}>저장</button>
          </div>
        )}
      </div>

      <div className={styles.description}>
        {ready && (
          <div className={styles.stats}>
            <span>조회수 {(playback.views ?? 0).toLocaleString('ko-KR')}회</span>
            {uploadedAt && <span>{uploadedAt}</span>}
          </div>
        )}
        {playback.description && <p className={styles.descriptionText}>{playback.description}</p>}
      </div>

      {saveOpen && <SaveToPlaylistDialog videoId={videoId} onClose={() => setSaveOpen(false)} />}
    </section>
  )
}
