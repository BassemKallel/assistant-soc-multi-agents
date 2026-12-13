import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  // Le port figure dans `cors_origines` de l'API : en prendre un autre en silence bloquerait tous les appels.
  server: { host: 'localhost', port: 5173, strictPort: true },
  test: { environment: 'jsdom' },
})
