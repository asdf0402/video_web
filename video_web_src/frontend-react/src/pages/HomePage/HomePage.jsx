import { useState } from 'react'
import { useMatch, useNavigate } from 'react-router'
import { useSession } from '../../contexts/session.js'
import Header from '../../shared_components/Header.jsx'
import HomeContent from './components/HomeContent.jsx'
import Nav from './components/Nav.jsx'
import PlaylistDetail from './components/PlaylistDetail.jsx'
import styles from './style/HomePage.module.css'

export default function HomePage() {
  const navigate = useNavigate()
  const { account } = useSession()
  // 피드는 로그인 여부/계정이 바뀔 때만 다시 받는다(채널 생성 같은 계정 정보 변경에는 반응하지 않음).
  const username = account === undefined ? undefined : (account?.username ?? null)
  const [activeTab, setActiveTab] = useState('home')
  const [categoryId, setCategoryId] = useState(null)
  // /playlist/:id 이면 홈 본문 대신 재생목록 상세를 보여주고 내비는 「라이브러리」에 둔다.
  const playlistId = useMatch('/playlist/:playlistId')?.params.playlistId

  //영상들
  const [homeVideos, setHomeVideos] = useState([])
  const [categoryVideos, setCategoryVideos] = useState([])
  const [hotVideos, setHotVideos] = useState([])
  const [subscriptionsVideos, setSubscriptionsVideos] = useState([])
  const [historyVideos, setHistoryVideos] = useState([])
  const [watchLaterVideos, setWatchLaterVideos] = useState([])
  const [likeVideos, setLikeVideos ] = usesState([])
  const [commentedVideos, setCommentedVideos] = useState([])
  const [playlists, setPlaylists] = useState([]);
  
  // 탭에 맞는 영상 배열을 고른다(카테고리 탭에서 '전체'면 홈 영상).
  const videosByTab = {
    home: homeVideos,
    category: categoryId == null ? homeVideos : categoryVideos,
    hot: hotVideos,
    subscriptions: subscriptionsVideos,
  }
  const videos = videosByTab[activeTab] ?? []

  function selectTab(tab) {
    // 「카테고리」를 한 번 더 누르면 홈으로 돌아간다(필터도 해제).
    const next = tab === 'category' && activeTab === 'category' && !playlistId ? 'home' : tab
    setActiveTab(next)
    if (next === 'home') setCategoryId(null)
    if (playlistId) navigate('/')
    window.scrollTo(0, 0)
  }

  function backToLibrary() {
    setActiveTab('library')
    navigate('/')
    window.scrollTo(0, 0)
  }

  return (
    <>
      <Header />
      <div className={styles.content}>
        {/* 재생목록을 보는 동안에도 홈 피드 상태(불러온 페이지 등)는 유지하도록 숨기기만 한다. */}
        <div hidden={Boolean(playlistId)}>
          <HomeContent
            key={JSON.stringify([username])}
            username={username}
            activeTab={activeTab}
            suspended={Boolean(playlistId)}
            categoryId={categoryId}
            onCategoryChange={setCategoryId}
            videos={videos}
          />
        </div>
        {playlistId && (
          <PlaylistDetail
            key={playlistId}
            playlistId={playlistId}
            onBack={backToLibrary}
            onDeleted={backToLibrary}
          />
        )}
      </div>
      <Nav activeTab={playlistId ? 'library' : activeTab} onSelect={selectTab} />
    </>
  )
}
