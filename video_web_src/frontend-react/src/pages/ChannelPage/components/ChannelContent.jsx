import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { authFetch } from '../../../authSession.js'
import { useSession } from '../../../contexts/session.js'
import { useToast } from '../../../contexts/toast.js'
import Header from '../../../shared_components/Header.jsx'
import { fetchChannel } from '../channel.js'
import ChannelAbout from './ChannelAbout.jsx'
import ChannelBanner from './ChannelBanner.jsx'
import ChannelPlaylists from './ChannelPlaylists.jsx'
import ChannelVideos from './ChannelVideos.jsx'
import styles from '../style/ChannelPage.module.css'

const TABS = [
  { id: 'videos', label: '동영상' },
  { id: 'playlists', label: '재생목록' },
  { id: 'board', label: '게시판' },
  { id: 'about', label: '소개' },
]

// 채널 화면 본체 — 채널 정보를 불러와 배너와 탭(동영상·재생목록·게시판·소개)을 보여준다.
export default function ChannelContent({ channelId }) {
  const { account, requireLogin, openLogin } = useSession()
  const showToast = useToast()
  // status: 'loading' | 'ready' | 'missing' | 'error'
  const [state, setState] = useState({ status: 'loading', channel: null })
  const [activeTab, setActiveTab] = useState('videos')
  // 재생목록 탭은 처음 열 때 불러오고, 그 뒤로는 탭을 오가도 다시 받지 않도록 계속 그려 둔다.
  const [playlistsOpened, setPlaylistsOpened] = useState(false)
  const [subscribing, setSubscribing] = useState(false)
  const tabRefs = useRef({})

  // 소유자 여부·구독 여부가 로그인 상태에 달려 있으므로 세션 확인 뒤에 불러오고,
  // 이 화면에서 로그인/로그아웃하면 다시 불러온다.
  const viewer = account === undefined ? undefined : (account?.username ?? null)

  useEffect(() => {
    if (viewer === undefined) return
    const controller = new AbortController()
    fetchChannel(channelId, 1, { signal: controller.signal })
      .then((channel) => setState({ status: 'ready', channel }))
      .catch((error) => {
        if (controller.signal.aborted) return
        setState({ status: error.status === 404 ? 'missing' : 'error', channel: null })
      })
    return () => controller.abort()
  }, [channelId, viewer])

  const channel = state.channel

  useEffect(() => {
    if (!channel?.name) return
    const previous = document.title
    document.title = `${channel.name} - video_web`
    return () => {
      document.title = previous
    }
  }, [channel?.name])

  function selectTab(id, focus = false) {
    setActiveTab(id)
    if (id === 'playlists') setPlaylistsOpened(true)
    if (focus) tabRefs.current[id]?.focus()
  }

  // 탭 목록 안에서는 좌우 방향키로 이동한다(WAI-ARIA tabs 패턴).
  function handleTabKey(event, index) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step) return
    event.preventDefault()
    selectTab(TABS[(index + step + TABS.length) % TABS.length].id, true)
  }

  async function toggleSubscribe() {
    if (subscribing || !requireLogin()) return
    setSubscribing(true)
    try {
      const response = await authFetch(`/channel/${encodeURIComponent(channelId)}/subscribe`, {
        method: channel.is_subscribed ? 'DELETE' : 'POST',
      })
      if (response.status === 401) {
        openLogin()
        return
      }
      if (!response.ok) throw new Error('Subscribe failed')
      const data = await response.json()
      setState((current) => ({
        ...current,
        channel: { ...current.channel, is_subscribed: data.subscribed, subscribe_num: data.subscribe_num },
      }))
    } catch {
      showToast('구독을 반영하지 못했습니다.')
    } finally {
      setSubscribing(false)
    }
  }

  if (state.status !== 'ready') {
    return (
      <>
        <Header />
        <main className={styles.message}>
          {state.status === 'loading' && <p role="status">채널을 불러오는 중…</p>}
          {state.status === 'missing' && (
            <>
              <p role="alert">채널을 찾을 수 없습니다.</p>
              <Link to="/">홈으로 가기</Link>
            </>
          )}
          {state.status === 'error' && <p role="alert">채널을 불러오지 못했습니다.</p>}
        </main>
      </>
    )
  }

  return (
    <>
      <Header />
      <div className={styles.page}>
        <ChannelBanner
          channel={channel}
          subscribing={subscribing}
          onToggleSubscribe={toggleSubscribe}
        />

        <div className={styles.tabs} role="tablist" aria-label="채널 탭">
          {TABS.map(({ id, label }, index) => (
            <button
              key={id}
              ref={(element) => {
                tabRefs.current[id] = element
              }}
              id={`channel-tab-${id}`}
              className={styles.tab}
              type="button"
              role="tab"
              aria-selected={activeTab === id}
              aria-controls={`channel-panel-${id}`}
              tabIndex={activeTab === id ? 0 : -1}
              onClick={() => selectTab(id)}
              onKeyDown={(event) => handleTabKey(event, index)}
            >
              {label}
            </button>
          ))}
          <div className={styles.tools}>
            <button className={styles.tool} type="button" disabled title="정렬 기능은 준비 중입니다">
              최신순
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
            </button>
            <button className={styles.tool} type="button" disabled title="채널 내 검색은 준비 중입니다">
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" /></svg>
              채널 내 검색
            </button>
          </div>
        </div>

        <section
          id="channel-panel-videos"
          className={styles.videosPanel}
          role="tabpanel"
          aria-labelledby="channel-tab-videos"
          hidden={activeTab !== 'videos'}
        >
          {/* 소유자에게는 비공개·처리 중 영상까지 보이므로 로그인 상태가 바뀌면 목록을 새로 시작한다. */}
          <ChannelVideos key={viewer ?? 'anonymous'} channelId={channelId} initial={channel} />
        </section>

        <section
          id="channel-panel-playlists"
          className={styles.panel}
          role="tabpanel"
          aria-labelledby="channel-tab-playlists"
          hidden={activeTab !== 'playlists'}
        >
          {playlistsOpened && <ChannelPlaylists channelId={channelId} />}
        </section>

        <section
          id="channel-panel-board"
          className={styles.panel}
          role="tabpanel"
          aria-labelledby="channel-tab-board"
          hidden={activeTab !== 'board'}
        >
          {/* 게시판은 아직 백엔드가 없다. */}
          <p className={styles.pending}>게시판 기능은 준비 중입니다.</p>
        </section>

        <section
          id="channel-panel-about"
          className={styles.panel}
          role="tabpanel"
          aria-labelledby="channel-tab-about"
          hidden={activeTab !== 'about'}
        >
          <ChannelAbout channel={channel} />
        </section>
      </div>
    </>
  )
}
