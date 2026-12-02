import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The browser only ever talks to this server; /api is proxied to Flask, so the
// session cookie (SameSite=Strict) stays same-origin. Ports via env if needed.
const API = process.env.ITETS_API_URL || 'http://127.0.0.1:5000';
const PORT = Number(process.env.ITETS_WEB_PORT || 5174);
const shared = { host: '127.0.0.1', port: PORT, strictPort: true, proxy: { '/api': { target: API } } };

export default defineConfig({
  plugins: [react()],
  server: shared,
  preview: shared,
});
