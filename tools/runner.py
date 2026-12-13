#!/usr/bin/env python3
"""Runner: integrate the JSON files dropped in data/inbox/ (format: DATA_FORMAT.md) into the dashboard,
then prepare the writes that bring the v2 artifact's database up to date.

  python3 tools/runner.py ingest                 # inbox -> index.html / events.json, rebuild pages, archive, commit, push
  python3 tools/runner.py plan [OUT_DIR]         # database ops still to write -> OUT_DIR/batch_NN.json (default /tmp/dbsync)
  python3 tools/runner.py synced BATCH VERSIONS  # after a successful db_write of BATCH: VERSIONS = JSON list of returned versions
  python3 tools/runner.py push-state             # commit + push data/db_state.json
  python3 tools/runner.py baseline               # after republishing the v2 artifact: its embedded data is the new base

Exit codes: 0 ok / nothing to do, 2 = inbox rejected (reasons written to data/inbox/STATUS.md and pushed), 1 = crash.
"""
import json, os, re, sys, glob, shutil, subprocess, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX = os.path.join(ROOT, "data", "inbox")
STATUS = os.path.join(INBOX, "STATUS.md")
DBSTATE = os.path.join(ROOT, "data", "db_state.json")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.dont_write_bytecode = True


def sh(*cmd, check=True):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(" ".join(cmd) + "\n" + r.stdout + r.stderr)
    return r


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def push(msg):
    sh("git", "add", "-A", "--", "index.html", "players.html", "v2.html", "data", "tools/aliases.json")
    if not sh("git", "diff", "--cached", "--quiet", check=False).returncode:
        return False
    sh("git", "commit", "-q", "-m", msg)
    for _ in range(3):
        sh("git", "pull", "-q", "--rebase", "--autostash", "origin", "main")
        if not sh("git", "push", "-q", "origin", "main", check=False).returncode:
            return True
    raise RuntimeError("git push failed 3 times")


# ---------------------------------------------------------------- validation
def is_date(x):
    return isinstance(x, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x) and datetime.date.fromisoformat(x)


def num(x, where, err, millions=True):
    from numfmt import num as N
    try:
        if isinstance(x, (int, float)) and not isinstance(x, bool): return float(x)
        return N(x, millions)
    except Exception:
        err.append(f"{where}: '{x}' is not a number"); return None


def names_ok(rows, where, err):
    seen = set()
    for r in rows:
        n = r.get("name") if isinstance(r, dict) else None
        if not isinstance(n, str) or not n.strip():
            err.append(f"{where}: a row has no name"); continue
        if n.strip() != n:
            err.append(f"{where}: '{n}' has spaces at the start or end")
        if n in seen:
            err.append(f"{where}: '{n}' appears twice")
        seen.add(n)


def descending(vals, where, err):
    for i in range(1, len(vals)):
        if vals[i] is not None and vals[i - 1] is not None and vals[i] > vals[i - 1]:
            err.append(f"{where}: row {i + 1} ({vals[i]}) is higher than row {i} ({vals[i - 1]}): rows must be in ranking order")
            return


def read_inbox():
    files = sorted(f for f in glob.glob(os.path.join(INBOX, "*.json"))
                   if not os.path.basename(f).startswith(("_", "example")))
    err, items = [], []
    for f in files:
        b = os.path.basename(f)
        try:
            o = json.load(open(f, encoding="utf-8-sig"))
        except Exception as e:
            err.append(f"{b}: not valid JSON ({e})"); continue
        if not isinstance(o, dict) or o.get("type") not in ("power", "march", "vs", "event", "changes"):
            err.append(f"{b}: \"type\" must be one of power, march, vs, event, changes"); continue
        items.append((b, o))
    return files, items, err


