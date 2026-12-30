import { defineConfig } from 'vite';
import { stitchTemplates } from './stitch-templates.js';

const proxy = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } };
const headers = {
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
};

export default defineConfig({
  plugins: [stitchTemplates()],
  server: { host: '127.0.0.1', proxy, headers },
  preview: {
    host: '127.0.0.1',
    proxy,
    headers: {
      ...headers,
      'Content-Security-Policy': "default-src 'self'; style-src-attr 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    },
  },
});
