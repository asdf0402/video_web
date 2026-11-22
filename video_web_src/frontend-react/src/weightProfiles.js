// 추천 가중치 프로파일 스토어 — 기존 weights-store.js를 옮긴 것. 홈 프로파일 바와 설정 화면이 공유한다.
//
// 서버(RecommendProfile)는 유저당 활성 가중치 벡터 "하나"만 저장한다. 이름 붙은 여러 프로파일은
// 아직 프런트 전용 개념이라 localStorage(= 저장 전 초안)에 두고, 「저장」에서 활성 프로파일의
// 벡터만 PUT /me/category-weights 로 커밋한다. 다른 탭에서의 변경은 storage 이벤트로 따라간다.
//
// React에서는 useWeightProfiles()로 구독한다(useSyncExternalStore). 스냅샷은 변경마다
// 새 객체로 교체하므로 그대로 렌더에 써도 된다.
import { useSyncExternalStore } from 'react'
import { authFetch } from './authSession.js'

const STORAGE_KEY = 'vw_weight_profiles'
const ENDPOINT = '/me/category-weights'
const MIN = 0
const MAX = 10
const NAME_LIMIT = 20

// status: 'idle' | 'loading' | 'ready'
// profiles: [{ id, name, weights: number[] }]
let state = { status: 'idle', names: [], profiles: [], activeId: null, serverWeights: null }
const listeners = new Set()
let loadRequest

export const clampWeight = (value) => Math.max(MIN, Math.min(MAX, Math.round(Number(value) || 0)))
const newId = () => (globalThis.crypto?.randomUUID?.() ?? `p${Date.now()}${Math.random()}`).slice(0, 12)

function emit(next) {
  state = { ...state, ...next }
  for (const listener of listeners) listener()
}

/** 길이를 카테고리 수에 맞추고 각 값을 0~10 정수로 강제한다. */
function normalize(weights, length = state.names.length) {
  const source = Array.isArray(weights) ? weights : []
  return Array.from({ length: length || source.length }, (_, index) => clampWeight(source[index] ?? 5))
}

function readDraft(length) {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY))
    if (!Array.isArray(parsed?.profiles) || parsed.profiles.length === 0) return null
    // 손상된 값이 들어와도 UI가 죽지 않도록 형태를 강제한다.
    const profiles = parsed.profiles.map((profile) => ({
      id: String(profile?.id ?? newId()),
      name: String(profile?.name ?? '기본').slice(0, NAME_LIMIT),
      weights: normalize(profile?.weights, length),
    }))
    const activeId = profiles.some((profile) => profile.id === parsed.activeId)
      ? parsed.activeId
      : profiles[0].id
    return { profiles, activeId }
  } catch {
    return null
  }
}

function writeDraft({ profiles, activeId }) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ profiles, activeId }))
  } catch {
    // 사파리 프라이빗 모드 등 — 저장만 실패하고 화면 동작은 유지한다.
  }
}

/** 상태를 바꾸고 localStorage 초안에도 반영한다. */
function updateDraft(next) {
  emit(next)
  writeDraft(state)
}

function mapActive(fn) {
  return state.profiles.map((profile) => (profile.id === state.activeId ? fn(profile) : profile))
}

/** "기본" → "기본 2", "기본 2" → "기본 3" */
function nextName(base) {
  const match = /^(.*?)\s*(\d+)$/.exec(base)
  const stem = (match ? match[1] : base).trim() || '기본'
  let number = match ? Number(match[2]) + 1 : 2
  const taken = new Set(state.profiles.map((profile) => profile.name))
  while (taken.has(`${stem} ${number}`)) number += 1
  return `${stem} ${number}`.slice(0, NAME_LIMIT)
}

/**
 * 서버에서 카테고리 순서/이름과 현재 커밋된 가중치를 받아 로컬 초안과 맞춘다.
 * 로그인 상태가 바뀌면(비로그인 기본값 ↔ 내 저장값) 다시 불러야 하므로 매번 서버를 읽는다.
 */
