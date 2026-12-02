#!/usr/bin/env python3
"""Run every automated test and write docs/TEST_REPORT.md from what actually ran.

    .venv/bin/python scripts/make_test_report.py            # pytest + Playwright
    .venv/bin/python scripts/make_test_report.py --no-e2e   # pytest only (TC-27, E2E-01 reported as NOT RUN)

pytest writes JUnit XML to test-results/pytest-junit.xml; Playwright writes
test-results/e2e-junit.xml (playwright.config.js). Each test function is mapped to
its test-case ID by name (test_TC05_..., 'E2E-01 ...'); a case is PASS only if every
test carrying its ID passed. Measurements (TC-23, TC-25, TC-26) are read from
docs/results/*.json and only reported if they were written during this run.
"""
import json
import os
import platform
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = os.environ.get("PYTHON", str(ROOT / ".venv" / "bin" / "python"))
OUT = ROOT / "docs" / "TEST_REPORT.md"
RESULTS = ROOT / "docs" / "results"
PYTEST_XML = ROOT / "test-results" / "pytest-junit.xml"
E2E_XML = ROOT / "test-results" / "e2e-junit.xml"

CASES = [  # (id, requirement, what is tested) — from CLAUDE.md §10
    ("TC-01", "FR-10, NFR-01", "Sign-in; wrong password and disabled user get the same generic 401; audit_log"),
    ("TC-02", "NFR-01", "Every endpoint without a session returns 401"),
    ("TC-03", "NFR-01", "Viewer 403 on writes and users; staff 403 on users"),
    ("TC-04", "Privacy", "Viewer never receives an employee name"),
    ("TC-05", "FR-01", "Create with all fields: 201 and one history event"),
    ("TC-06", "FR-01", "Each missing required field: 400 naming it, nothing saved"),
    ("TC-07", "FR-06", "Duplicate tag / serial: 409, count unchanged"),
    ("TC-08", "FR-01", "Bad date format or warranty before purchase: 400"),
    ("TC-09", "FR-03", "Search by tag, serial, location, department, status, employee name"),
    ("TC-10", "FR-02", "Assign an Available device"),
    ("TC-11", "FR-02", "Assign an assigned device: 409 with holder name, nothing written"),
    ("TC-12", "FR-02", "10 concurrent assigns: 1 x 200, 9 x 409, 1 active assignment"),
    ("TC-13", "FR-02", "Return; returning an Available device is 409"),
    ("TC-14", "FR-04", "Lifecycle transitions allowed / refused; Retired is final"),
    ("TC-15", "FR-07", "UPDATE/DELETE on history_event and audit_log refused by the DB"),
    ("TC-16", "FR-07", "One history event per successful change, none per failure"),
    ("TC-17", "DB rule", "Unique active assignment and holder CHECK enforced in SQL"),
    ("TC-18", "FR-05", "Inventory counts add up to the total"),
    ("TC-19", "FR-08", "Warranty report window; Retired/Lost excluded; days 1-365"),
    ("TC-20", "FR-09", "Missing-fields report and completeness %"),
    ("TC-21", "FR-10", "User admin; disabled user's session stops; no self-disable"),
    ("TC-22", "Session", "Idle timeout returns 401"),
    ("TC-23", "NFR-04", "Search response time on 1,200 records, 20 queries < 3 s"),
    ("TC-24", "Security", "415 for non-JSON writes; security headers; SQL injection in q"),
    ("TC-25", "NFR-07", "Backup, restore into empty DB, counts and checksums match"),
    ("TC-26", "NFR-06", "100 random records match the reference list (target >= 95)"),
    ("TC-27", "NFR-09", "axe-core WCAG 2.1 AA on 4 screens; keyboard-only flow"),
    ("TC-28", "NFR-08", "People stored with name, department, work email only"),
    ("E2E-01", "Demo flow", "Staff and viewer demo flow in the browser"),
]
E2E_IDS = {"TC-27", "E2E-01"}


def sh(cmd, **kw):
    try:
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30, **kw).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def case_id(name):
    m = re.search(r"\b(?:test_)?TC[-_]?(\d\d)", name) or None
    if m:
        return f"TC-{m.group(1)}"
    return "E2E-01" if re.search(r"E2E[-_]?01", name) else None


