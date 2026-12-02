# ITETS – Build Brief for Claude Code

Paste this whole file into Claude Code (or save it as `CLAUDE.md` in an empty folder and say "Build the system described in CLAUDE.md"). Work through the phases in order and run the tests after every phase.

---

## 0. Context

- **Project:** IT Equipment Tracking System (ITETS), CS 700 Group 4, Monroe University.
- **Goal:** a working prototype for a **live demo on Saturday, December 12, 2026**. It must show sign-in, roles, equipment records, search, assign/return, lifecycle status, an append-only change history, reports, user management, and error handling.
- **Scenario:** a declared hypothetical professional-services firm with about 400 employees, 1,200 IT devices and a 4-person IT team that currently uses spreadsheets. **All data is synthetic.** Never use real names, real passwords, or real company data.
- **Design rule:** build exactly what is specified here. It comes from the group's approved requirements and design. Do not add features. In particular, QR codes (CR-01), integrations, procurement and depreciation are **out of scope**.
- **Honesty rule:** never mark a feature or test as done unless it actually works and the test actually passes. If something cannot be finished, list it in `docs/LIMITATIONS.md`.

## 1. Stack

| Layer | Use |
|---|---|
| Frontend | React 18 + Vite (JavaScript), React Router. Plain CSS; no UI framework needed. |
| Backend | Python 3.11+, Flask 3, PyMySQL. Raw parameterized SQL (no string-built SQL anywhere). |
| Database | MySQL 8 with InnoDB. Provide `docker-compose.yml` for MySQL. If Docker is not available, use a local MySQL 8 install. |
| Passwords | `werkzeug.security` (scrypt or pbkdf2). |
| Tests | pytest (backend, against a separate test database), Playwright (one end-to-end demo flow and screenshots). |

Repository layout:

```
itets/
  backend/  app.py, db.py, auth.py, routes/*.py, schema.sql, seed.py, requirements.txt
  frontend/ (Vite React app)
  tests/    test_*.py, e2e/ (Playwright)
  scripts/  backup.sh, restore_test.sh, make_test_report.py, screenshots.js
  docs/     ACCESS.md, TEST_REPORT.md, DEFECTS.md, LIMITATIONS.md, screenshots/
  docker-compose.yml, .env.example, README.md
```

Secrets go in `.env` (git-ignored). Commit `.env.example` only.

## 2. Data model (MySQL 8, InnoDB)

```sql
department(id PK, name UNIQUE NOT NULL)
location(id PK, name UNIQUE NOT NULL)
employee(id PK, full_name, email UNIQUE, department_id FK NOT NULL, active BOOL)
app_user(id PK, username UNIQUE, password_hash, role ENUM('admin','staff','viewer'), active BOOL, created_at)
equipment(
  asset_tag VARCHAR(20) PK,
  serial_number VARCHAR(50) UNIQUE NULL,       -- unique when present
  device_type VARCHAR(40) NULL,
  `condition` ENUM('New','Good','Fair','Poor') NULL,
  purchase_date DATE NULL,
  warranty_end_date DATE NULL,
  lifecycle_status ENUM('Available','Assigned','Under maintenance','Retired','Lost') NOT NULL,
  location_id FK NULL,
  created_at, updated_at)
assignment(
  id PK, asset_tag FK NOT NULL,
  employee_id FK NULL, department_id FK NULL,
  assigned_at, assigned_by, returned_at NULL, returned_by NULL,
  CHECK ((employee_id IS NULL) <> (department_id IS NULL)),
  active_tag VARCHAR(20) AS (IF(returned_at IS NULL, asset_tag, NULL)) STORED,
  UNIQUE KEY one_active_assignment (active_tag))
history_event(id PK, asset_tag FK, event_type, details JSON, actor, created_at)
audit_log(id PK, actor, action, target, created_at)   -- sign-ins and account changes
```

Database-level rules (all required):

1. **One active assignment per asset:** the generated column `active_tag` plus its UNIQUE key. MySQL allows many NULLs, so returned rows do not conflict.
2. **History and audit are append-only:** add `BEFORE UPDATE` and `BEFORE DELETE` triggers on `history_event` and `audit_log` that `SIGNAL SQLSTATE '45000'`.
3. Nullable columns in `equipment` exist only so that imported legacy records can be incomplete. The API must still require them (see §4).

## 3. Roles and permissions

| Action | Admin | IT Staff | Viewer |
|---|---|---|---|
| Sign in, search, view records and reports | Yes | Yes | Yes |
| See the assignee's **name** (records, search, history, conflict messages) | Yes | Yes | **No – department only** |
| Search by employee name | Yes | Yes | No |
| Create or edit records; assign, return, change status | Yes | Yes | No |
| Edit or delete history or audit entries | No | No | No |
| Create users, change roles, disable or enable accounts | Yes | No | No |

