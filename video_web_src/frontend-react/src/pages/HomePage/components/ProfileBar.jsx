import { useEffect, useId, useRef, useState } from 'react'
import WeightSegments from '../../../shared_components/WeightSegments.jsx'
import {
  getActiveProfile,
  loadWeightProfiles,
  useWeightProfiles,
  weightProfiles,
} from '../../../weightProfiles.js'
import styles from '../style/ProfileBar.module.css'

function SlidersIcon() {
  // Lucide sliders-horizontal
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" />
    </svg>
  )
}

// 홈 상단 가중치 프로파일 칩 줄 + 편집 팝오버.
// username은 로그인 상태가 바뀔 때 서버 가중치를 다시 읽기 위한 값이다(비로그인 = 균등 기본값).
export default function ProfileBar({ username, onSaved }) {
  const snapshot = useWeightProfiles()
  const [panelOpen, setPanelOpen] = useState(false)
  const [status, setStatus] = useState('')
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState('')
  const rootRef = useRef(null)
  const panelId = useId()
  const nameId = useId()

  useEffect(() => {
    loadWeightProfiles()
  }, [username])

  useEffect(() => {
    if (!panelOpen) return

    function handlePointer(event) {
      if (!rootRef.current.contains(event.target)) setPanelOpen(false)
    }
    function handleKey(event) {
      if (event.key === 'Escape') setPanelOpen(false)
    }

    document.addEventListener('pointerdown', handlePointer)
    document.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('pointerdown', handlePointer)
      document.removeEventListener('keydown', handleKey)
    }
  }, [panelOpen])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), 3000)
    return () => clearTimeout(timer)
  }, [toast])

  function openPanel() {
    setStatus('')
    setPanelOpen(true)
  }

  function handleChip(id) {
    if (id === snapshot.activeId) {
      // 같은 칩을 다시 누르면 패널을 토글한다.
      if (panelOpen) setPanelOpen(false)
      else openPanel()
    } else {
      weightProfiles.setActive(id)
      openPanel()
    }
  }

  async function save() {
    if (saving) return
    setSaving(true)
    // PUT은 서버가 새 가중치로 추천을 재계산해 캐시에 채울 때까지 기다린다.
    setStatus('영상을 사용자에 맞게 재조정하고 있어요…')
    const result = await weightProfiles.save()
    setSaving(false)
    if (result === 'unauthorized') {
      setStatus('로그인이 필요합니다.')
    } else if (result === 'error') {
      setStatus('저장에 실패했습니다.')
    } else {
      setPanelOpen(false)
      setStatus('')
      setToast('추천 설정을 저장했습니다.')
      onSaved()
    }
  }

  if (snapshot.status !== 'ready') return <div className={styles.bar} aria-busy="true" />

  const active = getActiveProfile(snapshot)

  return (
    <div ref={rootRef} className={styles.root}>
      <div className={styles.bar} role="group" aria-label="추천 가중치 프로파일">
        {snapshot.profiles.map((profile) => (
          <button
            key={profile.id}
            className={styles.chip}
            type="button"
            aria-pressed={profile.id === snapshot.activeId}
            aria-expanded={profile.id === snapshot.activeId ? panelOpen : undefined}
            aria-controls={profile.id === snapshot.activeId && panelOpen ? panelId : undefined}
            onClick={() => handleChip(profile.id)}
          >
            <SlidersIcon />
            <span>{profile.name}</span>
          </button>
        ))}
        <button
          className={styles.add}
          type="button"
          aria-label="가중치 프로파일 추가"
          onClick={() => {
            weightProfiles.duplicateActive()
            openPanel()
          }}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
        </button>
      </div>

      {panelOpen && active && (
        <section id={panelId} className={styles.panel} aria-label="가중치 편집">
          <div className={styles.panelHead}>
            <label htmlFor={nameId} className={styles.panelLabel}>가중치 이름</label>
            <button className={styles.close} type="button" aria-label="닫기" onClick={() => setPanelOpen(false)}>
              ✕
            </button>
          </div>
          <input
            id={nameId}
            className={styles.name}
            maxLength={20}
            placeholder="이름"
            value={active.name}
            onChange={(event) => weightProfiles.rename(event.target.value)}
          />
          <p className={styles.description}>
            카테고리별로 0~10 가중치를 정하면 홈 피드 추천에 반영됩니다. (값이 높을수록 더 자주 추천)
          </p>

          <div className={styles.rows}>
            {snapshot.names.map((name, index) => (
              <div key={name} className={styles.row}>
                <span className={styles.rowLabel} title={name}>{name}</span>
                <WeightSegments
                  value={active.weights[index]}
                  label={name}
                  onChange={(next) => weightProfiles.setWeight(index, next)}
                />
                <span className={styles.rowValue}>{active.weights[index]}</span>
              </div>
            ))}
          </div>

          <div className={styles.actions}>
            <button className={styles.button} type="button" onClick={() => weightProfiles.setAllWeights(5)}>
              전체 5로
            </button>
            {snapshot.profiles.length > 1 && (
              <button
                className={`${styles.button} ${styles.danger}`}
                type="button"
                onClick={() => {
                  weightProfiles.removeActive()
                  setStatus('')
                }}
              >
                삭제
              </button>
            )}
            <button
              className={`${styles.button} ${styles.primary}`}
              type="button"
              disabled={saving}
              onClick={save}
            >
              {saving ? '저장 중…' : '저장'}
            </button>
          </div>
          {status && <p className={styles.status} role="status">{status}</p>}
        </section>
      )}

      {toast && <div className={styles.toast} role="status">{toast}</div>}
    </div>
  )
}
