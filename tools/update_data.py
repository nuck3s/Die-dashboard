#!/usr/bin/env python3
"""Apply one data update (from a JSON file) to index.html and data/events.json.

Usage:
  python3 tools/update_data.py data/updates/2026-12-12.json --check   # validate only, writes nothing
  python3 tools/update_data.py data/updates/2026-12-12.json           # apply
  python3 tools/update_data.py data/updates/2026-12-12/ --check       # same, from a folder of CSV files (see CLAUDE.md)

Every section of the update file is optional; give only what you have:
{
  "snapshot": "2026-12-12",                  # date of the power / march readings (YYYY-MM-DD)
  "power":  [["Name", 304.98, "R4"], ...],   # Alliance Members screen: name, power in M, in-game rank group
  "march":  [["Name", 113.80], ...],         # Team Management screen: Highest Team Power in M
  "vs": {"week": "2026-12-07",               # Monday of the VS week
         "days": {"Mon": [["Name", 25.99], ...], "Tue": [...], ..., "Fri": [...]}},
  "renames": [["old dashboard name", "new in-game name"]],
  "left":    ["Name", ...],                  # players who left the alliance (dashboard name)
  "joined":  [{"name": "Gabi", "from": "Wed"}],   # new players; "from" = first VS day they can be judged on
  "aliases": {"in-game spelling": "dashboard name"},  # one-off spelling variants (saved to tools/aliases.json)
  "events":  [{"id": "gp-2026-12-08", "type": "Ghoulion Pursuit", "date": "2026-12-08",
               "label": "...", "result": "...", "unit": "Damage",
               "expected": ["Name", ...],   # optional: planned roster (Reservoir Raid)
               "rows": [["Name", 23610700121], ...]}],   # report order, value > 0 = took part
  "rank_update": true                        # apply the 20 M/day rule for the VS week (needs power + all 5 VS days)
}
Names may be written as they appear in the game. Any name the script cannot match stops the run:
add it to "renames", "joined" or "aliases" (after checking with the alliance coordinator), then run again.
"""
import json, re, sys, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.html")
EVENTS = os.path.join(ROOT, "data", "events.json")
ALIASES = os.path.join(ROOT, "tools", "aliases.json")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
VS_DAY_MIN = 20

args = [a for a in sys.argv[1:] if not a.startswith("--")]
CHECK = "--check" in sys.argv
if len(args) != 1:
    sys.exit(__doc__)
def num(x, unit_m=True):
    """'304.98' '304.98M' '1.23B' '594.90K' '1,312,937,940' -> float (in M when unit_m)"""
    t = str(x).strip().replace("\u202f", "").replace(" ", "")
    m = re.fullmatch(r"([0-9.,]+)([KMB]?)", t, re.I)
    if not m: raise ValueError(f"unreadable number '{x}'")
    v, suf = m.group(1), m.group(2).upper()
    if suf or not unit_m: v = v.replace(",", "") if v.count(",") != 1 or "." in v else v.replace(",", ".")
    else: v = v.replace(",", "") if (v.count(",") > 1 or ("," in v and "." in v)) else v.replace(",", ".")
    f = float(v)
    if not unit_m: return f
    return f * {"": 1, "M": 1, "B": 1000, "K": 0.001}[suf]

