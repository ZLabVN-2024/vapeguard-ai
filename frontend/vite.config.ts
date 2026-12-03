import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: '0.0.0.0',
    proxy: {
      '/api': 'http://localhost:8010',
      '/ws': { target: 'ws://localhost:8010', ws: true },
      '/snapshots': 'http://localhost:8010',
      '/student-faces': 'http://localhost:8010',
      '/sample-students': 'http://localhost:8010',
    },
  },
})

