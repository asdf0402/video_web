import { useCallback, useEffect, useRef, useState } from 'react'
import { getSessionUsername } from '../../authSession.js'

export const emptyFeed = { videos: [], nextPage: 1, hasMore: true, status: 'idle' }

export default function useVideoFeeds() {
  const [seed] = useState(() => (globalThis.crypto?.randomUUID?.() ?? String(Math.random())).slice(0, 16))
  const [feeds, setFeeds] = useState({})
  const entries = useRef({})
  const requests = useRef(new Map())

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
      let response = await fetch(url, { signal })
      if (subscriptions && response.status === 401 && await getSessionUsername()) {
        response = await fetch(url, { signal })
      }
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

  return { feeds, loadPage }
}
