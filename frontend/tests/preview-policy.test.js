import assert from 'node:assert/strict';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { loadConfigFromFile } from 'vite';

const configPath = fileURLToPath(new URL('../vite.config.js', import.meta.url));

test('preview allows connections only to itself and the configured Supabase origins', async context => {
  const original = process.env.VITE_SUPABASE_URL;
  context.after(() => {
    if (original === undefined) delete process.env.VITE_SUPABASE_URL;
    else process.env.VITE_SUPABASE_URL = original;
  });
  const cases = [
    ['', "connect-src 'self'"],
    ['https://demo.supabase.co', "connect-src 'self' https://demo.supabase.co wss://demo.supabase.co"],
    ['https://abc;script-src.example', "connect-src 'self'"],
  ];
  for (const [url, expected] of cases) {
    process.env.VITE_SUPABASE_URL = url;
    const { config } = await loadConfigFromFile({ command: 'serve', mode: 'test', isPreview: true }, configPath);
    const policy = config.preview.headers['Content-Security-Policy'];
    assert.equal(policy.split('; ').find(directive => directive.startsWith('connect-src ')), expected);
  }
});
