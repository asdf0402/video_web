import { Route, Routes } from 'react-router'
import ChannelPage from './pages/ChannelPage/ChannelPage.jsx'
import HomePage from './pages/HomePage/HomePage.jsx'
import PlayerPage from './pages/PlayerPage/PlayerPage.jsx'
import SettingsPage from './pages/SettingsPage/SettingsPage.jsx'

function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/setting" element={<SettingsPage />} />
      <Route path="/channel/:channelId" element={<ChannelPage />} />
      <Route path="/video/:videoId" element={<PlayerPage />} />
    </Routes>
  )
}

export default App
