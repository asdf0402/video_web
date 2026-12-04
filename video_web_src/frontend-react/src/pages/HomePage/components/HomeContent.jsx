import { useEffect, useState } from 'react'
import LibraryPage from './LibraryPage.jsx'
import ProfileBar from './ProfileBar.jsx'
import VideoFeed from './VideoFeed.jsx'
import styles from '../style/HomePage.module.css'

// 영상 목록(videos)은 HomePage가 자기 스테이트로 관리하고 탭에 맞는 배열만 내려준다.
export default function HomeContent({
  username,
  activeTab,
  suspended = false,
  categoryId,
  onCategoryChange,
  videos = [],
  onMore,
  onProfileSaved,
}) {
  const [categories, setCategories] = useState(null)
  const [categoryError, setCategoryError] = useState(false)
  const [categoryAttempt, setCategoryAttempt] = useState(0)

  const accountChecked = username !== undefined
  const categoryMode = activeTab === 'category'
  const shouldLoadCategories = categoryMode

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

  // 재생목록 상세를 보는 동안(suspended) 라이브러리는 내려 두었다가, 돌아오면 새로 불러온다
  // (상세에서 영상을 빼거나 재생목록을 지웠을 수 있으므로).
  if (activeTab === 'library') return suspended ? null : <LibraryPage />

  return (
    <main>
      {activeTab === 'home' && accountChecked && (
        <ProfileBar username={username} onSaved={() => onProfileSaved?.()} />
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
        <VideoFeed videos={videos} onMore={onMore} />
      )}
    </main>
  )
}
