import { Link } from 'react-router'
import styles from '../style/ChannelBanner.module.css'

// 채널 상단 배너 — 아바타·이름·구독자/영상 수·설명(2줄)과 구독/관리 버튼.
// 전체 설명과 통계는 소개 탭에 있다.
export default function ChannelBanner({ channel, subscribing, onToggleSubscribe }) {
  return (
    <div className={styles.banner}>
      {channel.avatar_url
        ? <img className={styles.avatar} src={channel.avatar_url} alt="" />
        : <span className={styles.avatar} aria-hidden="true">{(channel.name?.[0] ?? '?').toUpperCase()}</span>}

      <div className={styles.meta}>
        <h1 className={styles.name}>{channel.name}</h1>
        <div className={styles.stats}>
          <span>구독자 {(channel.subscribe_num ?? 0).toLocaleString('ko-KR')}명</span>
          <span aria-hidden="true">·</span>
          <span>영상 {channel.video_count.toLocaleString('ko-KR')}개</span>
        </div>
        {channel.description && <p className={styles.description}>{channel.description}</p>}
      </div>

      <div className={styles.actions}>
        {channel.is_owner ? (
          // 버튼을 숨기는 건 편의일 뿐이고, 실제 차단은 서버가 관리 화면에서 소유권을 확인해 처리한다.
          <Link className={styles.manage} to={`/channel/${encodeURIComponent(channel.id)}/manage`}>
            채널 관리
          </Link>
        ) : (
          <>
            <button
              className={styles.subscribe}
              type="button"
              aria-pressed={channel.is_subscribed}
              disabled={subscribing}
              onClick={onToggleSubscribe}
            >
              {channel.is_subscribed ? '구독 중' : '구독'}
            </button>
            <button className={styles.bell} type="button" disabled title="알림 기능은 준비 중입니다" aria-label="알림 설정">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
                <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
              </svg>
            </button>
          </>
        )}
      </div>
    </div>
  )
}