def from_folder(d):
    """Folder of CSV files (UTF-8, comma or semicolon separated, header row) -> update dict. See CLAUDE.md."""
    import csv, glob
    def rows(f):
        txt = open(f, encoding="utf-8-sig").read()
        dl = ";" if txt.split("\n", 1)[0].count(";") > txt.split("\n", 1)[0].count(",") else ","
        return [{k.strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(txt.splitlines(), delimiter=dl) if any((v or "").strip() for v in r.values())]
    U = {"snapshot": os.path.basename(os.path.normpath(d)), "rank_update": True}
    f = os.path.join(d, "power.csv")
    if os.path.exists(f): U["power"] = [[r["name"], num(r["power"]), r["rank"]] for r in rows(f)]
    f = os.path.join(d, "march.csv")
    if os.path.exists(f): U["march"] = [[r["name"], num(r["march"])] for r in rows(f) if r.get("march")]
    vf = glob.glob(os.path.join(d, "vs_*.csv"))
    if len(vf) > 1: sys.exit("only one vs_<monday>.csv per update")
    if vf:
        R = rows(vf[0]); days = [x for x in DAYS + ["Sat"] if R and x.lower() in R[0]]
        U["vs"] = {"week": os.path.basename(vf[0])[3:-4], "days": {x: [[r["name"], num(r[x.lower()])] for r in R if r[x.lower()] != ""] for x in days}}
    f = os.path.join(d, "changes.csv")
    if os.path.exists(f):
        for r in rows(f):
            a, n, v = r["action"].lower(), r["name"], r.get("value", "")
            if a == "rename": U.setdefault("renames", []).append([n, v])
            elif a == "left": U.setdefault("left", []).append(n)
            elif a == "joined": U.setdefault("joined", []).append({"name": n, "from": v or "Mon"})
            elif a == "alias": U.setdefault("aliases", {})[n] = v
            elif a == "no_rank_update": U["rank_update"] = False
            else: sys.exit(f"changes.csv: unknown action '{a}'")
    f = os.path.join(d, "events.csv")
    if os.path.exists(f):
        for r in rows(f):
            ef = os.path.join(d, "event_" + r["id"] + ".csv")
            if not os.path.exists(ef): sys.exit(f"missing {ef}")
            R = rows(ef)
            e = {k: r[k] for k in ("id", "type", "date", "label", "result", "unit") if r.get(k)}
            e["rows"] = [[x["name"], num(x["value"], False)] for x in R if x.get("value")]
            pl = [x["name"] for x in R if x.get("planned", "").lower() in ("yes", "y", "1", "true", "x")]
            if pl: e["expected"] = pl
            U.setdefault("events", []).append(e)
    if not U.get("power") or "vs" not in U: U["rank_update"] = False
    return U

U = from_folder(args[0]) if os.path.isdir(args[0]) else json.load(open(args[0], encoding="utf8"))
s = open(INDEX, encoding="utf8").read()

def jspan(start_marker, end_marker):
    i = s.index(start_marker) + len(start_marker); j = s.index(end_marker, i); return i, j

# ---------- current state ----------
a, b = s.index("const RAW"), s.index("const BASE_RANKLOG")
raw = re.findall(r'\["((?:[^"\\]|\\.)*)",(\d),', s[a:b])
last_rank = {n: int(r) for n, r in raw}
raw_names = set(last_rank)
ri, rj = jspan("const BASE_RANKLOG = ", ";   // changes applied")
RL = json.loads(s[ri:rj])
ig = re.search(r'const BASE_IGNORED = (\[[^\]]*\])', s)
IGNORED = set(json.loads(ig.group(1)))
aliases = json.load(open(ALIASES, encoding="utf8")) if os.path.exists(ALIASES) else {}
aliases.update(U.get("aliases", {}))
renames = [tuple(x) for x in U.get("renames", [])]
left = list(U.get("left", []))
joined = {j["name"] if isinstance(j, dict) else j: (j.get("from", "Mon") if isinstance(j, dict) else "Mon") for j in U.get("joined", [])}
new_names = {n for _, n in renames} | set(joined)

errors = []
for o, n in renames:
    if o not in raw_names: errors.append(f"rename: '{o}' is not a dashboard name")
for n in left:
    if n not in raw_names: errors.append(f"left: '{n}' is not a dashboard name")

def res(n, where):
    """game spelling -> dashboard name"""
    n2 = aliases.get(n, n)
    if n2 in raw_names or n2 in new_names: return n2
    errors.append(f"{where}: unknown name '{n}'")
    return n2

# ---------- resolve every section ----------
power = [(res(n, "power"), float(p), int(str(g)[-1])) for n, p, g in U.get("power", [])]
march = [(res(n, "march"), float(v)) for n, v in U.get("march", [])]
vs = U.get("vs")
VS = {}
if vs:
    for d, rows in vs["days"].items():
        if d not in DAYS + ["Sat"]: errors.append(f"vs: bad day '{d}'")
        VS[d] = {res(n, "vs " + d): float(v) for n, v in rows}
evs = []
for e in U.get("events", []):
    e = dict(e)
    e["rows"] = [[res(n, "event " + e["id"]), v] for n, v in e["rows"]]
    if e.get("expected"): e["expected"] = [res(n, "event " + e["id"] + " roster") for n in e["expected"]]
    evs.append(e)
for n in joined:
    if power and n not in {x[0] for x in power}: errors.append(f"joined: '{n}' is not in the power list")

if power:
    in_list = {x[0] for x in power}
    cur_new = {n: o for o, n in renames}
    # players still shown as members but absent from the members screen
    a2 = s.index("const RAW"); b2 = s.index("const EXTRA_SNAPS")
    active = []
    for m in re.finditer(r'\["((?:[^"\\]|\\.)*)",\d,[^\]{]*?(\{[^}]*\})?\]', s[a2:b2]):
        active.append((m.group(1), m.group(2) or ""))
    # last entry of each chain = current dashboard name
    merged_away = {n for n, o in active if "m:" in o or "left:" in o}
    current = {n for n, o in active} - merged_away - set(left) - {o for o, _ in renames}
    snaps = re.findall(r'\{d:"([0-9-]+)",k:"power",rows:(\[.*?\]\])\}', s)
    cur_has_power = {r[0] for r in json.loads(max(snaps)[1])} if snaps else set()
    missing = sorted(n for n in current if n in cur_has_power and n not in in_list)
    if missing: errors.append("in the dashboard but not in the members list (left? renamed?): " + ", ".join(missing))

if "--force" not in sys.argv:
    if (power or march) and re.search(r'\{d:"%s",k:"(power|htp)"' % re.escape(U.get("snapshot", "")), s):
        errors.append(f"readings dated {U.get('snapshot')} are already in index.html (already applied? use --force to add anyway)")
    rawpart = s[s.index("const RAW"):s.index("const EXTRA_SNAPS")]
    lastent = lambda n: (re.findall(r'\["' + re.escape(n) + r'",\d,[^\]]*\]', rawpart) or [""])[-1]
    for o, n in renames:
        if "{m:" in lastent(o): errors.append(f"rename: '{o}' was already renamed")
    for n in left:
        if "left:true" in lastent(n): errors.append(f"left: '{n}' is already marked as left")
if errors:
    print("STOP - fix these before applying:\n  " + "\n  ".join(dict.fromkeys(errors)))
    sys.exit(1)

# ---------- rank rule ----------
def prevrank(name):
    r = last_rank[name]
    for w in sorted(RL):
        if name in RL[w]: r = RL[w][name][1]
    return r
log, FIN = {}, {}
if U.get("rank_update"):
    if not (vs and power and all(d in VS for d in DAYS)):
        sys.exit("rank_update needs the power list and all 5 VS days (Mon-Fri)")
    for n, p, g in power:
        if n in IGNORED: continue
        old = [o for o, nn in renames if nn == n]; key = old[0] if old else n
        pr = g if n in joined else prevrank(key)
        if g >= 4:
            FIN[n] = g
        else:
            ds = DAYS[DAYS.index(joined[n]):] if n in joined else DAYS
            FIN[n] = 3 if all(VS[d].get(n, 0) >= VS_DAY_MIN for d in ds) else 2
        if pr != FIN[n]: log[n] = [pr, FIN[n]]
    print(f"rank changes: {len(log)} ({sum(1 for v in log.values() if v[1] < v[0])} down, {sum(1 for v in log.values() if v[1] > v[0])} up)")
    for n, (f, t) in sorted(log.items(), key=lambda x: (x[1][1] - x[1][0], x[0])): print(f"  {n}: R{f} -> R{t}")

print(f"power rows {len(power)}, march rows {len(march)}, VS days {sorted(VS)}, events {len(evs)}, renames {len(renames)}, left {len(left)}, joined {len(joined)}")
if CHECK:
    print("check OK - nothing written"); sys.exit(0)

# ---------- write index.html ----------
def addopt(name, opt):
    global s
    base = s.index("const RAW"); end0 = s.index("const EXTRA_SNAPS")
    ms = list(re.finditer(r'(\["' + re.escape(name) + r'",\d,[^\],{]*,[^\],{]*)\]', s[base:end0]))
    assert ms, name
    m = ms[-1]; s = s[:base + m.start()] + m.group(1) + "," + opt + "]" + s[base + m.end():]
for o, n in renames: addopt(o, '{m:%s}' % json.dumps(n, ensure_ascii=False))
for n in left: addopt(n, "{left:true}")
for n, r in FIN.items():
    if n in new_names: continue
    base = s.index("const RAW"); end0 = s.index("const EXTRA_SNAPS")
    ms = list(re.finditer(r'\["' + re.escape(n) + r'",(\d),', s[base:end0])); assert ms, n
    st = base + ms[-1].start(1); s = s[:st] + str(r) + s[st + 1:]
grp = {n: g for n, p, g in power}
adds = "".join(",[%s,%d,null,null]" % (json.dumps(n, ensure_ascii=False), FIN.get(n, grp.get(n, 2))) for n in [n for _, n in renames] + list(joined))
if adds:
    end = s.index("];", s.index("const RAW")); s = s[:end] + adds + s[end:]
if log:
    RL[vs["week"]] = log
    ri, rj = jspan("const BASE_RANKLOG = ", ";   // changes applied")
    s = s[:ri] + json.dumps(RL, ensure_ascii=False, separators=(",", ":")) + s[rj:]
if VS:
    vi = s.index("const VS_BASE = ") + len("const VS_BASE = "); depth = 0
    for j in range(vi, len(s)):
        if s[j] == "{": depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0: break
    VB = json.loads(s[vi:j + 1])
    wk = VB.setdefault(vs["week"], {})
    for d, m in VS.items(): wk[d] = [[n, v] for n, v in sorted(m.items(), key=lambda x: -x[1])]
    s = s[:vi] + json.dumps(VB, ensure_ascii=False, separators=(",", ":")) + s[j + 1:]
snaps = []
if power: snaps.append('{d:"%s",k:"power",rows:%s}' % (U["snapshot"], json.dumps([[n, p] for n, p, g in power], ensure_ascii=False, separators=(",", ":"))))
if march: snaps.append('{d:"%s",k:"htp",rows:%s}' % (U["snapshot"], json.dumps([[n, v] for n, v in march], ensure_ascii=False, separators=(",", ":"))))
if snaps:
    ei = s.index("];", s.index("const EXTRA_SNAPS")); body = s[:ei].rstrip()
    s = body + ",\n " + ",\n ".join(snaps) + "\n" + s[ei:]
open(INDEX, "w", encoding="utf8").write(s)

# ---------- events ----------
if evs:
    E = json.load(open(EVENTS, encoding="utf8"))
    ids = {e["id"] for e in evs}
    E = [e for e in E if e["id"] not in ids] + evs
    E.sort(key=lambda e: e["date"])
    json.dump(E, open(EVENTS, "w", encoding="utf8"), ensure_ascii=False, indent=1)
if U.get("aliases"):
    json.dump(aliases, open(ALIASES, "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
print("applied - now run: python3 tools/build_all.py")