export function loadWeightProfiles() {
  loadRequest ??= (async () => {
    if (state.status === 'idle') emit({ status: 'loading' })
    let names = state.names
    let serverWeights = null
    try {
      const response = await authFetch(ENDPOINT, { headers: { Accept: 'application/json' } })
      if (!response.ok) throw new Error('Weights request failed')
      const data = await response.json()
      const ordered = [...data.categories].sort((a, b) => a.category_index - b.category_index)
      names = ordered.map((category) => category.category_name)
      serverWeights = ordered.map((category) => clampWeight(category.weight))
    } catch {
      // 서버를 못 읽어도 초안만으로 편집은 할 수 있게 둔다(저장은 실패로 알린다).
    }

    const draft = readDraft(names.length) ?? (() => {
      const id = newId()
      return { profiles: [{ id, name: '기본', weights: normalize(serverWeights, names.length) }], activeId: id }
    })()
    emit({ status: 'ready', names, serverWeights, ...draft })
    writeDraft(state)
  })().finally(() => {
    loadRequest = undefined
  })
  return loadRequest
}

export const weightProfiles = {
  setActive(id) {
    if (id !== state.activeId && state.profiles.some((profile) => profile.id === id)) {
      updateDraft({ activeId: id })
    }
  },
  rename(name) {
    updateDraft({ profiles: mapActive((profile) => ({ ...profile, name: String(name).slice(0, NAME_LIMIT) })) })
  },
  setWeight(index, value) {
    updateDraft({
      profiles: mapActive((profile) => ({
        ...profile,
        weights: profile.weights.map((weight, i) => (i === index ? clampWeight(value) : weight)),
      })),
    })
  },
  setAllWeights(value) {
    updateDraft({ profiles: mapActive((profile) => ({ ...profile, weights: profile.weights.map(() => clampWeight(value)) })) })
  },
  /** 현재 프로파일을 복제해 새 프로파일을 만들고 활성으로 바꾼다. */
  duplicateActive() {
    const source = getActiveProfile(state)
    if (!source) return
    const id = newId()
    updateDraft({
      profiles: [...state.profiles, { id, name: nextName(source.name), weights: [...source.weights] }],
      activeId: id,
    })
  },
  /** 프로파일이 2개 이상일 때만 삭제된다. */
  removeActive() {
    if (state.profiles.length < 2) return false
    const index = state.profiles.findIndex((profile) => profile.id === state.activeId)
    const profiles = state.profiles.filter((profile) => profile.id !== state.activeId)
    updateDraft({ profiles, activeId: profiles[Math.min(index, profiles.length - 1)].id })
    return true
  },
  /**
   * 활성 프로파일의 벡터를 서버에 커밋한다. 서버는 새 가중치로 추천을 재계산해 캐시를 채운 뒤에
   * 응답하므로 시간이 걸릴 수 있다. → 'ok' | 'unauthorized' | 'error'
   */
  async save() {
    const active = getActiveProfile(state)
    if (!active) return 'error'
    try {
      const response = await authFetch(ENDPOINT, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ weights: active.weights }),
      })
      if (response.status === 401) return 'unauthorized'
      if (!response.ok) return 'error'
      emit({ serverWeights: [...active.weights] })
      return 'ok'
    } catch {
      return 'error'
    }
  },
}

export function getActiveProfile(snapshot) {
  return snapshot.profiles.find((profile) => profile.id === snapshot.activeId) ?? null
}

/** 서버에 커밋된 값과 활성 프로파일이 다른지 (= 저장 안 된 변경) */
export function isDirty(snapshot) {
  const active = getActiveProfile(snapshot)
  if (!active || !snapshot.serverWeights) return false
  return active.weights.some((weight, index) => weight !== snapshot.serverWeights[index])
}

function subscribe(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

const getSnapshot = () => state

export function useWeightProfiles() {
  return useSyncExternalStore(subscribe, getSnapshot)
}

// 다른 탭/다른 화면에서 바뀐 초안을 따라간다(홈 ↔ 설정이 동시에 열려 있는 경우).
globalThis.addEventListener?.('storage', (event) => {
  if (event.key !== STORAGE_KEY || state.status !== 'ready') return
  const draft = readDraft(state.names.length)
  if (draft) emit(draft)
})