- The **server** enforces every rule. The UI only hides buttons.
- Re-read the user's role and active flag from the database on **every** request, so a disabled user or role change takes effect immediately.
- For viewers, replace employee names with `"Assigned (name hidden)"` everywhere, including the history details.

## 4. Business rules

**Nine required fields** (record completeness):
1. asset tag
2. device type
3. serial number
4. assigned employee or department (only when status is Assigned)
5. location
6. condition
7. purchase date
8. warranty end date
9. lifecycle status

**Creating a record:** fields 1–3 and 5–8 are required, and a new record always starts as Available. Also:
- Dates must be `YYYY-MM-DD`, and the warranty end date can't be before the purchase date.
- Asset tags are stored in upper case.
- A duplicate asset tag or serial number returns **409**.

**Editing a record:** only the device type, serial number, condition, dates and location can change. The asset tag and status can't be edited here.

**Lifecycle transitions** (anything else returns 409):

| From | Allowed to |
|---|---|
| Available | Assigned (assign endpoint only), Under maintenance, Retired, Lost |
| Assigned | Available (return endpoint only), Lost (closes the active assignment) |
| Under maintenance | Available, Retired |
| Lost | Available (found), Retired |
| Retired | none (final) |

**Every successful change** (create, update, assign, return, status change) writes exactly **one** `history_event` row in the **same transaction**. Details include who made the change, what changed, and the before and after values.

## 5. Assignment transaction (must follow this order)

```
BEGIN
  SELECT ... FROM equipment WHERE asset_tag = %s FOR UPDATE     -- row lock serializes competing requests
  404 if not found
  409 if lifecycle_status != 'Available'
      message (admin/staff): "Cannot assign. LAP-0142 is already assigned to Maya Ortiz. Record a return first. Nothing was changed."
      message (viewer can't reach this: 403 first)
  validate the target employee or department exists and is active (400/404)
  INSERT assignment
  UPDATE equipment SET lifecycle_status='Assigned', updated_at=NOW()
  INSERT history_event('assigned', ...)
COMMIT
on any exception: ROLLBACK, nothing changed
if the UNIQUE key one_active_assignment is violated anyway: ROLLBACK and return 409 (backstop)
```

Return works the same way: lock the row, require status Assigned with an active assignment, set `returned_at` / `returned_by`, optionally update condition, set status to Available, write the history event, then commit.

## 6. API (JSON only)

Writes must use `Content-Type: application/json`; anything else returns 415. Every error has the form `{"error": "<code>", "message": "<plain sentence>"}`.

| Method and path | Roles | Notes |
|---|---|---|
| POST /api/login | anyone | 401 with a generic "Invalid username or password" for a wrong password or disabled user; writes to audit_log |
| POST /api/logout, GET /api/me | signed in | |
| GET /api/equipment?q=&status=&department_id=&location_id=&page= | all signed-in | q matches tag, serial, type, location, department, status, and employee name (admin/staff only). 50 per page, with total count |
| GET /api/equipment/{tag} | all signed-in | record, current assignment (masked for viewer), history newest first |
| POST /api/equipment | admin, staff | 400 lists missing or invalid fields by name; 409 duplicate tag or serial |
| PUT /api/equipment/{tag} | admin, staff | |
| POST /api/equipment/{tag}/assign | admin, staff | body `{employee_id}` or `{department_id}`; see §5 |
| POST /api/equipment/{tag}/return | admin, staff | body `{condition?}` |
| POST /api/equipment/{tag}/status | admin, staff | body `{status, note}`; transitions in §4 |
| GET /api/reports/inventory | all signed-in | counts by status, device type, department |
| GET /api/reports/warranty?days=90 | all signed-in | active devices whose warranty ends within N days (1–365) |
| GET /api/reports/missing-fields | all signed-in | each incomplete active (not Retired) record with its missing field names; completeness % = complete ÷ active |
| GET /api/employees, /api/departments, /api/locations | all signed-in | for dropdowns (viewer gets departments and locations only) |
| GET/POST /api/users, PATCH /api/users/{id} | admin | create with role; change role; disable/enable. Admin can't disable or demote self (400). Each change goes to audit_log |

Status codes: 400 invalid input, 401 not signed in or session expired, 403 role not allowed, 404 not found, 409 conflict, 415 not JSON.

## 7. Security

