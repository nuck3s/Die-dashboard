# Inbox status

Last run: **REJECTED, nothing was imported** (2027-01-01 17:00 UTC)

Files: changes_2027-01-01.json, march_2027-01-01.json, power_2027-01-01.json, vs_2026-12-28.json

- power rows 95, march rows 92, VS days ['Mon', 'Thu', 'Tue', 'Wed'], events 0, renames 2, left 6, joined 0
- Traceback (most recent call last):
- File "/home/claude/die-dashboard/tools/update_data.py", line 239, in <module>
- for n in left: addopt(n, "{left:true}")
- ~~~~~~^^^^^^^^^^^^^^^^^^
- File "/home/claude/die-dashboard/tools/update_data.py", line 236, in addopt
- assert ms, name
- ^^
- AssertionError: Totoro

Fix the files above (format: DATA_FORMAT.md at the root of the repo) and commit them again; the runner retries on its next run.
