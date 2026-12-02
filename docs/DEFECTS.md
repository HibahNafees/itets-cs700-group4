# ITETS – Defects found while building

Every real defect found during the build, in the order found. Each was filed in the project's ticket
tracker (`orchestration.tickets`) before or while it was fixed. None was invented for this list.

| # | Ticket | Found in | Defect | Fix | Covered by |
|---|---|---|---|---|---|
| 1 | T-169 | Phase 1, seed validation | When seeding before 08:00 UTC, 39 history events were dated in the future: the seed capped event times at "today 08:00". | All seeded times are clamped to one cutoff in the past (yesterday 17:00). | `tests/test_seed.py` checks every seeded timestamp column against `NOW()` (added in Phase 9; first run happened to be at 07:12 UTC, the hour the bug appeared). |
| 2 | T-170 | Phase 2, moving secrets to the vault | `scripts/compose.sh` lost the vault secrets when docker needed `sudo` (sudo resets the environment), so MySQL could not start. | `USE_SUDO=1` mode passes exactly the five secret variables with `sudo --preserve-env`. | Used by every MySQL start on devbox, including `scripts/start_demo.sh`. |
| 3 | T-171 | Phase 4, TC-12 | Under 10 concurrent assigns, the result was correct (1 × 200, 9 × 409, one active assignment) but the 9 losers got the wrong message ("only Available devices can be assigned" instead of "already assigned to <name>"). The per-request role check had opened a REPEATABLE READ snapshot before the row lock was taken. | The role check ends its read transaction before the handler runs; the active-assignment read is a locking read. | TC-12 asserts the exact holder message on all 9 losing requests. |
| 4 | T-172 | Phase 8, screenshot script | After one user signed out, the next user to sign in landed on the previous user's page (for example Reports) instead of Equipment. | Sign-out is tracked explicitly and no "return to" page is recorded after it. | E2E-01 signs out from Reports and checks the next user lands on Equipment. |
| 5 | T-173 | Phase 8, E2E runs | The first E2E runner script left its API and UI servers running, so test runs never finished. | Replaced by Playwright's `webServer` (`tests/e2e/stack.js`), which always stops the stack. | Every E2E-01 / TC-27 / screenshot run. |
| 6 | T-174 | Phase 8, demo scripts | `start_demo.sh` recorded the wrong PID (setsid may fork), so `stop_demo.sh` left Vite running on port 5174; it also held the caller's output pipe open. | Each server writes its own PID; the launch is fully redirected; the script refuses to start on busy ports. | Manual start / stop / restart cycles (no automated test). |
| 7 | T-177 | Phase 9, Postgres briefly down | With the vault unreachable, the error said a secret was "not found" (with a traceback), and `eval "$(...)"` in the shell wrappers hid the failure, so docker compose ran on with empty passwords. | `vault.py` reports "vault unreachable" with a Postgres hint; `start_demo.sh` runs `vault.py --check` first; wrappers stop before `eval`. | `tests/test_vault.py` (unreachable message; env overrides without the vault). |
| 8 | T-178 | Phase 9, full test run | TC-09 failed in the full suite but passed alone: Phase 8 tests load the 1,200-device seed into the test database first, and TC-09 checked only page 1 of a status search. A defect in the test, not the app. | TC-09 reads every page and checks the total. The test report is always produced from one full run. | TC-09 in the full suite (`scripts/make_test_report.py`). |

T-176 (Postgres restarted by unattended upgrades on 2026-12-02) is a server issue, not an ITETS defect;
it led to defect 7 and is listed in `LIMITATIONS.md`.
