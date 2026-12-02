# ITETS User Guide

ITETS (IT Equipment Tracking System) keeps one record per IT device: who or which department has it,
where it is, its condition, dates and lifecycle status, plus a change history nobody can edit.

**Prototype – synthetic data only.** Every name and device in this system is invented.

Sign in at the address in `docs/ACCESS.md` with the account you were given. After **15 minutes without
activity** you are signed out and see "Session expired, please sign in again"; sign in again to carry on.
Everything works with the keyboard alone: **Tab** moves forward, **Shift+Tab** back, **Enter** activates.

---

## Page 1 – IT Staff (`staff.demo`)

### Find a device
1. **Equipment** (top menu) shows every record and "N of 1,200 records".
2. Type into **Search** and press **Search**. You can search by asset tag (`LAP-0142`), serial number,
   device type, location, department, status, or the **employee's name**.
3. Narrow the list with the **status**, **department** and **location** filters. Use the page buttons
   at the bottom for more than 50 results.
4. Click an asset tag to open the record.

### Add a new device
1. On **Equipment**, press **New record**.
2. Fill in asset tag, device type, serial number, location, condition, purchase date and warranty end date.
   Dates are `YYYY-MM-DD`; the warranty can't end before the purchase date.
3. Press **Create record**. New records always start as **Available**.
   If something is missing or wrong, the message appears next to that field. Fix it and press again.
   An asset tag or serial number that already exists is refused.

### Hand a device to someone (assign)
1. Open an **Available** record and press **Assign**.
2. Choose **An employee** (type in **Filter employees** to narrow the list) **or** **A department**, then pick one.
3. Press **Assign**. The status becomes **Assigned** and the history gets a new entry.
   If someone else assigned it first, you see "Cannot assign. … Record a return first. Nothing was changed."

### Take a device back (return)
Open an **Assigned** record, press **Record return**, optionally choose a new condition, then **Confirm return**.
The status goes back to **Available**.

### Change the lifecycle status
Under **Change status** on the record, optionally type a **Note** (e.g. why it is Lost), then press an action
(**Send to maintenance**, **Retire**, **Report as Lost**, **Mark as Available**). Only the moves allowed from the current status are offered;
for example a device must be returned before it can be retired, and **Retired is final**.

### Edit a record
Press **Edit record** to correct device type, serial, condition, dates or location, then **Save changes**.
The asset tag and the status can't be changed here.

### Change history
Every change appears under **Change history**, newest first, with who did it and the before/after values.
It is **read-only for every role**.

### Reports
**Reports** has three tabs: **Inventory counts**, **Warranty ending** (next 90 days) and **Missing fields**
(incomplete records and the completeness %). **Export CSV** downloads the table you are looking at.

---

## Page 2 – Viewer (`viewer.demo`)

Viewers can **look but not change**.

- **Equipment**, search, filters and record pages work as for IT Staff, but there are no
  New record, Edit, Assign, Record return or Change status controls.
- To protect privacy, viewers never see who holds a device. You see the **department** and
  **"Assigned (name hidden)"** instead, also in the change history. Searching by a person's name finds nothing.
- **Reports** and **Export CSV** work the same as for staff.

---

## Page 3 – Admin (`admin.demo`)

Admins can do **everything IT Staff can** (page 1), plus manage accounts:

1. Open **Users** in the top menu. **Accounts** lists every user, role and whether they are active.
2. **Create a user:** enter a username, a password of **at least 10 characters**, and a role
   (Admin, IT Staff or Viewer), then **Create user**.
3. **Change a role:** pick the new role in that user's row and press **Update**.
4. **Disable / Enable:** a disabled user is signed out on their very next click and can't sign in.
5. You can't disable yourself or remove your own admin role; ask another admin.

Every sign-in (successful or not) and every account change is written to an audit log that nobody can edit.
