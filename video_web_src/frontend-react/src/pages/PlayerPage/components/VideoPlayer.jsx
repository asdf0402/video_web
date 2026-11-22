import { useCallback, useEffect, useRef, useState } from 'react'
import { useSession } from '../../../contexts/session.js'
import { formatDuration } from '../../../utils/format.js'
import { fetchPlayback, pickInitialSource, readPlaybackSettings } from '../playback.js'
import styles from '../style/VideoPlayer.module.css'

const POLL_INTERVAL_MS = 10_000
const REPORT_INTERVAL_MS = 10_000
const REFRESH_COOLDOWN_MS = 3_000
const SEEK_STEP_SEC = 5

const NOTICE = {
  processing: '영상을 처리 중입니다.\n처리가 끝나면 자동으로 재생됩니다.',
  failed: '영상 변환에 실패했습니다.\n영상을 다시 업로드해 주세요.',
  nosource: '재생할 수 있는 영상이 없습니다.',
}

const icons = {
  play: <path d="M8 5v14l11-7z" />,
  pause: <path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z" />,
  volume: <path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 7.97v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z" />,
  muted: <path d="M16.5 12A4.5 4.5 0 0 0 14 7.97v2.21l2.45 2.45c.03-.2.05-.41.05-.63zm2.5 0c0 .94-.2 1.82-.54 2.64l1.51 1.51A8.796 8.796 0 0 0 21 12c0-4.28-2.99-7.86-7-8.77v2.06c2.89.86 5 3.54 5 6.71zM4.27 3L3 4.27 7.73 9H3v6h4l5 5v-6.73l4.25 4.25c-.67.52-1.42.93-2.25 1.18v2.06A8.99 8.99 0 0 0 17.73 19L19 20.27 20.27 19 5.27 4 4.27 3zM12 4L9.91 6.09 12 8.18V4z" />,
  fullscreen: <path d="M7 14H5v5h5v-2H7v-3zm-2-4h2V7h3V5H5v5zm12 7h-3v2h5v-5h-2v3zM14 5v2h3v3h2V5h-5z" />,
  exitFullscreen: <path d="M5 16h3v3h2v-5H5v2zm3-8H5v2h5V5H8v3zm6 11h2v-3h3v-2h-5v5zm2-11V5h-2v5h5V8h-3z" />,
}

function Icon({ name }) {
  return <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">{icons[name]}</svg>
}

