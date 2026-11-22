import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // /channel/:id 같은 화면 경로는 React 라우트라 API 경로만 정확히 골라 넘긴다.
      '^/(login|logout|sign-in|refresh|me(/category-weights)?|channel|categories|videos(/subscriptions)?)(\\?|$)': 'http://127.0.0.1:8000',
    },
  },
})
