import { resolve } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const envDir = resolve('..', 'logs', 'vite-env')
  const env = loadEnv(mode, envDir, ['VITE_', 'BACKEND_'])
  const allowedHosts = ['localhost', '127.0.0.1']
  if (env.VITE_TUNNEL_HOST) allowedHosts.push(env.VITE_TUNNEL_HOST)
  const backendTarget = env.BACKEND_PROXY_TARGET || 'http://127.0.0.1:8000'

  return {
    envDir,
    plugins: [react()],
    server: {
      allowedHosts,
      proxy: {
        '/api': {
          target: backendTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ''),
        },
        '/mesh-assets': {
          target: backendTarget,
          changeOrigin: true,
        },
      },
    },
  }
})
