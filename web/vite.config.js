import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Backend manzili: dev rejimida /api → FastAPI (8000-port)
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    allowedHosts: true,
    proxy: {
      '/api': { target: process.env.API_URL || 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
})
