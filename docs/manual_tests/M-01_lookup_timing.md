# M-01 – Lookup timing (NFR-02)

**Target:** average time per lookup task ≤ 2 minutes.
**Status:** NOT YET RUN. The team fills in real results; nothing below is pre-filled.

## Setup (before each tester)

1. Reset the demo data so the expected answers hold: `.venv/bin/python backend/seed.py`
   (this drops and reloads the demo database; see `docs/ACCESS.md`).
2. Tester signs in as `staff.demo` (password from `.env`) and starts on the Equipment list.
3. The timer starts when the task is read aloud and stops when the tester says the answer.
   Use a stopwatch; record seconds. A wrong answer counts as a failure but its time still counts.

The expected answers come from the deterministic seed (`docs/reference_list.csv`).
Do not show this column to the tester.

Tester: ____________________  Timekeeper: ____________________  Date: ____________

| # | Task (read to tester) | Expected answer | Time (s) | Correct? (Y/N) |
|---|---|---|---|---|
| 1 | Who holds LAP-0142? | Silas Okafor (Finance) | | |
| 2 | Who holds MON-0118? | Caleb Quint (Consulting) | | |
| 3 | Who holds PHN-0144? | Isla Brennan (Consulting) | | |
| 4 | Who holds DOC-0044? | Yara Marchetti (Marketing) | | |
| 5 | Who holds LAP-0055? | Dmitri Abernathy (Information Technology) | | |
| 6 | Which department holds printer PRN-0021? | Operations (department assignment, no person) | | |
| 7 | What is the status of MON-0250? | Lost | | |
| 8 | What is the status of LAP-0388? | Retired | | |
| 9 | Where is LAP-0217 located? | Riverside Office | | |
| 10 | Where is MON-0077 located? | HQ – Floor 4 | | |
| 11 | Is PHN-0033 free to hand out right now? | Yes – Available (IT Storage Room) | | |
| 12 | Which devices does Jasper Szabo hold? | LAP-0002 and DSK-0101 | | |
| 13 | Which devices does Victor Marchetti hold? | LAP-0005, LAP-0100, PHN-0060 | | |
| 14 | Which devices does Isla Bellamy hold? | LAP-0009, LAP-0089, LAP-0276 | | |
| 15 | List all Lost phones. | PHN-0071, PHN-0087, PHN-0119, PHN-0189 | | |
| 16 | Which printer is Lost, and where was it last located? | PRN-0020, HQ – Floor 2 | | |
| 17 | Which printers are assigned to the Legal department? | PRN-0005 and PRN-0007 | | |
| 18 | List all Retired desktops. | DSK-0043, DSK-0111, DSK-0117 | | |
| 19 | How many laptops are Available? | 128 | | |
| 20 | How many devices are Under maintenance in total? | 60 (Reports → Inventory counts) | | |

## Results

| Measure | Value |
|---|---|
| Tasks attempted | |
| Tasks answered correctly | |
| Average time per task (s) | |
| Longest task (s) and which | |
| **Target met (average ≤ 120 s)?** | |

Notes / problems observed:
