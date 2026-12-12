# [DiE] dashboard: data to drop on GitHub

Put new data as **JSON files in the `data/inbox/` folder** of this repo
(on github.com: open `data/inbox`, *Add file › Upload files* or *Create new file*, then *Commit changes*).
Nothing else is needed: a runner checks the inbox regularly, imports the files, updates the dashboard
(GitHub Pages and the Claude artifact) and moves the files to `data/processed/`.
It writes the result of each run in `data/inbox/STATUS.md`: read it after the next run.

- One file per kind of data and per reading. The file name is free, for example `vs_2026-12-14.json`;
  only the `type` field inside counts.
- Send only what you have: each kind is independent.
- UTF-8 JSON. Names exactly as in the game, symbols included (`★Simba★`, `Scylla's trace`, `བེགརྒྱུ`),
  without the `[DiE]` or `#691` prefix.
- Numbers: a JSON number, or a string written as in the game: `"304.98M"`, `"1.23B"`, `"594.90K"`, `"1,312,937,940"`.
  For power, march and VS, a plain number is read as **millions** (`304.98` = 304.98 M).
  For event scores, a plain number is the raw score (`23610700121`).
- Dates are `YYYY-MM-DD`.

If a file is wrong, nothing at all is imported in that run, and `STATUS.md` says what to fix.
Fix the file in `data/inbox/` and commit again.

---

## 1. Power: `"type": "power"`

Screen: **Alliance Members**. List **every member**, in all rank groups (R5 Commander, R4 Bannered,
R3 Knight, R2 Squire, R1 Page), with the rank group the player is in.

```json
{
  "type": "power",
  "date": "2026-12-19",
  "member_count": 98,
  "members": [
    {"name": "Drako Noctis", "power": "263.81M", "rank": "R5"},
    {"name": "nuckes",       "power": 304.98,    "rank": "R4"},
    {"name": "Gallus",       "power": 310.57,    "rank": "R3"}
  ]
}
```
`member_count` is optional: the count shown in game ("Online: 11/98" → 98). If you give it, the runner
checks that no member is missing.

A member who is in the dashboard but not in this list stops the import: say in a `changes` file
whether they left or changed name (see 5).

## 2. March (Highest Team Power): `"type": "march"`

Screen: **Team Management**, sorted by Highest Team Power, scrolled to the end.

```json
{
  "type": "march",
  "date": "2026-12-19",
  "players": [
    {"name": "Raveneyes", "march": "198.63M"},
    {"name": "Super Dragon", "march": 180.75}
  ]
}
```
Leave out a player whose value is not visible. Use the same `date` as the power file when both are read the same day.

## 3. VS: `"type": "vs"`

Screen: **VS ranking**, *Show my Alliance only*, one tab per day. One file per week, Monday to Friday
(Saturday is not used). Each day lists the players **in ranking order** (highest first).

```json
{
  "type": "vs",
  "week": "2026-12-14",
  "days": {
    "Mon": [
      {"name": "CroaporlGironoon", "points": "106.15M"},
      {"name": "future mouse",     "points": 94.49}
    ],
    "Tue": [
      {"name": "Drako Noctis", "points": 81.60}
    ]
  }
}
```
- `week` is the **Monday** of the VS week.
- A player missing from a day counts as 0 that day.
- A partial week is fine (for example Mon to Wed): send the other days later in another file with the same
  `week`. The days sent replace the same days already stored.
- When the week has all five days, the runner applies the rank rule: **to stay R3, at least 20 M every day
  from Monday to Friday, otherwise R2** (R4 and R5 not affected, secondary accounts left out, new players
  judged from the day they joined). The Ranks tab of the dashboard then lists the changes to make in game.
  Send the power file of the same week with it, or before it, so the member list is current.

## 4. Event report: `"type": "event"`

Screen: the report received in the mail after the event (Reservoir Raid, Ghoulion Pursuit, …).
Players **in report order** (highest first).

```json
{
  "type": "event",
  "id": "gp-2026-12-15",
  "event": "Ghoulion Pursuit",
  "date": "2026-12-15",
  "label": "Ghoulion Pursuit (Lv.1 Deviant Swiper)",
  "result": "Completed, 90 rallies, 137.63 B total damage, MVP Super Dragon",
  "unit": "Damage",
  "players": [
    {"name": "Super Dragon", "value": "23,610,700,121"},
    {"name": "KAÏLINOë",     "value": 18821192310}
  ]
}
```
- `id`: unique, letters, digits, `-` `_` `.` only. Suggested: `rr-<date>` for a Reservoir Raid, `gp-<date>` for a Ghoulion Pursuit.
- `event`: write it exactly as the earlier ones so the events group together: `Reservoir Raid`, `Ghoulion Pursuit`.
- `label` and `result` are free text shown on the dashboard (`label` defaults to `event`).
- `unit`: what the values are (`Damage`, `Solo points`, …).
- **Reservoir Raid**: add `"planned": true` to each player of the planned team (the 30 of the raid Ops Board),
  including planned players who did not play, with `"value": 0` at the end of the list.
  Participation is then measured against the plan. Without any `planned`, it is measured against all members.
- Sending an `id` again replaces that event.

## 5. Roster changes: `"type": "changes"`

Only when the in-game list does not match the dashboard. **Check with the alliance coordinator (nuckes)
before sending a rename or a departure.**

```json
{
  "type": "changes",
  "renamed": [{"old": "Kai Kim❀", "new": "KAÏLINOë"}],
  "left":    ["Gojo", "Devcon"],
  "joined":  [{"name": "Gabi", "first_vs_day": "Wed"}],
  "aliases": [{"seen": "DEADP♡♡L", "name": "DEADP♥♥L"}],
  "rank_update": true
}
```
- `renamed`: `old` = name shown in the dashboard, `new` = new in-game name. The player keeps their history.
- `left`: dashboard names of players who left.
- `joined`: new members; `first_vs_day` = the first VS day (Mon to Fri) they can be judged on.
- `aliases`: the same player written differently in a report; kept for next time.
- `rank_update: false`: store the VS week without changing any rank.

Send the `changes` file in the same commit as the files it explains.

---

## What happens next
Each run of the runner:
1. reads every `*.json` of `data/inbox/` (files starting with `_` or `example` are ignored);
2. checks them (format, ranking order, duplicates, unknown names, missing members); on any problem it imports
   nothing and writes the reasons in `data/inbox/STATUS.md`;
3. otherwise updates the dashboard data, rebuilds the pages, moves the files to `data/processed/<date>/`,
   writes a summary (rank changes included) in `STATUS.md` and pushes;
4. copies the new data into the database of the v2 Claude artifact, which then shows it without being republished.
