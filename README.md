# ITETS – IT Equipment Tracking System

CS 700 Group 4 (Monroe University) prototype for a hypothetical professional-services firm: about
400 employees, 1,200 IT devices and a 4-person IT team that currently tracks equipment in spreadsheets.
**Prototype – synthetic data only.** Every name, device and password in it is invented.

It covers sign-in with three roles (Admin, IT Staff, Viewer), equipment records with the nine required
fields, search and filters, assign/return with a row-locked transaction, lifecycle status rules, an
append-only change history and audit log, three reports (inventory, warranty ending, missing fields),
user management and plain-language errors. Viewers never see employee names.

| Layer | Stack |
|---|---|
| Frontend | React 18 + Vite, React Router, plain CSS (`frontend/`) |
| Backend | Python 3.11+, Flask 3, PyMySQL, parameterized SQL (`backend/`) |
| Database | MySQL 8 / InnoDB in Docker (`docker-compose.yml`, `backend/schema.sql`) |
| Tests | pytest (`tests/`), Playwright + axe-core (`tests/e2e/`) |

- **Demo access, accounts and roles:** [docs/ACCESS.md](docs/ACCESS.md)
- **User guide (one page per role):** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Test report:** [docs/TEST_REPORT.md](docs/TEST_REPORT.md) · **Defects:** [docs/DEFECTS.md](docs/DEFECTS.md) · **Limitations:** [docs/LIMITATIONS.md](docs/LIMITATIONS.md)
- **Manual tests (M-01, M-02), run 2026-12-01/02, both passed:** [docs/manual_tests/](docs/manual_tests/)

## Setup

Needs Python 3.11+, Node 18+, Docker and the `mysql` client. Secrets (MySQL passwords, Flask key, demo
passwords) come from the devbox vault; on any other machine put them in `.env` instead (see `.env.example`).

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
npm install && npm --prefix frontend install && npx playwright install chromium
cp .env.example .env                       # off devbox: fill in the secrets section
scripts/compose.sh up -d mysql             # MySQL 8 on 127.0.0.1:3307 (USE_SUDO=1 if docker needs sudo)
.venv/bin/python backend/seed.py           # schema + 1,200 synthetic devices + demo accounts
.venv/bin/python backend/app.py            # API on http://127.0.0.1:5000
npm --prefix frontend run dev              # UI on http://127.0.0.1:5174 (second terminal)
```

Or, after the first two lines, `scripts/start_demo.sh` runs the last four steps in the background
(stop with `scripts/stop_demo.sh`). It checks the vault first and stops with a plain error if it is down.

## Tests

```bash
.venv/bin/python scripts/make_test_report.py   # everything; writes docs/TEST_REPORT.md
.venv/bin/python -m pytest                      # backend only (TC-01..TC-26, TC-28)
npm run e2e                                     # E2E-01 and TC-27 (starts its own isolated stack)
npm run screenshots                             # docs/screenshots/*.png
```

pytest uses a separate database (`itets_test`) that is dropped and recreated from `schema.sql` at the
start of every session; the demo database is never touched. Playwright starts its own API and UI on
ports 5100/5175 against the test database.

## Running behind HTTPS

The local demo uses plain HTTP on 127.0.0.1 (see LIMITATIONS). For any shared deployment, put both
servers behind a TLS-terminating reverse proxy and turn on secure cookies:

1. Build the UI (`npm --prefix frontend run build`) and serve `frontend/dist/` from the proxy.
2. Proxy `/api/` to the Flask app on `127.0.0.1:5000`, run under a WSGI server (e.g. gunicorn), not `app.py`.
3. Set `SESSION_COOKIE_SECURE=1` in `.env` so the session cookie is only sent over HTTPS.

Example nginx server block:

```nginx
server {
    listen 443 ssl;
    server_name itets.example.com;
    ssl_certificate     /etc/ssl/certs/itets.pem;
    ssl_certificate_key /etc/ssl/private/itets.key;
    root /srv/itets/frontend/dist;
    location /api/ { proxy_pass http://127.0.0.1:5000; proxy_set_header Host $host;
                     proxy_set_header X-Forwarded-Proto https; }
    location / { try_files $uri /index.html; }
}
server { listen 80; server_name itets.example.com; return 301 https://$host$request_uri; }
```

## Repository layout

```
backend/   app.py, db.py, auth.py, vault.py, routes/*.py, schema.sql, seed.py
frontend/  Vite React app
tests/     test_*.py (pytest), e2e/ (Playwright)
scripts/   start/stop demo, backup.sh, restore_test.sh, make_test_report.py, screenshots.js
docs/      ACCESS, USER_GUIDE, TEST_REPORT, DEFECTS, LIMITATIONS, manual_tests/, screenshots/, results/
```

## Screenshots

All captured at 1440×900 from the seeded demo by `npm run screenshots` (`scripts/screenshots.js`).

**Demo video:** [docs/demo/itets_demo.mp4](docs/demo/itets_demo.mp4) – 76 s, 1440×900, no sound, captioned.
IT Staff searches, assigns, hits a 409 conflict, returns and opens the reports; the Viewer sees masked names
and no edit controls; the Admin creates a user, changes the role and disables the account.
Re-record with `npm run demo-video`.

| | |
|---|---|
| **1. Sign in**<br>![Sign in](docs/screenshots/01_sign_in.png) | **2. Equipment list (IT Staff)**<br>![Equipment list, staff](docs/screenshots/02_equipment_list_staff.png) |
| **3. Equipment list (Viewer, names masked)**<br>![Equipment list, viewer](docs/screenshots/03_equipment_list_viewer_masked.png) | **4. Record detail with history**<br>![Record detail](docs/screenshots/04_record_detail_history.png) |
| **5. Assign conflict (409)**<br>![Assign conflict](docs/screenshots/05_assign_conflict_409.png) | **6. New record with field errors**<br>![New record errors](docs/screenshots/06_new_record_field_errors.png) |
| **7. Reports – missing fields**<br>![Missing fields report](docs/screenshots/07_reports_missing_fields.png) | **8. Reports – warranty ending**<br>![Warranty report](docs/screenshots/08_reports_warranty.png) |
| **9. Users (Admin)**<br>![Users](docs/screenshots/09_users_admin.png) | |
