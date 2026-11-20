import { useCallback, useEffect, useState } from 'react'
import Header from '../../shared_components/Header.jsx'
import Nav from '../../shared_components/Nav.jsx'
import LibraryPage from './components/LibraryPage.jsx'
import VideoFeed from './components/VideoFeed.jsx'
import useVideoFeeds, { emptyFeed } from './useVideoFeeds.js'
import styles from './HomePage.module.css'

export default function HomePage() {
  const [username, setUsername] = useState(undefined)
  const [activeTab, setActiveTab] = useState('home')
  const [categoryId, setCategoryId] = useState(null)

  function selectTab(tab) {
    setActiveTab(tab)
    if (tab === 'home') setCategoryId(null)
    window.scrollTo(0, 0)
  }

  return (
    <>
      <Header onSessionChange={setUsername} />
      <div className={styles.content}>
        <HomeContent
          key={JSON.stringify([username])}
          username={username}
          activeTab={activeTab}
          categoryId={categoryId}
          onCategoryChange={setCategoryId}
        />
      </div>
      <Nav activeTab={activeTab} onSelect={selectTab} />
    </>
  )
}

function HomeContent({ username, activeTab, categoryId, onCategoryChange }) {
  const { feeds, loadPage } = useVideoFeeds()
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

  const loadMore = useCallback(() => {
    if (feedKey) loadPage(feedKey)
  }, [feedKey, loadPage])

  if (activeTab === 'library') return <LibraryPage />

  return (
    <main>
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
