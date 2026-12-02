# ITETS – Demo Access

**Prototype – synthetic data only.** Every person, device and account here is invented.

## Address

| What | URL |
|---|---|
| Web app (use this) | http://127.0.0.1:5174/ |
| API (JSON, used by the web app) | http://127.0.0.1:5000/api/ |

Both listen on localhost only, over plain HTTP (see `LIMITATIONS.md`; `README.md` explains HTTPS).
Start the demo with `scripts/start_demo.sh` and stop it with `scripts/stop_demo.sh`.

## Demo accounts

| Username | Role |
|---|---|
| `admin.demo` | Admin |
| `staff.demo` | IT Staff |
| `viewer.demo` | Viewer |

**Passwords are not in this file or anywhere in git.** On devbox they live in the firecontrol vault
(`ai_providers`, slugs `itets-demo-admin`, `itets-demo-staff`, `itets-demo-viewer`); ask the owner
for them. On another machine, set `DEMO_ADMIN_PASSWORD`, `DEMO_STAFF_PASSWORD` and
`DEMO_VIEWER_PASSWORD` (at least 10 characters) in `.env` before seeding. If one is not set,
`backend/seed.py` generates a password, prints it once, and stores only its hash; a new one is
generated on every reseed.

## What each role can do

| Action | Admin | IT Staff | Viewer |
|---|---|---|---|
| Sign in, search, view records and reports | Yes | Yes | Yes |
| See the assigned employee's **name** | Yes | Yes | No – sees the department and "Assigned (name hidden)" |
| Search by employee name | Yes | Yes | No |
| Create and edit records; assign, return, change status | Yes | Yes | No |
| Edit or delete history or audit entries | No | No | No (refused by the database) |
| Create users, change roles, disable/enable accounts | Yes | No | No |

The server enforces every rule; the screens only hide buttons a role can't use. A role change or a
disabled account takes effect on the user's next request. Sessions end after 15 minutes without activity.

## Resetting the demo data

```bash
scripts/stop_demo.sh && scripts/start_demo.sh    # stop, reseed, start
.venv/bin/python backend/seed.py                 # or: reseed only (the servers can keep running)
```

The seed is deterministic (fixed random seed): every reset gives the same 1,200 devices, 400 employees,
history and demo accounts, and rewrites `docs/reference_list.csv`. **All changes made during a demo are lost.**
Users created during a demo are removed too. `scripts/start_demo.sh --no-reseed` starts without resetting.
