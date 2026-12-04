import styles from '../style/ChannelAbout.module.css'

// 소개 탭 — 채널 설명 전문과 구독자·총 조회수·개설일.
export default function ChannelAbout({ channel }) {
  const createdAt = channel.created_at
    ? new Date(channel.created_at).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' })
    : ''

  const stats = [
    { label: '구독자', value: `${(channel.subscribe_num ?? 0).toLocaleString('ko-KR')}명` },
    { label: '총 조회수', value: `${(channel.total_views ?? 0).toLocaleString('ko-KR')}회` },
    { label: '개설일', value: createdAt, small: true },
  ]

  return (
    <div className={styles.layout}>
      <p className={styles.description}>
        {channel.description || <span className={styles.empty}>채널 설명이 없습니다.</span>}
      </p>
      <dl className={styles.stats}>
        {stats.map(({ label, value, small }) => (
          <div key={label} className={styles.stat}>
            <dt>{label}</dt>
            <dd className={small ? styles.small : undefined}>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