def parse_junit(path):
    """[(name, outcome, seconds)] for every testcase; outcome passed|failed|skipped."""
    rows = []
    for tc in ET.parse(path).getroot().iter("testcase"):
        if tc.find("failure") is not None or tc.find("error") is not None:
            outcome = "failed"
        elif tc.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        rows.append((tc.get("name", ""), outcome, float(tc.get("time") or 0)))
    return rows


def fresh_json(name, since):
    p = RESULTS / name
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    try:
        when = datetime.fromisoformat(d["measured_at"])
    except (KeyError, ValueError):
        return None
    return d if when.timestamp() >= since - 1 else None


def environment():
    mysql = sh(["bash", "-c", '. scripts/_db_env.sh >/dev/null && my -N -e "SELECT VERSION()"'])
    commit = sh(["git", "rev-parse", "--short", "HEAD"])
    # docs/results and the report itself are outputs of this run, not code changes
    dirty = sh(["git", "status", "--porcelain", "--untracked-files=no", "--", ".",
                ":(exclude)docs/results", ":(exclude)docs/TEST_REPORT.md"])
    os_name = sh(["bash", "-c", '. /etc/os-release && echo "$PRETTY_NAME"']) or platform.system()
    return {
        "OS": f"{os_name} (kernel {platform.release()}, {platform.machine()})",
        "Python": sh([PY, "-c", "import platform; print(platform.python_version())"]),
        "MySQL": mysql or "unknown (could not query)",
        "Node": sh(["node", "--version"]),
        "Playwright": sh(["npx", "--no-install", "playwright", "--version"]),
        "Commit": commit + (" (with uncommitted changes)" if dirty else ""),
    }


