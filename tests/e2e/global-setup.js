// Runs once before the tests: re-seed the isolated test database with the demo seed and
// load the demo account passwords from the vault into the environment (never printed).
import { execFileSync } from 'node:child_process';
import { PYTHON, ROOT, TEST_DB } from './stack.js';

export default function globalSetup() {
  execFileSync(PYTHON, ['backend/seed.py', '--database', TEST_DB, '--no-reference-csv'], { cwd: ROOT, stdio: 'ignore' });
  const pw = JSON.parse(execFileSync(PYTHON, ['-c', [
    'import json, sys', "sys.path.insert(0, 'backend')", 'import vault',
    "print(json.dumps({r: vault.secret(f'itets-demo-{r}', 'password') for r in ('admin', 'staff', 'viewer')}))",
  ].join('\n')], { cwd: ROOT, encoding: 'utf8' }));
  process.env.DEMO_ADMIN_PASSWORD = pw.admin;
  process.env.DEMO_STAFF_PASSWORD = pw.staff;
  process.env.DEMO_VIEWER_PASSWORD = pw.viewer;
}
