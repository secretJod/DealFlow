/* global process */
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
// Dev-server-only options for GitHub Codespaces (#223), all driven by env and off by default:
//   VITE_PROXY_TARGET   proxy /api /admin /static /media to the backend (same-origin, no CORS)
//   VITE_ALLOWED_HOSTS  comma list, e.g. ".app.github.dev" (Vite blocks unknown Host headers)
//   VITE_HMR_CLIENT_PORT  443 when the dev server sits behind an https port forward
const target = process.env.VITE_PROXY_TARGET
const allowed = (process.env.VITE_ALLOWED_HOSTS || '').split(',').map((h) => h.trim()).filter(Boolean)
const hmrPort = process.env.VITE_HMR_CLIENT_PORT

export default defineConfig({
  plugins: [react()],
  server: {
    ...(allowed.length ? { allowedHosts: allowed } : {}),
    ...(hmrPort ? { hmr: { clientPort: Number(hmrPort) } } : {}),
    ...(target
      ? {
          proxy: Object.fromEntries(
            ['/api', '/admin', '/static', '/media'].map((p) => [p, { target, changeOrigin: true }]),
          ),
        }
      : {}),
  },
})