def main():
    run_e2e = "--no-e2e" not in sys.argv[1:]
    started = time.time()
    run_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    env = environment()  # before the run: the tests rewrite docs/results/*.json, which would look like local edits
    PYTEST_XML.parent.mkdir(exist_ok=True)
    for p in (PYTEST_XML, E2E_XML):
        p.unlink(missing_ok=True)

    print("Running pytest…", flush=True)
    t = time.time()
    py_rc = subprocess.run([PY, "-m", "pytest", "-q", f"--junitxml={PYTEST_XML}"], cwd=ROOT).returncode
    py_secs = time.time() - t
    e2e_rc, e2e_secs = None, 0.0
    if run_e2e:
        print("Running Playwright (E2E-01, TC-27)…", flush=True)
        t = time.time()
        e2e_rc = subprocess.run(["npx", "--no-install", "playwright", "test"], cwd=ROOT).returncode
        e2e_secs = time.time() - t

    tests = parse_junit(PYTEST_XML) if PYTEST_XML.exists() else []
    e2e_tests = parse_junit(E2E_XML) if run_e2e and E2E_XML.exists() else []

    by_case = {cid: [] for cid, _, _ in CASES}
    other = []
    for name, outcome, secs in tests + e2e_tests:
        cid = case_id(name)
        (by_case[cid] if cid in by_case else other).append((name, outcome, secs))

    lines = []
    w = lines.append
    w("# ITETS – Automated Test Report")
    w("")
    w("Generated by `scripts/make_test_report.py`. Every result below comes from the run described here;")
    w("nothing is copied from an earlier run. Manual tests M-01 and M-02 are not included (see `docs/manual_tests/`).")
    w("")
    w("## Run")
    w("")
    w(f"- **Date:** {run_at}")
    for k, v in env.items():
        w(f"- **{k}:** {v or 'unknown'}")
    w(f"- **pytest:** exit code {py_rc}, {py_secs:.1f} s wall time")
    w("- **Playwright:** " + (f"exit code {e2e_rc}, {e2e_secs:.1f} s wall time (includes starting an isolated, freshly seeded stack)"
                              if run_e2e else "not run (`--no-e2e`)"))
    w("")

    w("## Results by test case")
    w("")
    w("| ID | Requirement | Test | Result | Tests | Duration |")
    w("|---|---|---|---|---|---|")
    case_counts = {"PASS": 0, "FAIL": 0, "NOT RUN": 0}
    for cid, req, what in CASES:
        rows = by_case[cid]
        ran = [r for r in rows if r[1] != "skipped"]
        if not ran:
            result = "NOT RUN"
        elif any(r[1] == "failed" for r in rows):
            result = "**FAIL**"
        else:
            result = "PASS"
        case_counts[result.strip("*")] += 1
        n_pass = sum(r[1] == "passed" for r in rows)
        dur = sum(r[2] for r in rows)
        w(f"| {cid} | {req} | {what} | {result} | {n_pass}/{len(rows)} | {dur:.2f} s |")
    w("")

    w("## Measurements")
    w("")
    tc23 = fresh_json("tc23_search_timing.json", started)
    if tc23:
        w(f"**TC-23 search performance (NFR-04):** {tc23['queries']} queries over {tc23['records']:,} records. "
          f"Median **{tc23['median_ms']:.1f} ms**, maximum **{tc23['max_ms']:.1f} ms**, minimum {tc23['min_ms']:.1f} ms "
          f"(limit {tc23['limit_ms'] / 1000:.0f} s). Method: {tc23['method']}.")
        w("")
        w("| Query | Role | ms | Matches |")
        w("|---|---|---|---|")
        for r in tc23["results"]:
            w(f"| {r['label']} | {r['role']} | {r['ms']:.1f} | {r['total']} |")
    else:
        w("**TC-23:** no timing written in this run.")
    w("")
    tc25 = fresh_json("tc25_restore.json", started)
    if tc25:
        w(f"**TC-25 backup and restore (NFR-07):** {'match' if tc25['match'] else 'MISMATCH'} on {tc25['tables']} tables, "
          f"{tc25['rows']:,} rows and {tc25['triggers']} triggers. Dump {tc25['dump_seconds']:.2f} s, "
          f"restore {tc25['restore_seconds']:.2f} s, dump + restore + verification {tc25['total_seconds']:.2f} s "
          f"(script wall time {tc25['script_wall_seconds']:.2f} s). Dump size {tc25['dump_bytes'] / 1024:.0f} KiB.")
    else:
        w("**TC-25:** no restore timing written in this run.")
    w("")
    tc26 = fresh_json("tc26_reference.json", started)
    if tc26:
        w(f"**TC-26 data accuracy (NFR-06):** {tc26['matched']} of {tc26['sample_size']} randomly chosen records "
          f"match the reference list (target ≥ {tc26['target']}, random seed {tc26['random_seed']}).")
    else:
        w("**TC-26:** no accuracy result written in this run.")
    w("")

    if other:
        w("## Other automated tests")
        w("")
        w("Supporting tests that carry no TC ID (regression tests for defects, fixtures):")
        w("")
        w("| Test | Result | Duration |")
        w("|---|---|---|")
        for name, outcome, secs in other:
            w(f"| `{name}` | {outcome.upper()} | {secs:.2f} s |")
        w("")

    all_tests = tests + e2e_tests
    t_pass = sum(o == "passed" for _, o, _ in all_tests)
    t_fail = sum(o == "failed" for _, o, _ in all_tests)
    t_skip = sum(o == "skipped" for _, o, _ in all_tests)
    w("## Totals")
    w("")
    w(f"- **Test cases:** {len(CASES)} — {case_counts['PASS']} PASS, {case_counts['FAIL']} FAIL, {case_counts['NOT RUN']} NOT RUN")
    w(f"- **Individual tests:** {len(all_tests)} — {t_pass} passed, {t_fail} failed, {t_skip} skipped "
      f"(pytest {len(tests)}, Playwright {len(e2e_tests)})")
    w("")
    OUT.write_text("\n".join(lines) + "\n")

    print(f"\nWrote {OUT.relative_to(ROOT)}")
    print(f"Test cases: {case_counts['PASS']} PASS, {case_counts['FAIL']} FAIL, {case_counts['NOT RUN']} NOT RUN; "
          f"tests: {t_pass} passed, {t_fail} failed, {t_skip} skipped")
    return 0 if py_rc == 0 and e2e_rc in (None, 0) and case_counts["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
