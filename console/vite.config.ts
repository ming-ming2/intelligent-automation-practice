import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig, loadEnv } from 'vite'

// 개발 서버는 /api 요청을 백엔드로 넘긴다. 백엔드 주소가 기본값과 다르면 SAFEFIND_API로 지정한다.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    plugins: [vue()],
    resolve: {
      alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    },
    server: {
      proxy: { '/api': env.SAFEFIND_API || 'http://127.0.0.1:8000' },
    },
  }
})