def convert(items, err):
    """inbox objects -> list of update dicts for tools/update_data.py"""
    power = [o for b, o in items if o["type"] == "power"]
    march = [o for b, o in items if o["type"] == "march"]
    vs = [o for b, o in items if o["type"] == "vs"]
    for kind, L in (("power", power), ("march", march), ("vs", vs)):
        if len(L) > 1: err.append(f"only one {kind} file per run ({len(L)} found): leave the others for the next run")
    main = {"rank_update": True}
    for b, o in items:
        t, w = o["type"], b
        if t in ("power", "march") and not is_date(o.get("date")): err.append(f"{w}: \"date\" must be YYYY-MM-DD")
        if t == "power":
            M = o.get("members")
            if not isinstance(M, list) or not M: err.append(f"{w}: \"members\" must be a non-empty list"); continue
            names_ok(M, w, err)
            for r in M:
                if str(r.get("rank", "")).upper() not in ("R1", "R2", "R3", "R4", "R5"): err.append(f"{w}: {r.get('name')}: rank must be R1..R5")
            if "member_count" in o and o["member_count"] != len(M):
                err.append(f"{w}: member_count is {o['member_count']} but {len(M)} members are listed")
            main["snapshot"] = o["date"]
            main["power"] = [[r.get("name"), num(r.get("power"), f"{w} {r.get('name')}", err), str(r.get("rank", "")).upper()] for r in M]
        elif t == "march":
            P = o.get("players")
            if not isinstance(P, list) or not P: err.append(f"{w}: \"players\" must be a non-empty list"); continue
            names_ok(P, w, err)
            o["_rows"] = [[r.get("name"), num(r.get("march"), f"{w} {r.get('name')}", err)] for r in P]
        elif t == "vs":
            if not is_date(o.get("week")) or datetime.date.fromisoformat(o["week"]).weekday() != 0:
                err.append(f"{w}: \"week\" must be the Monday of the VS week (YYYY-MM-DD)"); continue
            days = o.get("days")
            if not isinstance(days, dict) or not days or any(d not in DAYS for d in days):
                err.append(f"{w}: \"days\" must use the keys Mon, Tue, Wed, Thu, Fri"); continue
            out = {}
            for d, rows in days.items():
                if not isinstance(rows, list) or not rows: err.append(f"{w} {d}: empty day (leave the day out instead)"); continue
                names_ok(rows, f"{w} {d}", err)
                vals = [num(r.get("points"), f"{w} {d} {r.get('name')}", err) for r in rows]
                descending(vals, f"{w} {d}", err)
                out[d] = [[r.get("name"), v] for r, v in zip(rows, vals)]
            main["vs"] = {"week": o["week"], "days": out}
        elif t == "event":
            for k in ("id", "event", "date", "unit"):
                if not o.get(k): err.append(f"{w}: \"{k}\" is required")
            if o.get("id") and not re.fullmatch(r"[A-Za-z0-9_.-]+", o["id"]): err.append(f"{w}: \"id\" may use letters, digits, - _ . only")
            if o.get("date") and not is_date(o["date"]): err.append(f"{w}: \"date\" must be YYYY-MM-DD")
            P = o.get("players")
            if not isinstance(P, list) or not P: err.append(f"{w}: \"players\" must be a non-empty list"); continue
            names_ok(P, w, err)
            vals = [num(r.get("value", 0), f"{w} {r.get('name')}", err, millions=False) for r in P]
            descending(vals, w, err)
            e = {"id": o.get("id"), "type": o.get("event"), "date": o.get("date"), "label": o.get("label") or o.get("event"),
                 "result": o.get("result", ""), "unit": o.get("unit"),
                 "rows": [[r.get("name"), int(v) if v is not None and float(v).is_integer() else v] for r, v in zip(P, vals)]}
            planned = [r.get("name") for r in P if r.get("planned") is True]
            if planned: e["expected"] = planned
            main.setdefault("events", []).append(e)
        elif t == "changes":
            for r in o.get("renamed", []):
                if not (isinstance(r, dict) and r.get("old") and r.get("new")): err.append(f"{w}: renamed entries need \"old\" and \"new\"")
                else: main.setdefault("renames", []).append([r["old"], r["new"]])
            for n in o.get("left", []): main.setdefault("left", []).append(n)
            for r in o.get("joined", []):
                d = r.get("first_vs_day", "Mon") if isinstance(r, dict) else "Mon"
                if d not in DAYS: err.append(f"{w}: first_vs_day must be Mon..Fri")
                main.setdefault("joined", []).append({"name": r["name"] if isinstance(r, dict) else r, "from": d})
            for r in o.get("aliases", []):
                main.setdefault("aliases", {})[r.get("seen")] = r.get("name")
            if o.get("rank_update") is False: main["rank_update"] = False
    ups = [main]
    if march:
        m = march[0]
        if "power" in main and m.get("date") != main.get("snapshot"):
            ups.append({"snapshot": m["date"], "march": m.get("_rows", [])})   # different day: a separate reading
        else:
            main["snapshot"] = m.get("date"); main["march"] = m.get("_rows", [])
    ids = [e["id"] for e in main.get("events", [])]
    for i in set(ids):
        if ids.count(i) > 1: err.append(f"event id '{i}' is used by two files")
    return [u for u in ups if len(u) > 1]


