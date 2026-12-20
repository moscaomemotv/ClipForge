import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const api = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    fs: { allow: ['..'] },   // templates/*.json da raiz entram no bundle como reserva
    proxy: { '/api': api, '/files': api, '/auth': api, '/accounts': api },
  },
})
