// Verify the production proxy or the local development server on loopback.
import { createServer, preview } from 'vite'

const dev = process.argv[2] === 'dev'
const server = dev
  ? await createServer({ server: { port: 0 }, logLevel: 'error' })
  : await preview({ preview: { port: 0 }, logLevel: 'error' })
if (dev) await server.listen()
const { address, port } = server.httpServer.address()
if (address !== '127.0.0.1') throw new Error('Unexpected preview interface')
console.log(port)
