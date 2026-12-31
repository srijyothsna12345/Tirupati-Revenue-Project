import { defineConfig, loadEnv } from 'vite';
import { stitchTemplates } from './stitch-templates.js';

const proxy = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } };
const headers = {
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
};

function realtimeSources(value) {
  if (!value) return '';
  try {
    const url = new URL(value);
    if (url.protocol === 'https:' && /^[a-z0-9.-]+$/i.test(url.hostname)) {
      return ` ${url.origin} wss://${url.host}`;
    }
  } catch {
    return '';
  }
  return '';
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  const connectSources = realtimeSources(env.VITE_SUPABASE_URL);
  return {
    plugins: [stitchTemplates()],
    server: { host: '127.0.0.1', proxy, headers },
    preview: {
      host: '127.0.0.1',
      proxy,
      headers: {
        ...headers,
        'Content-Security-Policy': `default-src 'self'; connect-src 'self'${connectSources}; style-src-attr 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`,
      },
    },
  };
});
