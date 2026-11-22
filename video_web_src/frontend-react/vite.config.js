import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 백엔드는 같은 주소(/video/:id, /channel/:id, /playlist/:id …)를 화면과 데이터에 같이 쓰고,
// 요청의 Accept 헤더로 둘을 구분한다. 개발 서버도 같은 규칙을 따른다:
//   - 브라우저 주소창 이동(Accept: text/html) → React 앱(index.html)
//   - fetch 등 그 외 요청                      → 백엔드(8000)
// React에서 이 경로들로 데이터를 받을 때는 반드시 Accept: application/json을 보낸다.
const API_PATHS = /^\/(login|logout|sign-in|refresh|me|categories|videos|history|playlists?|channel|video)(\/|\?|$)/

function serveAppForPageNavigation(req) {
  if (req.headers.accept?.includes('text/html')) return '/index.html'
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      [API_PATHS.source]: {
        target: 'http://127.0.0.1:8000',
        bypass: serveAppForPageNavigation,
      },
    },
  },
})
