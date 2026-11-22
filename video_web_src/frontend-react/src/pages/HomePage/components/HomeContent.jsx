import { useCallback, useEffect, useRef, useState } from 'react'
import { authFetch } from '../../../authSession.js'
import LibraryPage from './LibraryPage.jsx'
import ProfileBar from './ProfileBar.jsx'
import VideoFeed from './VideoFeed.jsx'
import styles from '../style/HomePage.module.css'

const emptyFeed = { videos: [], nextPage: 1, hasMore: true, status: 'idle' }

export default function HomeContent({ username, activeTab, suspended = false, categoryId, onCategoryChange }) {
  const [seed] = useState(() => (globalThis.crypto?.randomUUID?.() ?? String(Math.random())).slice(0, 16))
  const [feeds, setFeeds] = useState({})
  const entries = useRef({})
  const requests = useRef(new Map())
  const [categories, setCategories] = useState(null)
  const [categoryError, setCategoryError] = useState(false)
  const [categoryAttempt, setCategoryAttempt] = useState(0)

  const homeLoaded = (feeds.home?.nextPage ?? 1) > 1
  const accountChecked = username !== undefined
  const categoryMode = activeTab === 'category'
  const shouldLoadCategories = homeLoaded || categoryMode
  let feedKey = 'home'
  if (activeTab === 'library') feedKey = null
  else if (activeTab === 'subscriptions') feedKey = username ? 'subscriptions' : null
  else if (categoryMode && categoryId != null) feedKey = `category:${categoryId}`

  useEffect(() => {
    const pending = requests.current
    return () => {
      for (const controller of pending.values()) controller.abort()
      pending.clear()
    }
  }, [])

  const loadPage = useCallback(async (key, firstPageOnly = false) => {
    const feed = entries.current[key] ?? emptyFeed
    if (requests.current.has(key) || !feed.hasMore || (firstPageOnly && feed.nextPage !== 1)) return

    const controller = new AbortController()
    const { signal } = controller
    requests.current.set(key, controller)

    function publish(next) {
      entries.current = { ...entries.current, [key]: next }
      setFeeds(entries.current)
    }

    publish({ ...feed, status: 'loading' })

    const subscriptions = key === 'subscriptions'
    const params = new URLSearchParams({ page: feed.nextPage, seed })
    if (key.startsWith('category:')) params.set('category', key.slice('category:'.length))
    const path = subscriptions ? '/videos/subscriptions' : '/videos'
    const url = `${path}?${params}`

    try {
      // StrictMode가 첫 effect를 다시 실행할 때 취소된 요청을 보내지 않는다.
      await Promise.resolve()
      if (signal.aborted) return
      const response = await (subscriptions ? authFetch : fetch)(url, { signal })
      if (!response.ok) throw new Error('Feed request failed')
      const data = await response.json()
      if (signal.aborted) return

      const existingIds = new Set(feed.videos.map((video) => video.id))
      const videos = [...feed.videos, ...data.videos.filter((video) => !existingIds.has(video.id))]
      publish({
        videos,
        nextPage: feed.nextPage + 1,
        hasMore: data.videos.length > 0 && videos.length < data.total,
        status: 'ready',
      })
    } catch {
      if (!signal.aborted) publish({ ...feed, status: 'error' })
    } finally {
      if (requests.current.get(key) === controller) requests.current.delete(key)
    }
  }, [seed])

  useEffect(() => {
    if (accountChecked) loadPage('home', true)
  }, [accountChecked, loadPage])

  useEffect(() => {
    if (accountChecked && feedKey && feedKey !== 'home') loadPage(feedKey, true)
  }, [accountChecked, feedKey, loadPage])

  useEffect(() => {
    if (homeLoaded && username) loadPage('subscriptions', true)
  }, [homeLoaded, username, loadPage])

  useEffect(() => {
    if (!shouldLoadCategories || categories !== null) return
    const controller = new AbortController()
    const { signal } = controller

    fetch('/categories', { signal })
      .then((response) => {
        if (!response.ok) throw new Error('Category request failed')
        return response.json()
      })
      .then((data) => {
        if (!signal.aborted) setCategories(data.categories)
      })
      .catch(() => {
        if (!signal.aborted) setCategoryError(true)
      })

    return () => controller.abort()
  }, [shouldLoadCategories, categories, categoryAttempt])

  // 추천 가중치를 저장하면 서버가 개인화 순서를 다시 계산하므로 해당 피드를 1페이지부터 다시 받는다.
  const resetFeed = useCallback((key) => {
    requests.current.get(key)?.abort()
    requests.current.delete(key)
    entries.current = { ...entries.current, [key]: emptyFeed }
    setFeeds(entries.current)
    loadPage(key, true)
  }, [loadPage])

  const loadMore = useCallback(() => {
    if (feedKey) loadPage(feedKey)
  }, [feedKey, loadPage])

  // 재생목록 상세를 보는 동안(suspended) 라이브러리는 내려 두었다가, 돌아오면 새로 불러온다
  // (상세에서 영상을 빼거나 재생목록을 지웠을 수 있으므로).
  if (activeTab === 'library') return suspended ? null : <LibraryPage />

  return (
    <main>
      {activeTab === 'home' && accountChecked && (
        <ProfileBar username={username} onSaved={() => resetFeed('home')} />
      )}
      {categoryMode && (
        <div className={styles.categories} aria-label="카테고리" role="group">
          <button type="button" aria-pressed={categoryId === null} onClick={() => onCategoryChange(null)}>
            전체
          </button>
          {categories?.map(({ id, name }) => (
            <button
              key={id}
              type="button"
              aria-pressed={categoryId === id}
              onClick={() => onCategoryChange(id)}
            >
              {name}
            </button>
          ))}
          {categoryError && (
            <button type="button" onClick={() => {
              setCategoryError(false)
              setCategoryAttempt((attempt) => attempt + 1)
            }}>
              카테고리 다시 불러오기
            </button>
          )}
        </div>
      )}
      {accountChecked && activeTab === 'subscriptions' && !username ? (
        <p>구독 피드를 보려면 로그인해 주세요.</p>
      ) : (
        <VideoFeed feed={feeds[feedKey] ?? emptyFeed} onMore={loadMore} />
      )}
    </main>
  )
}
