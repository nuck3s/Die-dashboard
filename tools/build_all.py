#!/usr/bin/env python3
"""Rebuild every page derived from index.html + data/events.json:
players.html (v1 player view, from tools/players.patch) and v2.html (v2 dashboard).
bonus.html is NOT built here (it comes from the Bonus Marks database)."""
import subprocess, shutil, tempfile, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
with tempfile.TemporaryDirectory() as t:
    shutil.copy("index.html", os.path.join(t, "players.html"))
    r = subprocess.run(["patch", "-s", "-p0", "--fuzz=3", "--no-backup-if-mismatch", "players.html"],
                       stdin=open("tools/players.patch"), cwd=t, capture_output=True, text=True)
    if r.returncode: sys.exit("players.html patch failed:\n" + r.stdout + r.stderr)
    shutil.copy(os.path.join(t, "players.html"), "players.html")
print("players.html ok")
subprocess.run([sys.executable, "tools/build_v2.py", "v2.html"], check=True)
print("v2.html ok")
