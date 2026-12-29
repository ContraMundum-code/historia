import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // 开发环境将 API 请求代理到 Flask 后端
    proxy: { '/api': 'http://localhost:5000' }
  }
})
