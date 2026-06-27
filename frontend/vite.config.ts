import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    allowedHosts: ['frontend', 'localhost'],
    // Used when running Vite directly (outside Docker); in Docker, Caddy handles /api routing.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
})
