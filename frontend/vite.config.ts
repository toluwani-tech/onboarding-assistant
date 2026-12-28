import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  // On your computer the browser sees one address, and Vite passes requests on to the right service.
  server: {
    port: 5174, strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8100', '/auth': 'http://127.0.0.1:5435' },
  },
  test: { environment: 'jsdom', globals: true },
})
