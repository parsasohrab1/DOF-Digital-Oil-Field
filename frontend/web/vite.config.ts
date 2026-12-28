import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Keep the DOF portal isolated from common local app ports and fail rather than
// silently selecting another port. Override only when the host port is verified free.
const portalPort = Number(process.env.VITE_PORT || 43817)
const previewPort = Number(process.env.VITE_PREVIEW_PORT || 43818)
// Gateway port: 8000 matches docker-compose.dev.yml and the gateway Dockerfile.
const apiTarget = process.env.VITE_API_PROXY_TARGET || 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: portalPort,
    strictPort: true,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
      },
      '/stream': {
        target: apiTarget,
        changeOrigin: true,
        ws: true,
      },
      '/security': {
        target: apiTarget,
        changeOrigin: true,
      },
      '/kpi': {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
  preview: {
    host: '127.0.0.1',
    port: previewPort,
    strictPort: true,
  },
})