// 처리 중이면 ready가 될 때까지 폴링하고, ready면 커스텀 컨트롤로 재생한다.
// 상태(processing → ready)가 바뀌면 부모가 key로 이 컴포넌트를 새로 만든다.
export default function VideoPlayer({ videoId, playback, onReady }) {
  const { account } = useSession()
  const [settings] = useState(readPlaybackSettings)
  const [initial] = useState(() => (
    playback.status === 'ready' ? pickInitialSource(playback, settings.quality) : { url: null, resolution: null }
  ))
  const [source, setSource] = useState(initial)
  const [qualities, setQualities] = useState(playback.qualities ?? [])
  const [notice, setNotice] = useState(() => {
    if (playback.status === 'processing') return NOTICE.processing
    if (playback.status === 'failed') return NOTICE.failed
    return initial.url ? '' : NOTICE.nosource
  })

  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [volume, setVolume] = useState(1)
  const [muted, setMuted] = useState(false)
  const [qualityOpen, setQualityOpen] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)

  const videoRef = useRef(null)
  const screenRef = useRef(null)
  const trackRef = useRef(null)
  const qualityRef = useRef(null)
  // 소스를 바꾼 뒤 메타데이터가 오면 복원할 위치·재생 상태(화질 전환, URL 복구, 이어보기).
  const pendingRestore = useRef(
    Number(playback.resume_position_sec) > 0 ? { time: Number(playback.resume_position_sec), play: false } : null,
  )
  // 우리가 넣은 소스에서 마지막으로 재생하던 위치·상태. 소스 로드가 실패하면 <video>가 위치를 0으로
  // 되돌려 버리므로, URL 복구 때는 이 값으로 이어 간다.
  const lastGood = useRef({ time: 0, play: false })
  const lastVolume = useRef(1)
  const refresh = useRef({ running: false, at: 0 })
  const report = useRef({ at: 0, disabled: false })

  // ── 처리 중 폴링 ──────────────────────────────────────────
  useEffect(() => {
    if (playback.status !== 'processing') return
    let timer
    let active = true

    function poll() {
      timer = setTimeout(async () => {
        try {
          const latest = await fetchPlayback(videoId)
          if (!active) return
          if (latest.status === 'ready') {
            onReady()
            return
          }
          if (latest.status === 'failed') {
            setNotice(NOTICE.failed)
            return
          }
        } catch {
          // 일시적 실패는 다음 폴링에서 다시 시도한다.
        }
        if (active) poll()
      }, POLL_INTERVAL_MS)
    }

    poll()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [playback.status, videoId, onReady])

  // ── 시청 위치 보고(이어보기) ───────────────────────────────
  // 로그인 사용자만 보낸다. 실패는 모두 무시해 시청을 방해하지 않는다.
  const reportProgress = useCallback((beacon = false) => {
    const videoEl = videoRef.current
    if (!account || report.current.disabled || !videoEl) return
    const position = Math.floor(videoEl.currentTime || 0)
    if (position <= 0) return
    report.current.at = Date.now()
    const url = `/video/${encodeURIComponent(videoId)}/progress`
    const body = JSON.stringify({ position_sec: position })
    if (beacon && navigator.sendBeacon) {
      // 페이지를 떠나는 중에도 전송이 보장된다.
      navigator.sendBeacon(url, new Blob([body], { type: 'application/json' }))
      return
    }
    fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, keepalive: true })
      .then((response) => {
        if (response.status === 401) report.current.disabled = true
      })
      .catch(() => {})
  }, [account, videoId])

  useEffect(() => {
    function onHide() {
      if (document.visibilityState === 'hidden') reportProgress(true)
    }
    function onPageHide() {
      reportProgress(true)
    }
    window.addEventListener('pagehide', onPageHide)
    document.addEventListener('visibilitychange', onHide)
    return () => {
      window.removeEventListener('pagehide', onPageHide)
      document.removeEventListener('visibilitychange', onHide)
      // 앱 안에서 다른 화면으로 이동할 때(언마운트)도 마지막 위치를 남긴다.
      reportProgress(true)
    }
  }, [reportProgress])

  // ── 전체화면 / 화질 메뉴 바깥 클릭 ─────────────────────────
  useEffect(() => {
    function onChange() {
      setFullscreen(document.fullscreenElement === screenRef.current)
    }
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])

  useEffect(() => {
    if (!qualityOpen) return
    function onPointer(event) {
      if (!qualityRef.current?.contains(event.target)) setQualityOpen(false)
    }
    function onKey(event) {
      if (event.key === 'Escape') setQualityOpen(false)
    }
    document.addEventListener('pointerdown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [qualityOpen])

  // ── 동작 ───────────────────────────────────────────────────
  function togglePlay() {
    const videoEl = videoRef.current
    if (!videoEl || !source.url) return
    if (videoEl.paused) videoEl.play().catch(() => {})
    else videoEl.pause()
  }

  // 현재 위치·재생 상태를 기억한 채 소스를 바꾼다(화질 전환, URL 복구).
  function replaceSource(next) {
    const videoEl = videoRef.current
    pendingRestore.current = { time: videoEl?.currentTime ?? 0, play: videoEl ? !videoEl.paused : false }
    setSource(next)
  }

  function selectQuality(quality) {
    setQualityOpen(false)
    if (quality.resolution !== source.resolution) replaceSource({ url: quality.url, resolution: quality.resolution })
  }

  // presigned URL 만료(403) 등으로 소스 로드가 실패하면 새 URL을 받아 같은 화질·위치에서 이어 간다.
  async function refreshSource() {
    const now = Date.now()
    // 같은 오류로 error 이벤트가 연달아 올 수 있어 짧은 쿨다운으로 무한 반복을 막는다.
    if (refresh.current.running || now - refresh.current.at < REFRESH_COOLDOWN_MS) return
    refresh.current = { running: true, at: now }
    try {
      const latest = await fetchPlayback(videoId)
      const latestQualities = latest.qualities ?? []
      const same = latestQualities.find((quality) => quality.resolution === source.resolution)
      const url = same?.url ?? latest.default_url ?? latestQualities[0]?.url
      if (!url) return
      setQualities(latestQualities)
      pendingRestore.current = { ...lastGood.current }
      setSource({ url, resolution: same?.resolution ?? latestQualities[0]?.resolution ?? null })
    } catch {
      // 다음 오류 때 다시 시도한다.
    } finally {
      refresh.current.running = false
    }
  }

  function toggleMute() {
    const videoEl = videoRef.current
    if (!videoEl) return
    if (videoEl.muted || videoEl.volume === 0) {
      videoEl.muted = false
      videoEl.volume = lastVolume.current || 1
    } else {
      lastVolume.current = videoEl.volume
      videoEl.muted = true
    }
  }

  function changeVolume(value) {
    const videoEl = videoRef.current
    if (!videoEl) return
    videoEl.volume = value
    videoEl.muted = value === 0
    if (value > 0) lastVolume.current = value
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
    else screenRef.current.requestFullscreen?.().catch(() => {})
  }

  function seekTo(time) {
    const videoEl = videoRef.current
    if (!videoEl || !videoEl.duration) return
    videoEl.currentTime = Math.min(videoEl.duration, Math.max(0, time))
    setCurrentTime(videoEl.currentTime)
  }

  // 클릭·드래그 위치 → 재생 위치. 트랙 너비 기준으로 환산해야 채움 길이와 탐색 지점이 맞는다.
  function seekFromPointer(event) {
    const rect = trackRef.current.getBoundingClientRect()
    const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width))
    seekTo(ratio * (videoRef.current?.duration || 0))
  }

  // ── <video> 이벤트 ─────────────────────────────────────────
  function handleLoadedMetadata() {
    const videoEl = videoRef.current
    setDuration(videoEl.duration || 0)
    // load()가 재생 속도를 초기화하므로 소스가 바뀔 때마다 설정 속도를 다시 적용한다.
    if (settings.speed) videoEl.playbackRate = settings.speed
    const restore = pendingRestore.current
    pendingRestore.current = null
    if (restore) {
      if (restore.time > 0 && restore.time < videoEl.duration) videoEl.currentTime = restore.time
      if (restore.play) videoEl.play().catch(() => {})
    }
  }

  function handleTimeUpdate() {
    const videoEl = videoRef.current
    setCurrentTime(videoEl.currentTime)
    if (videoEl.currentSrc === source.url && !videoEl.error && videoEl.readyState >= 1) {
      lastGood.current = { time: videoEl.currentTime, play: !videoEl.paused }
    }
    if (!videoEl.paused && Date.now() - report.current.at >= REPORT_INTERVAL_MS) reportProgress()
  }

  function handleVolumeChange() {
    const videoEl = videoRef.current
    setVolume(videoEl.volume)
    setMuted(videoEl.muted || videoEl.volume === 0)
  }

  const percent = duration ? (currentTime / duration) * 100 : 0
  const showControls = Boolean(source.url) && !notice

  return (
    <div
      ref={screenRef}
      className={styles.screen}
      data-paused={!playing || undefined}
      onClick={(event) => {
        if (event.target === videoRef.current) togglePlay()
      }}
    >
      <video
        ref={videoRef}
        className={styles.video}
        src={source.url ?? undefined}
        playsInline
        preload="metadata"
        onLoadedMetadata={handleLoadedMetadata}
        onTimeUpdate={handleTimeUpdate}
        onPlay={() => setPlaying(true)}
        onPause={() => {
          setPlaying(false)
          reportProgress()
        }}
        onEnded={() => setPlaying(false)}
        onVolumeChange={handleVolumeChange}
        onError={() => {
          if (source.url) refreshSource()
        }}
      />

      {notice && <div className={styles.notice} role="status">{notice}</div>}

      {showControls && (
        <>
          <div
            className={styles.progress}
            role="slider"
            tabIndex={0}
            aria-label="재생 위치"
            aria-valuemin={0}
            aria-valuemax={Math.floor(duration)}
            aria-valuenow={Math.floor(currentTime)}
            aria-valuetext={`${formatDuration(currentTime)} / ${formatDuration(duration)}`}
            onPointerDown={(event) => {
              event.currentTarget.setPointerCapture(event.pointerId)
              seekFromPointer(event)
            }}
            onPointerMove={(event) => {
              if (event.currentTarget.hasPointerCapture(event.pointerId)) seekFromPointer(event)
            }}
            onKeyDown={(event) => {
              if (event.key === 'ArrowLeft') seekTo(currentTime - SEEK_STEP_SEC)
              else if (event.key === 'ArrowRight') seekTo(currentTime + SEEK_STEP_SEC)
              else return
              event.preventDefault()
            }}
          >
            <div ref={trackRef} className={styles.track}>
              <div className={styles.fill} style={{ width: `${percent}%` }} />
              <div className={styles.thumb} style={{ left: `${percent}%` }} />
            </div>
          </div>

          <div className={styles.controls}>
            <div className={styles.group}>
              <button className={styles.button} type="button" aria-label={playing ? '일시정지' : '재생'} onClick={togglePlay}>
                <Icon name={playing ? 'pause' : 'play'} />
              </button>
              <div className={styles.group}>
                <button className={styles.button} type="button" aria-label={muted ? '음소거 해제' : '음소거'} onClick={toggleMute}>
                  <Icon name={muted ? 'muted' : 'volume'} />
                </button>
                <input
                  className={styles.volume}
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  aria-label="음량"
                  value={muted ? 0 : volume}
                  onChange={(event) => changeVolume(Number(event.target.value))}
                />
              </div>
              <span className={styles.time}>
                {formatDuration(currentTime)} / {formatDuration(duration)}
              </span>
            </div>

            <div className={styles.group}>
              {qualities.length > 0 && (
                <div ref={qualityRef} className={styles.qualityWrap}>
                  <button
                    className={`${styles.button} ${styles.qualityButton}`}
                    type="button"
                    aria-label="화질"
                    aria-haspopup="menu"
                    aria-expanded={qualityOpen}
                    onClick={() => setQualityOpen((open) => !open)}
                  >
                    {source.resolution ? `${source.resolution}p` : '자동'}
                  </button>
                  {qualityOpen && (
                    <div className={styles.qualityMenu} role="menu" aria-label="화질">
                      {qualities.map((quality) => (
                        <button
                          key={quality.resolution}
                          type="button"
                          role="menuitemradio"
                          aria-checked={quality.resolution === source.resolution}
                          onClick={() => selectQuality(quality)}
                        >
                          {quality.resolution}p
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
              <button
                className={styles.button}
                type="button"
                aria-label={fullscreen ? '전체화면 종료' : '전체화면'}
                onClick={toggleFullscreen}
              >
                <Icon name={fullscreen ? 'exitFullscreen' : 'fullscreen'} />
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
