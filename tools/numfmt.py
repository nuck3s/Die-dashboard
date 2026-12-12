"""Read numbers written as in the game: 304.98 / 304.98M / 1.23B / 594.90K / 1,312,937,940."""
import re


def num(x, unit_m=True):
    """'304.98' '304.98M' '1.23B' '594.90K' '1,312,937,940' -> float (in M when unit_m)"""
    t = str(x).strip().replace("\u202f", "").replace(" ", "")
    m = re.fullmatch(r"([0-9.,]+)([KMB]?)", t, re.I)
    if not m: raise ValueError(f"unreadable number '{x}'")
    v, suf = m.group(1), m.group(2).upper()
    if not suf and not unit_m: v = v.replace(",", "")                      # raw score: commas group thousands
    elif v.count(",") == 1 and "." not in v: v = v.replace(",", ".")      # 12,5 / 1,23B: decimal comma
    else: v = v.replace(",", "")
    f = float(v)
    if not unit_m: return f * {"": 1, "M": 1e6, "B": 1e9, "K": 1e3}[suf]   # raw number (event scores)
    return f * {"": 1, "M": 1, "B": 1000, "K": 0.001}[suf]
