// The isolated stack every Playwright run uses (never the demo on 5000/5174):
//   database TEST_DB_NAME (itets_test), re-seeded by global-setup.js with the demo seed
//   API on 127.0.0.1:5100, frontend on 127.0.0.1:5175 (Vite, proxying /api to the API)
// Playwright starts both servers, waits until they answer, and stops them afterwards.
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
export const PYTHON = process.env.PYTHON || path.join(ROOT, '.venv/bin/python');
export const TEST_DB = process.env.TEST_DB_NAME || 'itets_test';
export const API_PORT = Number(process.env.E2E_API_PORT || 5100);
export const WEB_PORT = Number(process.env.E2E_WEB_PORT || 5175);
export const BASE_URL = `http://127.0.0.1:${WEB_PORT}`;

export const webServer = [
  {
    command: `"${PYTHON}" backend/app.py`,
    cwd: ROOT,
    url: `http://127.0.0.1:${API_PORT}/api/me`, // answers 401 when up, which Playwright accepts
    env: { ...process.env, DB_NAME: TEST_DB, API_PORT: String(API_PORT) },
    reuseExistingServer: false,
    timeout: 60_000,
    stdout: 'ignore',
    stderr: 'ignore',
  },
  {
    command: 'node_modules/.bin/vite',
    cwd: path.join(ROOT, 'frontend'),
    url: `${BASE_URL}/`,
    env: { ...process.env, ITETS_API_URL: `http://127.0.0.1:${API_PORT}`, ITETS_WEB_PORT: String(WEB_PORT) },
    reuseExistingServer: false,
    timeout: 60_000,
    stdout: 'ignore',
    stderr: 'ignore',
  },
];
