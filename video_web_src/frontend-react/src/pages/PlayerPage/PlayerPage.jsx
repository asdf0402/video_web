import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { useSession } from '../../contexts/session.js'
import Header from '../../shared_components/Header.jsx'
import Comments from './components/Comments.jsx'
import VideoInfo from './components/VideoInfo.jsx'
import VideoPlayer from './components/VideoPlayer.jsx'
import { fetchPlayback } from './playback.js'
import styles from './style/PlayerPage.module.css'

// 다른 영상으로 이동하면 상태를 통째로 새로 시작하도록 videoId를 key로 쓴다.
export default function PlayerPage() {
  const { videoId } = useParams()
  return <PlayerContent key={videoId} videoId={videoId} />
}

function PlayerContent({ videoId }) {
  const { account } = useSession()
  // status: 'loading' | 'ready' | 'missing' | 'error'
  const [state, setState] = useState({ status: 'loading', playback: null })
  // 세션 확인(만료된 토큰 갱신 포함)이 끝난 뒤에 재생 데이터를 받아야 로그인 사용자로 집계된다
  // (시청 기록·좋아요 여부·이어보기 위치). 먼저 보내면 비로그인으로 처리된다.
  const sessionChecked = account !== undefined

  useEffect(() => {
    if (!sessionChecked) return
    const controller = new AbortController()
    // 첫 로드만 새 시청으로 센다(조회수·시청 기록). 이후 재조회는 count=0.
    // 개발 모드 StrictMode가 effect를 한 번 더 실행할 때 취소된 요청은 보내지 않는다
    // (보내면 조회수가 두 번 올라간다).
    Promise.resolve()
      .then(() => {
        if (controller.signal.aborted) throw new DOMException('Aborted', 'AbortError')
        return fetchPlayback(videoId, { count: true, signal: controller.signal })
      })
      .then((playback) => setState({ status: 'ready', playback }))
      .catch((error) => {
        if (controller.signal.aborted) return
        setState({ status: error.status === 404 ? 'missing' : 'error', playback: null })
      })
    return () => controller.abort()
  }, [videoId, sessionChecked])

  useEffect(() => {
    if (!state.playback?.title) return
    const previous = document.title
    document.title = `${state.playback.title} - video_web`
    return () => {
      document.title = previous
    }
  }, [state.playback?.title])

  // 처리 중이던 영상이 ready가 되면 재생 데이터를 새로 받아 교체한다.
  // 기존 화면의 location.reload()처럼 이때를 정상 시청 1회로 센다.
  const handleReady = useCallback(async () => {
    try {
      setState({ status: 'ready', playback: await fetchPlayback(videoId, { count: true }) })
    } catch {
      // 다음 폴링/새로고침에서 다시 시도된다.
    }
  }, [videoId])

  const { status, playback } = state

  return (
    <>
      <Header />
      <div className={styles.page}>
        {status === 'ready' ? (
          <>
            <div className={styles.main}>
              <VideoPlayer
                key={playback.status}
                videoId={videoId}
                playback={playback}
                onReady={handleReady}
              />
              <VideoInfo videoId={videoId} playback={playback} />
            </div>
            <Comments videoId={videoId} enabled={playback.status === 'ready'} />
          </>
        ) : (
          <div className={styles.main}>
            <div className={styles.screenPlaceholder}>
              {status === 'loading' && <p role="status">영상을 불러오는 중…</p>}
              {status === 'missing' && <p role="alert">영상을 찾을 수 없습니다.</p>}
              {status === 'error' && <p role="alert">영상을 불러오지 못했습니다.</p>}
            </div>
          </div>
        )}
      </div>
    </>
  )
}
