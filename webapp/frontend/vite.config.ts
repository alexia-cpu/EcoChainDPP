/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import basicSsl from '@vitejs/plugin-basic-ssl'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { defineConfig, type ProxyOptions } from 'vite'

// `npm run dev` (MOCK=1): Prism mock on :4010, which serves the contract's paths without /v1.
// `npm run dev:api`: the Go bridge (webapp/backend) on :8080, which forwards /v1 to pt2-dpp-api.
const mock = process.env.MOCK === '1'
const target = process.env.API_TARGET ?? 'http://localhost:4010'
// `npm run dev:phone`: HTTPS with a self-signed certificate, reachable from other devices on the
// network. Phones only allow the camera and location on HTTPS pages (or localhost).
const https = process.env.HTTPS === '1'

const SESSION_MINUTES = 5

// Prism only returns static examples, so a freshly opened recycling session would carry a fixed
// (already past) expiresAt. In mock mode we pass every response through unchanged except that one,
// whose expiresAt becomes "now + 5 min" like the real API.
function mockResponses(proxyRes: IncomingMessage, req: IncomingMessage, res: ServerResponse) {
  const chunks: Buffer[] = []
  proxyRes.on('data', (c: Buffer) => chunks.push(c))
  proxyRes.on('end', () => {
    let body = Buffer.concat(chunks)
    const headers = { ...proxyRes.headers }
    if (req.method === 'POST' && req.url?.startsWith('/recycling/sessions') && proxyRes.statusCode === 201) {
      const session = JSON.parse(body.toString('utf8'))
      session.expiresAt = new Date(Date.now() + SESSION_MINUTES * 60_000).toISOString()
      body = Buffer.from(JSON.stringify(session))
      headers['content-length'] = String(body.length)
    }
    res.writeHead(proxyRes.statusCode ?? 502, headers)
    res.end(body)
  })
}

const apiProxy: ProxyOptions = mock
  ? {
      target,
      changeOrigin: true,
      rewrite: (path) => path.replace(/^\/v1/, ''),
      selfHandleResponse: true,
      configure: (proxy) => proxy.on('proxyRes', mockResponses),
    }
  : { target, changeOrigin: true }

export default defineConfig({
  plugins: [react(), tailwindcss(), ...(https ? [basicSsl()] : [])],
  server: {
    proxy: { '/v1': apiProxy },
  },
  test: {
    environment: 'jsdom',
  },
})
