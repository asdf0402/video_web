import { Route, Routes } from 'react-router'
import ChannelManagePage from './pages/ChannelManagePage/ChannelManagePage.jsx'
import ChannelPage from './pages/ChannelPage/ChannelPage.jsx'
import HomePage from './pages/HomePage/HomePage.jsx'
import PlayerPage from './pages/PlayerPage/PlayerPage.jsx'
import SettingsPage from './pages/SettingsPage/SettingsPage.jsx'

function App() {
  return (
    <Routes>
      {/* 재생목록 상세는 홈 안(하단 내비 유지)에서 연다. 두 주소가 HomePage 하나를 공유해
          오가도 홈의 탭·피드 상태가 유지된다. */}
      <Route element={<HomePage />}>
        <Route index element={null} />
        <Route path="playlist/:playlistId" element={null} />
      </Route>
      <Route path="/setting" element={<SettingsPage />} />
      <Route path="/channel/:channelId" element={<ChannelPage />} />
      <Route path="/channel/:channelId/manage" element={<ChannelManagePage />} />
      <Route path="/video/:videoId" element={<PlayerPage />} />
    </Routes>
  )
}

export default App