def write_status(ok, lines, files):
    """returns False when a rejection repeats the previous one word for word (nothing new to say)"""
    os.makedirs(INBOX, exist_ok=True)
    old = open(STATUS, encoding="utf8").read() if os.path.exists(STATUS) else ""
    head = "# Inbox status\n\n" + ("Last run: **OK**" if ok else "Last run: **REJECTED, nothing was imported**") + f" ({now()})\n\n"
    body = ("Files: " + ", ".join(os.path.basename(f) for f in files) + "\n\n" if files else "")
    body += "\n".join(("- " + l) if not l.startswith("  ") else l for l in lines) + "\n"
    if not ok:
        body += "\nFix the files above (format: DATA_FORMAT.md at the root of the repo) and commit them again; the runner retries on its next run.\n"
    strip = lambda t: re.sub(r" \(\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC\)", "", t)
    if not ok and strip(old) == strip(head + body):
        return False
    open(STATUS, "w", encoding="utf8").write(head + body)
    return True


# ---------------------------------------------------------------- commands
def ingest():
    sh("git", "pull", "-q", "--rebase", "--autostash", "origin", "main")
    files, items, err = read_inbox()
    if not files:
        print("INBOX EMPTY"); return 0
    ups = convert(items, err) if not err else []
    if not err and not ups:
        err.append("the files contain no data")
    if err:
        if not write_status(False, err, files):
            print("STILL REJECTED (same reasons as last run, already reported)"); return 2
        push("Runner: inbox rejected (see data/inbox/STATUS.md)")
        print("REJECTED\n" + "\n".join(err)); return 2
    stamp = max([u.get("snapshot", "") for u in ups] + [u["vs"]["week"] for u in ups if "vs" in u] +
                [e["date"] for u in ups for e in u.get("events", [])])
    base = os.path.join(ROOT, "data", "updates", stamp); k = 1; tag = stamp
    while os.path.exists(base + ".json") or os.path.exists(os.path.join(ROOT, "data", "processed", tag)):
        k += 1; tag = f"{stamp}-{k}"; base = os.path.join(ROOT, "data", "updates", tag)
    report, written = [], []
    for i, u in enumerate(ups):
        f = base + ("" if i == 0 else f"-part{i + 1}") + ".json"
        json.dump(u, open(f, "w", encoding="utf8"), ensure_ascii=False, indent=1); written.append(f)
        r = subprocess.run([sys.executable, "-B", "tools/update_data.py", f], cwd=ROOT, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()
        if r.returncode:
            sh("git", "checkout", "--", "index.html", "data/events.json", "tools/aliases.json")
            for w in written: os.remove(w)
            lines = [l.strip() for l in out.splitlines() if l.strip() and not l.startswith("STOP")]
            if any("unknown name" in l or "not in the members list" in l for l in lines):
                lines.append("Unknown or missing names: if it is a new player, a departure, a new name or another spelling, "
                             "add a `changes` file (DATA_FORMAT.md, section 5) after checking with the coordinator.")
            if not write_status(False, lines, files):
                print("STILL REJECTED (same reasons as last run, already reported)"); return 2
            push("Runner: inbox rejected (see data/inbox/STATUS.md)")
            print("REJECTED\n" + out); return 2
        report += [l for l in out.splitlines() if not l.startswith("applied")]
    sh(sys.executable, "-B", "tools/build_all.py")
    dest = os.path.join(ROOT, "data", "processed", tag); os.makedirs(dest, exist_ok=True)
    for f in files:
        sh("git", "add", "--", f, check=False)
        if sh("git", "mv", "-k", "--", f, os.path.join(dest, os.path.basename(f)), check=False).returncode or os.path.exists(f):
            shutil.move(f, os.path.join(dest, os.path.basename(f)))
    write_status(True, report + [f"archived in data/processed/{tag}/"], files)
    push(f"Runner: data {tag} from inbox ({', '.join(os.path.basename(f) for f in files)})")
    print("IMPORTED " + tag + "\n" + "\n".join(report)); return 0


def plan(out_dir="/tmp/dbsync"):
    import dbdocs
    X = dbdocs.docs(dbdocs.load())
    st = json.load(open(DBSTATE)) if os.path.exists(DBSTATE) else {}
    ch = [p for p in X if p != "state/current" and st.get(p, {}).get("h") != dbdocs.doc_hash(X[p])]
    if ch or st.get("state/current", {}).get("h") != dbdocs.doc_hash(X["state/current"]):
        ch.append("state/current")      # always last: the page only switches once every document is there
    shutil.rmtree(out_dir, ignore_errors=True); os.makedirs(out_dir)
    if not ch:
        print("DATABASE UP TO DATE"); return 0
    batches, cur, size = [], [], 0
    for p in ch:
        op = {"op": "set", "path": p, "data": X[p]}
        if st.get(p, {}).get("v"):
            op["ifVersion"] = st[p]["v"]
            kh = st[p].get("kh")
            if kh and set(kh) == set(X[p]):   # same fields as last written: send only the changed ones
                op = {"op": "update", "path": p, "ifVersion": st[p]["v"],
                      "data": {k: v for k, v in X[p].items() if kh[k] != dbdocs.doc_hash(v)}}
        n = len(dbdocs.canon(op))
        if cur and (len(cur) == 50 or size + n > 60000 or p == "state/current"):
            batches.append(cur); cur, size = [], 0
        cur.append(op); size += n
    batches.append(cur)
    for i, b in enumerate(batches):
        json.dump(b, open(os.path.join(out_dir, "batch_%02d.json" % (i + 1)), "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{len(ch)} documents to write in {len(batches)} batches:")
    for i, b in enumerate(batches):
        print(f"  {out_dir}/batch_{i + 1:02d}.json  " + ", ".join(o["path"] + (f" (ifVersion {o['ifVersion']})" if "ifVersion" in o else " (new)") for o in b))
    return 0


def synced(batch, versions):
    import dbdocs
    B = json.load(open(batch)); V = json.loads(versions)
    if len(B) != len(V): sys.exit(f"{len(B)} ops but {len(V)} versions")
    st = json.load(open(DBSTATE)) if os.path.exists(DBSTATE) else {}
    X = dbdocs.docs(dbdocs.load())
    for o, v in zip(B, V):
        full = X[o["path"]] if o["op"] == "update" else o["data"]
        st[o["path"]] = {"h": dbdocs.doc_hash(full), "v": int(v["version"] if isinstance(v, dict) else v),
                         "kh": {k: dbdocs.doc_hash(x) for k, x in full.items()}}
    json.dump(st, open(DBSTATE, "w", encoding="utf8"), indent=1, sort_keys=True)
    print(f"recorded {len(B)} documents"); return 0


def baseline():
    """After publishing the v2 artifact with the current data: everything is now embedded in the page."""
    import dbdocs
    X = dbdocs.docs(dbdocs.load())
    st = json.load(open(DBSTATE)) if os.path.exists(DBSTATE) else {}
    pend = [p for p in X if st.get(p, {}).get("v") and st[p]["h"] != dbdocs.doc_hash(X[p])]
    if pend: sys.exit("database not in sync (" + ", ".join(pend) + "): run plan and write it first")
    for p in X:
        if st.get(p, {}).get("h") != dbdocs.doc_hash(X[p]): st[p] = {"h": dbdocs.doc_hash(X[p]), "v": st.get(p, {}).get("v")}
    json.dump(st, open(DBSTATE, "w", encoding="utf8"), indent=1, sort_keys=True)
    print(f"baseline: {len(X)} documents"); return 0


def push_state():
    sh("git", "pull", "-q", "--rebase", "--autostash", "origin", "main") if sh("git", "diff", "--quiet", "--", "data/db_state.json", check=False).returncode == 0 else None
    print("pushed" if push("Runner: v2 artifact database in sync") else "nothing to push"); return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if a[:1] == ["ingest"]: sys.exit(ingest())
        if a[:1] == ["plan"]: sys.exit(plan(*a[1:2]))
        if a[:1] == ["synced"] and len(a) == 3: sys.exit(synced(a[1], a[2]))
        if a[:1] == ["push-state"]: sys.exit(push_state())
        if a[:1] == ["baseline"]: sys.exit(baseline())
    except RuntimeError as e:
        print("ERROR " + str(e)); sys.exit(1)
    sys.exit(__doc__)
