#!/usr/bin/env python3
"""Turn the dashboard data (index.html constants + data/events.json) into the documents stored in the
v2 artifact's database, and give the data a content hash.

Documents:
  state/current          RAW, BASE_RANKLOG, VS_ADJ, BASE_IGNORED, counts, hash, asOf
  snaps/<date>_<kind>    one power or march reading   {i, d, k, rows}
  vs/<monday>            one VS week                  {week, days}
  events/<id>            one event report             (as in data/events.json)
The v2 page embeds the data of its last publish. The database only holds documents that changed since then
(data/db_state.json: v = null means "embedded in the page, not in the database"); the page lays the database
documents over its own and uses the result when state/current's hash differs from its own.
"""
import json, os, re, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def js_to_json(t):
    """JS object/array literal (unquoted keys, single-line comments, trailing commas) -> JSON text."""
    out, i, n = [], 0, len(t)
    while i < n:
        c = t[i]
        if c == '"':
            j = i + 1
            while t[j] != '"':
                j += 2 if t[j] == "\\" else 1
            out.append(t[i:j + 1]); i = j + 1; continue
        if c == "/" and t[i + 1:i + 2] == "/":
            while i < n and t[i] != "\n": i += 1
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (t[j].isalnum() or t[j] == "_"): j += 1
            w = t[i:j]; k = j
            while k < n and t[k] in " \t\r\n": k += 1
            if k < n and t[k] == ":" and w not in ("true", "false", "null"):
                out.append(json.dumps(w))
            else:
                out.append(w)
            i = j; continue
        out.append(c); i += 1
    s = "".join(out)
    s = re.sub(r",(\s*[\]}])", r"\1", s)
    return s


def literal(src, name):
    i, j = span(src, name)
    return json.loads(js_to_json(src[i:j + 1]))


def span(src, name):
    """start and end (inclusive) of the array/object literal assigned by `const NAME = `"""
    i = src.index("const " + name + " = ") + len("const " + name + " = ")
    op = src[i]; cl = {"[": "]", "{": "}"}[op]; d = 0; j = i
    while True:
        c = src[j]
        if c == '"':
            j += 1
            while src[j] != '"': j += 2 if src[j] == "\\" else 1
        elif c == "/" and src[j + 1] == "/":
            while src[j] != "\n": j += 1
            continue
        elif c in "[{": d += 1
        elif c in "]}":
            d -= 1
            if d == 0: break
        j += 1
    return i, j


def load(root=ROOT):
    src = open(os.path.join(root, "index.html"), encoding="utf8").read()
    D = {k: literal(src, k) for k in ("RAW", "BASE_RANKLOG", "VS_ADJ", "VS_BASE", "EXTRA_SNAPS", "BASE_IGNORED")}
    D["EVENTS"] = json.load(open(os.path.join(root, "data", "events.json"), encoding="utf8"))
    return D


def canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def data_hash(D):
    return hashlib.sha256(canon(D).encode()).hexdigest()[:16]


def docs(D):
    """{path: body}"""
    out = {}
    for i, s in enumerate(D["EXTRA_SNAPS"]):
        out["snaps/%s_%s" % (s["d"], s["k"])] = {"i": i, "d": s["d"], "k": s["k"], "rows": s["rows"]}
    for w, days in D["VS_BASE"].items():
        out["vs/" + w] = {"week": w, "days": days}
    for e in D["EVENTS"]:
        out["events/" + e["id"]] = e
    dates = [s["d"] for s in D["EXTRA_SNAPS"]] + [e["date"] for e in D["EVENTS"]] + list(D["VS_BASE"])
    out["state/current"] = {"hash": data_hash(D), "asOf": max(dates),
                            "RAW": D["RAW"], "BASE_RANKLOG": D["BASE_RANKLOG"], "VS_ADJ": D["VS_ADJ"],
                            "BASE_IGNORED": D["BASE_IGNORED"],
                            "counts": {"snaps": len(D["EXTRA_SNAPS"]), "vs": len(D["VS_BASE"]), "events": len(D["EVENTS"])}}
    for p in out:
        assert re.fullmatch(r"[A-Za-z0-9_.~:@+-]+/[A-Za-z0-9_.~:@+-]+", p), "bad db path " + p
    return out


def doc_hash(body):
    return hashlib.sha256(canon(body).encode()).hexdigest()[:16]


if __name__ == "__main__":
    D = load(); X = docs(D)
    print(len(X), "docs, hash", data_hash(D), "largest", max((len(canon(b)), p) for p, b in X.items()))
