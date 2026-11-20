import { useState } from 'react'
import Header from '../../shared_components/Header.jsx'
import HomeContent from './components/HomeContent.jsx'
import Nav from './components/Nav.jsx'
import styles from './style/HomePage.module.css'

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
