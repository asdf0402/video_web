import { Route, Routes } from 'react-router'
import ChannelPage from './pages/ChannelPage.jsx'
import HomePage from './pages/HomePage.jsx'
import PlayerPage from './pages/PlayerPage.jsx'
import SettingsPage from './pages/SettingsPage.jsx'
import LibraryPage from './pages/library/LibraryPage.jsx'
import PlaylistDetail from './pages/library/PlaylistDetail.jsx'

function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/library" element={<LibraryPage />} />
      <Route path="/setting" element={<SettingsPage />} />
      <Route path="/channel/:channelId" element={<ChannelPage />} />
      <Route path="/playlist/:playlistId" element={<PlaylistDetail />} />
      <Route path="/video/:videoId" element={<PlayerPage />} />
    </Routes>
  )
}

export default App
