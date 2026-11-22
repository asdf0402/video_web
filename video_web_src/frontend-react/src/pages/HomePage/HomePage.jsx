import { useState } from 'react'
import { useSession } from '../../contexts/session.js'
import Header from '../../shared_components/Header.jsx'
import HomeContent from './components/HomeContent.jsx'
import Nav from './components/Nav.jsx'
import styles from './style/HomePage.module.css'

export default function HomePage() {
  const { account } = useSession()
  // 피드는 로그인 여부/계정이 바뀔 때만 다시 받는다(채널 생성 같은 계정 정보 변경에는 반응하지 않음).
  const username = account === undefined ? undefined : (account?.username ?? null)
  const [activeTab, setActiveTab] = useState('home')
  const [categoryId, setCategoryId] = useState(null)

  function selectTab(tab) {
    setActiveTab(tab)
    if (tab === 'home') setCategoryId(null)
    window.scrollTo(0, 0)
  }

  return (
    <>
      <Header />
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
