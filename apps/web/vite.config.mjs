import { defineConfig } from 'vite'

const port = Number(process.env.DUBSTUDIO_API_PORT ?? 8000)
if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid API port')
const target = 'http://127.0.0.1:' + port
const local = {
  host: '127.0.0.1',
  strictPort: true,
  proxy: { '/health': target, '/api': { target, changeOrigin: false } },
}
export default defineConfig({ server: local, preview: local })
