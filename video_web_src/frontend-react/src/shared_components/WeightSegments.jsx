import styles from './style/WeightSegments.module.css'

const CELLS = 10
const MIN = 0
const MAX = 10

// 0~10 가중치 세그먼트 컨트롤 — 홈 프로파일 패널과 설정 화면이 함께 쓴다.
// input[type=range]는 브라우저마다 렌더가 달라 쓰지 않고, 10칸을 그린 컨테이너가 slider 역할을 한다.
// 클릭으로는 1~10만 나와 0에 닿을 수 없으므로 방향키/Home/End 조작이 필수다.
// 치수는 쓰는 쪽이 --seg-h / --seg-gap CSS 변수로 정한다.
export default function WeightSegments({ value, label, onChange, className = '' }) {
  function handleKeyDown(event) {
    const keys = {
      ArrowLeft: value - 1,
      ArrowDown: value - 1,
      ArrowRight: value + 1,
      ArrowUp: value + 1,
      Home: MIN,
      End: MAX,
    }
    if (!(event.key in keys)) return
    event.preventDefault()
    const next = Math.max(MIN, Math.min(MAX, keys[event.key]))
    if (next !== value) onChange(next)
  }

  return (
    <div
      className={`${styles.segments} ${className}`}
      role="slider"
      tabIndex={0}
      aria-label={`${label} 가중치`}
      aria-valuemin={MIN}
      aria-valuemax={MAX}
      aria-valuenow={value}
      onKeyDown={handleKeyDown}
    >
      {Array.from({ length: CELLS }, (_, index) => (
        <span
          key={index}
          className={styles.cell}
          data-filled={index < value || undefined}
          onClick={() => onChange(index + 1)}
        />
      ))}
    </div>
  )
}
