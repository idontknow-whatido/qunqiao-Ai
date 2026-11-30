import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      // 把 /api 請求轉到本機 Flask 後端（127.0.0.1:8000），免 CORS 設定
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
