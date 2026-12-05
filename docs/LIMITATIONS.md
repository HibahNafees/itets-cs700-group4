# ITETS – Limitations

What the prototype does not do, or does only in part. Everything listed in the build brief that is not
here is implemented and covered by an automated test (see `TEST_REPORT.md`).

## Deployment and security

- **Local HTTP, not HTTPS.** The demo runs on `http://127.0.0.1` only. The session cookie is HttpOnly and
  SameSite=Strict but not Secure unless `SESSION_COOKIE_SECURE=1` is set. `README.md` describes running
  behind a TLS reverse proxy; this has not been set up or tested.
- **Development servers.** The API runs on Werkzeug's built-in server (`backend/app.py`) and the UI on the
  Vite dev server. Neither is meant for production; a WSGI server and a static build would be used instead.
- **Single site, single server.** One MySQL instance with no replication, no high availability and no
  scheduled backups. `scripts/backup.sh` and `restore_test.sh` work (TC-25) but nothing runs them on a schedule.
- **No sign-in throttling or lockout.** Failed sign-ins are logged in `audit_log` but not rate-limited.
- **No password change or reset.** Passwords are set when an Admin creates the account. Users can't change
  their own, and an Admin can't reset one (disable the account and create a new one instead).
- **Secrets depend on the devbox vault.** On devbox, MySQL passwords, the Flask key and demo passwords are read
  from the firecontrol Postgres vault. If Postgres is down (for example while unattended upgrades restart it,
  T-176), the demo can't start; `scripts/start_demo.sh` stops with a plain error. Off devbox, `.env` is used.

## Features out of scope or not built

- **No QR codes or barcode labels (CR-01)**, no integrations (HR, directory, MDM), no procurement and no
  depreciation. All are out of scope by design.
- **No email or other notifications** (for example warranty reminders). The warranty report has to be opened.
- **No bulk import screen.** Legacy spreadsheet records exist only because `backend/seed.py` inserts them
  directly. Importing a real spreadsheet would need a new tool.
- **No employee, department or location management screens.** These lists come from the seed and are
  read-only in the app.
- **Reports are fixed.** Three reports with CSV export of the table on screen; no custom reports, charts or
  scheduled exports.
- **English only**, sized for desktop screens; small phone screens were not designed or tested.

## Testing and evidence

- **Manual tests are small and informal.** M-01 (lookup time, NFR-02) was run on 2026-12-01 by a team member who knows the system (20 of 20 correct, 8 s average), so new IT staff would likely be slower; per-task times were not recorded individually. M-02 (first-try success, NFR-05) was run on 2026-12-02 with five users new to ITETS (5 of 5 passed, about 3 minutes each). Both met their targets; results are in `docs/manual_tests/`.
- **Performance was measured on one machine** with 1,200 records and one user at a time (TC-23). There is no
  load test with many concurrent users, apart from the 10-thread assign test (TC-12).
- **Accessibility was checked automatically** (axe-core, TC-27) and with a keyboard-only run. It has not been
  tested with a screen reader or by users with disabilities.
- **Data accuracy (TC-26)** compares the API against the seed's own reference list, so it shows the system
  stores and returns data faithfully; it does not measure how accurate real-world data entry would be.
