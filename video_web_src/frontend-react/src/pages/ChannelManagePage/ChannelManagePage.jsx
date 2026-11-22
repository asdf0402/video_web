import { useParams } from 'react-router'
import ChannelManageContent from './components/ChannelManageContent.jsx'

// 주소(/channel/:channelId/manage)에서 채널 id를 꺼내 화면 본체에 넘긴다.
// channelId를 key로 써서 다른 채널로 이동하면 화면 상태가 통째로 새로 시작되게 한다.
export default function ChannelManagePage() {
  const { channelId } = useParams()
  return <ChannelManageContent key={channelId} channelId={channelId} />
}
