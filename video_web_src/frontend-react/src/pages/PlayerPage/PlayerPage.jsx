import { useParams } from 'react-router'
import PlayerContent from './components/PlayerContent.jsx'

// 주소(/video/:videoId)에서 영상 id를 꺼내 화면 본체에 넘긴다.
// videoId를 key로 써서 다른 영상으로 이동하면 화면 상태가 통째로 새로 시작되게 한다.
export default function PlayerPage() {
  const { videoId } = useParams()
  return <PlayerContent key={videoId} videoId={videoId} />
}