- Hashed passwords only. Minimum password length 10.
- Session cookie with HttpOnly and SameSite=Strict (Secure when HTTPS is on). **15-minute idle timeout** (configurable for tests).
- Headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Content-Security-Policy: default-src 'self'`.
- Parameterized SQL everywhere.
- Sign-ins (success and failure) and every user-account change go to `audit_log`.
- HTTPS: document in README how to run behind HTTPS (for example a reverse proxy). The local demo may use HTTP on localhost; note this in LIMITATIONS.

## 8. Screens (React)

1. **Sign in.** Shows "Session expired, please sign in again" after a timeout.
2. **Equipment list.** Search box, filters (status, department, location), coloured status badges, paging, and a "New record" button (hidden for viewers). Shows "N of 1,200 records".
3. **Record detail.**
   - All nine fields, plus the current holder (masked for viewers).
   - Edit, Assign, Return and Change status actions, shown only when the role and status allow them.
   - Assign form with an employee/department picker.
   - The change history, newest first, labelled "read-only for every role".
   - The 409 conflict message shown inline, with the Assign button disabled.
4. **New/Edit record form.** The server's 400 field errors are shown next to each field.
5. **Reports.** Tabs for Inventory counts, Warranty ending (90 days), and Missing fields (completeness % and list). CSV export of the current table.
6. **Users** (admin only). List, create, change role, disable/enable.

Banner on every page: "Prototype – synthetic data only".

Accessibility (NFR-09):
- Every input has a visible label.
- Errors are announced with `role="alert"`.
- The keyboard focus is visible.
- Colour contrast is AA.
- Status badges show text, not colour only.
- Everything works with the keyboard alone.

Privacy (NFR-08): store only name, department and work email for people. No phone numbers, home addresses or birth dates.

Note on lifecycle: Week 5 FR-04 says staff can set any of the five statuses. That still holds: every status can be reached. The transition table in §4 only adds the order, for example a device must be returned before it is retired. This refinement comes from the mid-semester defense feedback on lifecycle exceptions.

## 9. Seed data (`backend/seed.py`, deterministic with a fixed random seed)

- 8 departments, 6 locations, 400 employees with invented names and `@example.com` emails.
- 1,200 devices: laptops, desktops, monitors, phones, docking stations and printers, with tags like `LAP-0001`.
  - About 60% Assigned, 30% Available, 5% Under maintenance, 3% Retired, 2% Lost.
  - Warranty end dates spread from 2 years ago to 3 years ahead (some within the next 90 days).
- **About 10% "legacy imported" records** with one or two missing fields (warranty date, purchase date, serial, location), so the missing-fields report has real content. Insert these directly, bypassing API validation, and record a history event "imported from spreadsheet".
- History events for creation and the current assignment.
- Demo accounts: `admin.demo`, `staff.demo`, `viewer.demo`. Passwords come from `.env`; if unset, generate them and print them once. **Never commit them.**

## 10. Tests (pytest, separate test database, reset per test session)

Name each test with its test-case ID so the report can map results to requirements:

| ID | Requirement | Test |
|---|---|---|
| TC-01 | FR-10, NFR-01 | Valid sign-in works; a wrong password and a disabled user both get 401 with the same generic message; both are written to audit_log |
| TC-02 | NFR-01 | Each endpoint without a session returns 401 |
| TC-03 | NFR-01 | A viewer gets 403 on create, edit, assign, return, status and users; staff gets 403 on users |
| TC-04 | Privacy | A viewer never receives an employee name (search, detail, history); a viewer's search by employee name returns no name-based matches |
| TC-05 | FR-01 | Creating a record with all fields returns 201 and one history event |
| TC-06 | FR-01 | Creating with each required field missing returns 400 naming that field, and nothing is saved |
| TC-07 | FR-06 | A duplicate asset tag returns 409; a duplicate serial returns 409; record count unchanged |
| TC-08 | FR-01 | Invalid date format, or warranty before purchase, returns 400 |
| TC-09 | FR-03 | Search by tag, serial, location, department, status and employee name (staff) returns the expected records |
| TC-10 | FR-02 | Assign an Available device: status becomes Assigned, one active assignment, one history event |
| TC-11 | FR-02 | Assigning an already-assigned device returns 409 with the holder's name (staff); no new assignment or history row |
| TC-12 | FR-02 | **Concurrency:** 10 threads assign the same device at once; exactly 1 returns 200 and 9 return 409; exactly 1 active assignment exists |
| TC-13 | FR-02 | Return: status becomes Available, assignment closed, history written; returning an Available device returns 409 |
| TC-14 | FR-04 | Every allowed transition succeeds; every disallowed one returns 409; Assigned→Lost closes the assignment; Retired is final |
| TC-15 | FR-07 | Direct SQL UPDATE or DELETE on history_event and audit_log is refused by the database |
| TC-16 | FR-07 | Each successful change writes exactly one history event; each failed change writes none |
| TC-17 | DB rule | Inserting a second active assignment directly in SQL is refused by the unique key; an assignment with both or neither employee/department is refused by the CHECK |
| TC-18 | FR-05 | Inventory counts by status add up to the total number of devices |
| TC-19 | FR-08 | The warranty report includes exactly the devices ending within N days and excludes Retired/Lost; days outside 1–365 return 400 |
| TC-20 | FR-09 | The missing-fields report lists each incomplete record with the right field names; completeness % matches a hand-calculated value on a small fixture |
| TC-21 | FR-10 | Admin creates a user, changes role, disables; the disabled user's existing session stops working on its next request; admin can't disable self |
| TC-22 | Session | After the idle timeout (set to 2 s in tests) the next request returns 401 |
| TC-23 | NFR-04 | Search over the 1,200-record seed: median and maximum response time for 20 different queries, all under 3 s; record the numbers |
| TC-24 | Security | Writes without JSON return 415; the security headers are present; an SQL-injection string in q returns normal results and doesn't break the query |
| TC-25 | NFR-07 | `scripts/restore_test.sh`: dump, add records, restore into an empty database, confirm row counts and checksums match the dump; record the time taken |
| TC-26 | NFR-06 | The seed also writes `docs/reference_list.csv` (asset tag, assigned user, department, location, status for every device). Pick 100 random tags, read each through the API as staff, and compare with the reference list. Record how many of the 100 match (target ≥ 95) |
| TC-27 | NFR-09 | Run axe-core via Playwright (`@axe-core/playwright`) on the sign-in, list, detail and assign screens: 0 serious or critical WCAG 2.1 AA violations. Also tab through sign-in → search → assign with the keyboard only |
| TC-28 | NFR-08 | The schema stores only name, department and work email for people (check that the employee table has no other personal columns) |
| E2E-01 | Demo flow | Playwright: staff signs in → searches → opens a device → assigns → sees history → tries to assign again (409 shown) → returns → views reports. Viewer signs in and sees masked names and no edit buttons |

`scripts/make_test_report.py` runs pytest with `--junitxml` and writes `docs/TEST_REPORT.md`. The report must include:
- the date, environment (OS, Python, MySQL versions) and commit hash
- a table of ID → requirement → PASS/FAIL → duration
- the TC-23 timing numbers and the TC-25 restore time
- the totals

**Report only what actually ran.**

**Manual tests the team runs itself** (Claude Code prepares the forms in `docs/manual_tests/`, the team fills in real results):
- **M-01 (NFR-02):** 20 predefined lookup tasks ("find who holds LAP-0457", "find all Lost phones in Finance"). A team member times each task with a stopwatch. Target: average ≤ 2 minutes.
- **M-02 (NFR-05):** 5 test users (classmates or friends) read the user guide, then create, assign and search for a record without help. Target: at least 4 of 5 succeed on the first try.

Also write a short `docs/USER_GUIDE.md` for M-02 (one page per role).

`docs/DEFECTS.md`: every real bug found by the tests while building, with what it was, how it was fixed, and which test now covers it. Do not invent defects.

## 11. Screenshots

`scripts/screenshots.js` (Playwright, against the seeded demo) saves these PNGs at 1440×900 to `docs/screenshots/`:
1. sign-in
2. equipment list (staff)
3. equipment list (viewer, masked)
4. record detail with history
5. assign conflict (409 message)
6. new-record form with field errors
7. reports – missing fields
8. reports – warranty
9. users (admin)

## 12. Docs to produce

- **README.md:** what it is; setup in under 10 commands (docker compose up, pip install, npm install, seed, run both servers); how to run the tests.
- **docs/ACCESS.md:** URL, the three demo account usernames (passwords from `.env`, never in the file), what each role can do, and how to reset the demo data.
- **docs/LIMITATIONS.md:** what is not implemented or only partial. For example: local HTTP instead of HTTPS, no email notifications, no bulk import UI, no QR (CR-01), single-site deployment, usability not yet measured with real users.

## 13. Phases (commit after each one, with tests passing)

1. Database schema, docker-compose, seed script, TC-15 and TC-17
2. Auth, sessions, roles, audit log (TC-01–03, 21, 22)
3. Equipment create/edit/search/detail (TC-05–09, 04)
4. Assign, return and status (TC-10–14, 16)
5. Reports (TC-18–20)
6. Security headers, the 415 check, TC-24, TC-23 performance
7. React screens 1–6
8. Backup/restore script and TC-25; TC-26–28; E2E-01; screenshots; manual test forms and user guide
9. Test report, DEFECTS.md, LIMITATIONS.md, README and ACCESS.md

Finish by printing:
- a summary of the implemented features, partial features and limitations
- the test totals
- where the report and screenshots are

Push to a GitHub repository named `itets-cs700-group4`.
