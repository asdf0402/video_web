import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate } from 'react-router'
import { useSession } from '../../../contexts/session.js'
import { fetchChannel } from '../../ChannelPage/channel.js'
import ChannelInfoForm from './ChannelInfoForm.jsx'
import ManageVideoList from './ManageVideoList.jsx'
import UploadDialog from './UploadDialog.jsx'
import styles from '../style/ChannelManagePage.module.css'

// 채널 관리 화면(소유자 전용) — 통계, 채널 정보 수정, 내 동영상 관리, 업로드.
// 운영 서버는 /channel/{id}/manage 에서 소유권을 확인해 돌려보내지만, 앱 안에서 이동하거나
// 개발 서버로 볼 때는 서버를 거치지 않으므로 여기서도 소유자인지 확인한다.
// 각 변경 요청(PATCH/DELETE/업로드)은 서버가 다시 소유자 검사를 한다.
export default function ChannelManageContent({ channelId }) {
  const { account, openLogin } = useSession()
  // status: 'loading' | 'ready' | 'missing' | 'error'
  // loadId: 몇 번째로 받아 온 채널 데이터인지 — 새 데이터가 도착했을 때만 영상 목록을 새로 시작한다.
  const [state, setState] = useState({ status: 'loading', channel: null, loadId: 0 })
  const [uploadOpen, setUploadOpen] = useState(false)
  // 업로드·수정·삭제 뒤에 목록과 통계를 다시 받도록 올리는 값.
  const [version, setVersion] = useState(0)

  const viewer = account === undefined ? undefined : (account?.username ?? null)

  useEffect(() => {
    if (!viewer) return
    const controller = new AbortController()
    fetchChannel(channelId, 1, { signal: controller.signal })
      .then((channel) => setState({ status: 'ready', channel, loadId: version }))
      .catch((error) => {
        if (controller.signal.aborted) return
        setState({ status: error.status === 404 ? 'missing' : 'error', channel: null, loadId: version })
      })
    return () => controller.abort()
  }, [channelId, viewer, version])

  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  const channel = state.channel

  useEffect(() => {
    if (!channel?.name) return
    const previous = document.title
    document.title = `채널 관리 - ${channel.name} - video_web`
    return () => {
      document.title = previous
    }
  }, [channel?.name])

  const backTo = `/channel/${encodeURIComponent(channelId)}`

  if (viewer === null) {
    return (
      <div className={styles.page}>
        <div className={styles.notice}>
          <p>채널 관리는 로그인 후 이용할 수 있습니다.</p>
          <button type="button" onClick={openLogin}>로그인하기</button>
        </div>
      </div>
    )
  }

  // 남의 채널이면 채널 화면으로 돌려보낸다(서버의 303 리다이렉트와 같은 동작).
  if (state.status === 'ready' && !channel.is_owner) return <Navigate to={backTo} replace />

  if (state.status !== 'ready') {
    return (
      <div className={styles.page}>
        <div className={styles.notice}>
          {state.status === 'loading' && <p role="status">채널 정보를 불러오는 중…</p>}
          {state.status === 'missing' && (
            <>
              <p role="alert">채널을 찾을 수 없습니다.</p>
              <Link to="/">홈으로 가기</Link>
            </>
          )}
          {state.status === 'error' && <p role="alert">채널 정보를 불러올 수 없습니다.</p>}
        </div>
      </div>
    )
  }

  const stats = [
    { label: '총 조회수', value: channel.total_views ?? 0 },
    { label: '구독자', value: channel.subscribe_num ?? 0 },
    { label: '업로드한 영상', value: channel.video_count ?? 0 },
  ]

  return (
    <div className={styles.page}>
      {/* 이 화면은 검색 헤더 없이 단독으로 선다. */}
      <div className={styles.bar}>
        <Link className={styles.back} to={backTo} aria-label="채널로 돌아가기">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
        </Link>
        <h1 className={styles.title}>채널 관리</h1>
        <span className={styles.channelName}>{channel.name}</span>
        <button className={styles.upload} type="button" aria-haspopup="dialog" onClick={() => setUploadOpen(true)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5" /><path d="m5 12 7-7 7 7" /></svg>
          <span>동영상 업로드</span>
        </button>
      </div>

      <main className={styles.main}>
        <section className={styles.stats} aria-label="채널 통계">
          {stats.map(({ label, value }) => (
            <div key={label} className={styles.statCard}>
              <div className={styles.statLabel}>{label}</div>
              <div className={styles.statValue}>{value.toLocaleString('ko-KR')}</div>
              {/* 기간별 증감은 서버에 집계가 없어 비워 둔다. */}
              <div className={styles.statChange}>—</div>
            </div>
          ))}
        </section>

        <section className={styles.section} aria-labelledby="manage-info-title">
          <h2 id="manage-info-title" className={styles.sectionTitle}>채널 정보</h2>
          <div className={styles.card}>
            <ChannelInfoForm
              channel={channel}
              onSaved={(updated) => setState((current) => ({
                ...current,
                channel: { ...current.channel, ...updated },
              }))}
            />
          </div>
        </section>

        <section className={styles.section} aria-labelledby="manage-videos-title">
          <div className={styles.sectionBar}>
            <h2 id="manage-videos-title" className={styles.sectionTitle}>내 동영상</h2>
            <button className={styles.tool} type="button" disabled title="정렬 기능은 준비 중입니다">
              최신순
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
            </button>
          </div>
          <div className={styles.card}>
            <ManageVideoList key={state.loadId} channelId={channelId} initial={channel} onChanged={refresh} />
          </div>
        </section>
      </main>

      {uploadOpen && (
        <UploadDialog
          channelId={channelId}
          onClose={() => setUploadOpen(false)}
          onUploaded={refresh}
        />
      )}
    </div>
  )
}
