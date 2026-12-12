# [DiE] dashboard — how to feed new data

This repo is the player tracker of the [DiE] alliance (state #691, Tiles Survive).
It is published with GitHub Pages: `v2.html` is the main dashboard (mobile first),
`index.html` the older admin view, `players.html` the older player view.

Anyone with write access can update it with Claude: give Claude the screen recordings,
it follows this file, and the site updates itself a minute after the push.

## Files

| File | Role | Edit? |
|---|---|---|
| `index.html` | **Data source of truth** (constants `RAW`, `EXTRA_SNAPS`, `VS_BASE`, `BASE_RANKLOG`) + v1 admin page | only through `tools/update_data.py` |
| `data/events.json` | Event reports | only through `tools/update_data.py` |
| `data/updates/YYYY-MM-DD.json` | One file per update, kept as history | yes, you write these |
| `players.html`, `v2.html` | Built pages | never by hand: `python3 tools/build_all.py` |
| `tools/v2_template.html` | Look and code of v2 | only for design changes |
| `tools/aliases.json` | In-game spelling → dashboard name | add entries when needed |
| `bonus.html`, `raid.html`, `map.jpg`, `tools/bonus_*`, `tools/build_bonus.py` | Maintained elsewhere (Bonus Marks board, raid Ops Board) | **do not touch** |

## The four data sources (one recording each)

All values go in **millions (M)**: 1.23B → 1230, 594.90K → 0.5949, 1,312,937,940 damage stays a raw number in events.

1. **Power** — `Alliance Members` screen. Scroll through every rank group (R5 Commander, R4 Bannered, R3 Knight, R2 Squire, R1 Page). Gives name, power, rank group of **every member**. → `"power": [[name, power, "R3"], ...]`
2. **March** (Highest Team Power) — `Team Management` screen of an event, sorted by Highest Team Power, scroll to the end. → `"march": [[name, value], ...]`. A player with no value visible is simply left out.
3. **VS** — weekly VS ranking, `Show my Alliance only`, one tab per day **Mon to Fri** (Saturday is not used). → `"vs": {"week": "<Monday YYYY-MM-DD>", "days": {"Mon": [[name, points], ...], ...}}`. Players missing from a day count as 0 for that day.
4. **Events** — post-event report in the mail (Reservoir Raid: Solo points; Ghoulion Pursuit: Damage rank; others alike). → one entry in `"events"`:
   `{"id": "gp-2026-12-08", "type": "Ghoulion Pursuit", "date": "2026-12-08", "label": "...", "result": "Completed, 90 rallies, 137.63 B total damage, MVP Super Dragon", "unit": "Damage", "rows": [[name, value], ...]}`.
   For a Reservoir Raid also add `"expected"`: the planned team of 30 from the raid Ops Board (`raid.html`), so absences are measured against the plan. Keep `type` spelled exactly as before (`Reservoir Raid`, `Ghoulion Pursuit`) so events group together.

A full example with all four is `data/updates/2026-12-12.json`.

## Procedure

```bash
git pull --rebase origin main
# 1. turn each recording into contact sheets, then read the sheets (Claude reads images)
python3 tools/video_frames.py members.mp4 /tmp/members --crop 400:885
python3 tools/video_frames.py vs.mp4 /tmp/vs            # default crop fits ranking lists
# 2. transcribe everything into data/updates/YYYY-MM-DD.json (date of the recordings)
# 3. validate: nothing is written
python3 tools/update_data.py data/updates/YYYY-MM-DD.json --check
# 4. apply, rebuild, commit, push
python3 tools/update_data.py data/updates/YYYY-MM-DD.json
python3 tools/build_all.py
git add -A index.html players.html v2.html data tools/aliases.json
git commit -m "Data YYYY-MM-DD: VS week of ..., power, march, events"
git pull --rebase origin main && git push origin main
```

`--check` prints the rank changes it would make, and stops on any name it cannot match.

### Reading the recordings well
- The VS recording shows each day in turn; the first frame after switching day can still show the previous day's list. Use the frame where the top of the new day's list is visible before scrolling starts.
- Check every transcribed list: ranks contiguous (1, 2, 3 … no gap, no duplicate), values never increasing down the list, number of rows = last rank shown.
- Copy names exactly, symbols included (`★Simba★`, `Scylla's trace`, `བེགརྒྱུ`). The `[DiE]` / `#691` prefix is not part of the name.
- The members screen gives the true member count ("Online: 11/98"): the power list must have that many rows.

### Names that do not match — ask, never guess
When `--check` reports unknown names or members missing from the list, work out the most likely explanation
(rename: same avatar, same power; departure; new player) and **ask the alliance coordinator (nuckes) to confirm
before applying**. Then fill the update file:
- `"renames": [["old dashboard name", "new name"]]` — the player keeps their whole history
- `"left": ["name"]` — left the alliance
- `"joined": [{"name": "Gabi", "from": "Wed"}]` — new member; `from` = first VS day they can be judged on (the day they joined)
- `"aliases": {"spelling seen": "dashboard name"}` — same player, the report just spells the name differently (e.g. `DEADP♡♡L` / `DEADP♥♥L`). Saved for next time.

## Rank rule (set by the alliance leaders)
Applied when the update has `"rank_update": true`, the full power list and all five VS days:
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
- The copy of v2 shared as a Claude artifact is republished by nuckes; the GitHub Pages page is the reference.
