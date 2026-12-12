# [DiE] dashboard — how to feed new data

This repo is the player tracker of the [DiE] alliance (state #691, Tiles Survive).
It is published with GitHub Pages: `v2.html` is the main dashboard (mobile first),
`index.html` the older admin view, `players.html` the older player view.

Anyone with write access can update it with Claude: give Claude the new data (CSV or JSON),
it follows this file, and the site updates itself a minute after the push.

## Files

| File | Role | Edit? |
|---|---|---|
| `index.html` | **Data source of truth** (constants `RAW`, `EXTRA_SNAPS`, `VS_BASE`, `BASE_RANKLOG`) + v1 admin page | only through `tools/update_data.py` |
| `data/events.json` | Event reports | only through `tools/update_data.py` |
| `data/inbox/*.json` | New data to import (DATA_FORMAT.md) | yes: drop files here |
| `data/inbox/STATUS.md`, `data/processed/`, `data/db_state.json` | Written by the runner | no |
| `data/updates/YYYY-MM-DD.json` | One file per update, kept as history | manual route only |
| `players.html`, `v2.html` | Built pages | never by hand: `python3 tools/build_all.py` |
| `tools/v2_template.html` | Look and code of v2 | only for design changes |
| `tools/aliases.json` | In-game spelling → dashboard name | add entries when needed |
| `bonus.html`, `raid.html`, `map.jpg`, `tools/bonus_*`, `tools/build_bonus.py` | Maintained elsewhere (Bonus Marks board, raid Ops Board) | **do not touch** |

## Main route: JSON files in `data/inbox/` + the runner

Contributors drop JSON files in `data/inbox/` (format: **DATA_FORMAT.md**). A scheduled runner
(`tools/runner.py`, run every 2 hours by a Claude scheduled task of nuckes) imports them, rebuilds the pages,
moves the files to `data/processed/<date>/`, writes the outcome in `data/inbox/STATUS.md`, pushes, and copies the
changed data into the database of the v2 Claude artifact (`state/current`, `snaps/*`, `vs/*`, `events/*`;
what is already written is tracked in `data/db_state.json`). Nobody needs to run anything by hand.

```bash
python3 -B tools/runner.py ingest          # inbox -> data, pages, archive, STATUS.md, push
python3 -B tools/runner.py plan /tmp/dbsync  # database writes still to do -> /tmp/dbsync/batch_NN.json
python3 -B tools/runner.py synced /tmp/dbsync/batch_01.json '[versions returned by db_write]'
python3 -B tools/runner.py push-state      # commit data/db_state.json
python3 -B tools/runner.py baseline        # only after republishing the v2 artifact with the current data
```
The v2 page embeds the data of its last publish and lays the database documents over it, so the artifact shows
new data without being republished. After a republish of the artifact, run `baseline` (refused while writes are pending).

## Manual route: one folder of CSV files (or one JSON file)

Put the data collected in the game in `data/updates/<date>/` (the date of the readings, `YYYY-MM-DD`).
Every file is optional: send only what you have. CSV = UTF-8, header row, comma or semicolon separated
(a spreadsheet export works). Numbers can be written as in the game: `304.98M`, `1.23B`, `594.90K`, `1,312,937,940`;
power, march and VS without a suffix are read as millions.

| File | Columns | Game screen |
|---|---|---|
| `power.csv` | `name, power, rank` (rank `R1`…`R5`) | Alliance Members: **every member**, all rank groups |
| `march.csv` | `name, march` | Team Management, sorted by Highest Team Power |
| `vs_<monday>.csv` e.g. `vs_2026-12-07.csv` | `name, Mon, Tue, Wed, Thu, Fri` (points in M, empty = not in that day's ranking) | VS ranking, Show my Alliance only, one tab per day |
| `events.csv` | `id, type, date, label, result, unit` (one line per event) | post-event report in the mail |
| `event_<id>.csv` | `name, value[, planned]` in report order; `planned` = `yes` for the planned team of a Reservoir Raid | damage / points ranking of that event |
| `changes.csv` | `action, name, value` — see below | |

`changes.csv` actions:
- `rename, <old dashboard name>, <new name>` — the player keeps their whole history
- `left, <name>,` — left the alliance
- `joined, <name>, <first VS day>` — new member, judged on VS from that day (`Mon`…`Fri`)
- `alias, <spelling seen>, <dashboard name>` — same player, spelled differently in a report (e.g. `DEADP♡♡L` / `DEADP♥♥L`); saved for next time
- `no_rank_update` — store the VS week but do not change ranks

Event `type` must be spelled exactly as before (`Reservoir Raid`, `Ghoulion Pursuit`) so events group together;
`id` is free but unique, e.g. `gp-2026-12-08`. For a Reservoir Raid, mark the planned team of 30 (from the raid Ops Board,
`raid.html`) with `planned = yes`, also for planned players who scored nothing (value `0`).

The same content can be one JSON file instead (`data/updates/<date>.json`, format in the header of `tools/update_data.py`).
Complete examples of both: `data/updates/2026-12-12/` and `data/updates/2026-12-12.json`.

## Procedure

```bash
git pull --rebase origin main
# 1. put the files in data/updates/YYYY-MM-DD/ (or data/updates/YYYY-MM-DD.json)
# 2. validate: nothing is written; shows the rank changes and stops on any unknown name
python3 tools/update_data.py data/updates/YYYY-MM-DD/ --check
# 3. apply, rebuild, commit, push
python3 tools/update_data.py data/updates/YYYY-MM-DD/
python3 tools/build_all.py
git add -A index.html players.html v2.html data tools/aliases.json
git commit -m "Data YYYY-MM-DD: VS week of ..., power, march, events"
git pull --rebase origin main && git push origin main
```

The script refuses to apply the same readings, renames or departures twice. A partial VS week (e.g. Mon–Wed)
can be sent and completed later: the days given replace those already stored for that week.

### Checks on the data
- Ranking lists: ranks contiguous (1, 2, 3 … no gap, no duplicate), values never increasing down the list.
- `power.csv` must have as many rows as the member count shown in game ("Online: 11/98" → 98 rows).
- Copy names exactly, symbols included (`★Simba★`, `Scylla's trace`, `བེགརྒྱུ`). Leave out the `[DiE]` / `#691` prefix.
- A day's VS ranking can list fewer players than members: missing players count as 0 that day.

### If the data comes as screen recordings
`python3 tools/video_frames.py <video.mp4> <out_dir> [--crop Y0:Y1]` turns a scrolling recording into a few contact
sheets to read (default crop fits ranking lists; `--crop 400:885` for the members screen). The first frame after switching
VS day can still show the previous day's list: use the frame where the new list starts.

### Names that do not match — ask, never guess
When `--check` reports unknown names or members missing from the list, work out the most likely explanation
(rename: same avatar, same power; departure; new player) and **ask the alliance coordinator (nuckes) to confirm
before applying**. Then fill the update file:
add the right lines to `changes.csv` (`rename`, `left`, `joined`, `alias`) and run `--check` again.

## Rank rule (set by the alliance leaders)
Applied as soon as the VS week has its five days, Monday to Friday, counting days already stored (unless `no_rank_update`). Members = the power list of the same update, or else the latest stored one with the current ranks:
- **To stay R3: at least 20 M of VS points every day, Monday to Friday. Otherwise R2.** (in force since the week of 30 Nov 2026)
- R4 and R5 are not affected (their rank comes from the members screen).
- Secondary accounts listed in `BASE_IGNORED` in `index.html` (`no stacy`, `*LUZ*`, …) are left out.
- New players are judged only from their `from` day.
Do not change the rule (constants `VS_DAY_MIN`, `NEW_RULE_FROM` in `index.html`) without the leaders' decision.
After the update, the in-game ranks still have to be changed by hand by an R4/R5: the v2 "Ranks" tab lists the changes and can copy a message for the alliance chat (chat messages: plain text, no emojis, 1000 characters max).

## Check before pushing
Open `v2.html` locally (or after the push on GitHub Pages) and look at: header dates (power date, VS week), member count, the VS tab for the new week, the Ranks tab, the Events tab. If a Python step failed, do not push.

## Not covered by this procedure
- The **Bonus Marks** board (`bonus.html`) reads its own database; player names and ranks there are synced by nuckes.
- The v2 Claude artifact gets new data through its database (runner, above); republishing it is only needed for design changes, and is done by nuckes (then `runner.py baseline`).
