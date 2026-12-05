# M-02 – First-try usability (NFR-05)

**Target:** at least 4 of 5 test users complete all three tasks on the first try, without help.
**Status:** RUN on 2026-12-02. **Result: PASS** (5 of 5 users completed all three tasks on the first try).

## Setup

- Five test users (classmates or friends) who have **not** used ITETS before.
- Reset the demo data first: `.venv/bin/python backend/seed.py`.
- Give each user `docs/USER_GUIDE.md` (the IT Staff page) and up to 5 minutes to read it.
- Sign them in as `staff.demo`. After that the observer does not help, hint or point.
- "First try" = the task is finished correctly without help and without starting over.
  Small corrections the user makes on their own (e.g. fixing a field after an error message) still count.

## Tasks (read to each user)

1. **Create** a new laptop record: asset tag `LAP-9001`, serial `TEST-<user number>-001`,
   location HQ – Floor 2, condition New, purchase date today, warranty end date three years from today.
   (Users 2–5 use `LAP-9002` … `LAP-9005`, or reset the data between users.)
2. **Assign** that laptop to the employee **Mateo Ortiz**.
3. **Search** for every device held by **Jasper Szabo** and say the asset tags out loud
   (expected: LAP-0002 and DSK-0101).

## Results

| User | Task 1 create | Task 2 assign | Task 3 search | All three first try? | Time (min) | Where they hesitated |
|---|---|---|---|---|---|---|
| U1 | Y | Y | Y | Y | ~3 | None observed |
| U2 | Y | Y | Y | Y | ~3 | None observed |
| U3 | Y | Y | Y | Y | ~3 | None observed |
| U4 | Y | Y | Y | Y | ~3 | None observed |
| U5 | Y | Y | Y | Y | ~3 | None observed |

| Measure | Value |
|---|---|
| Users who completed all three on first try | 5 / 5 |
| **Target met (≥ 4 of 5)?** | **Yes** |

Observer: Hibah Nafees  Date: 2026-12-02

Usability problems found (each one should also become a ticket / an entry in `docs/DEFECTS.md` if it is a bug): none. Times are approximate (about 3 minutes per user).
