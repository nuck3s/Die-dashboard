#!/usr/bin/env python3
"""Turn a scrolling screen recording into a few contact sheets to read.

Usage: python3 tools/video_frames.py <video.mp4> <out_dir> [--crop Y0:Y1] [--step PX] [--per 4]

- extracts frames at 10 fps, scaled to 540 px wide (ffmpeg)
- follows the scroll of the list region (--crop, in 540-px-wide coordinates; default 300:1010)
- keeps one sharp frame every --step px of scroll (default 240, about 3 list rows)
- writes out_dir/sheet_NN.jpg with --per frames side by side, plus out_dir/frames/f_NNNN.jpg
Read the sheets in order; neighbouring frames overlap, so every row appears at least once.
Check that ranks are contiguous and values decreasing (ranking screens) before using them.
Needs: ffmpeg, python3 with opencv-python and numpy.
"""
import sys, os, glob, subprocess
import cv2, numpy as np

argv, a, opt = sys.argv[1:], [], {}
while argv:
    x = argv.pop(0)
    if x.startswith("--"): opt[x] = argv.pop(0)
    else: a.append(x)
if len(a) != 2: sys.exit(__doc__)
video, out = a
y0, y1 = map(int, opt.get("--crop", "300:1010").split(":"))
step, per = int(opt.get("--step", 240)), int(opt.get("--per", 4))
fd = os.path.join(out, "frames"); os.makedirs(fd, exist_ok=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", "fps=10,scale=540:-1", "-q:v", "3", os.path.join(fd, "f_%04d.jpg")], check=True)
fs = sorted(glob.glob(os.path.join(fd, "f_*.jpg")))
P = [cv2.imread(f)[y0:y1] for f in fs]
G = [cv2.cvtColor(p, cv2.COLOR_BGR2GRAY) for p in P]
H = G[0].shape[0]
off = [0]
for i in range(1, len(G)):
    best = None
    for f0, f1 in [(0.35, 0.6), (0.05, 0.3), (0.68, 0.93)]:
        t0, t1 = int(H * f0), int(H * f1)
        r = cv2.matchTemplate(G[i - 1], G[i][t0:t1, 10:-10], cv2.TM_SQDIFF_NORMED)
        mn, _, loc, _ = cv2.minMaxLoc(r)
        if best is None or mn < best[0]: best = (mn, loc[1] - t0)
    off.append(off[-1] + (best[1] if best[0] < 0.3 else 0))
sharp = [cv2.Laplacian(g, cv2.CV_32F).var() for g in G]
med = float(np.median(sharp))
sel, last = [], None
for i in range(len(G)):
    if sharp[i] < 0.8 * med: continue
    if last is None or abs(off[i] - last) >= step: sel.append(i); last = off[i]
if len(G) - 1 not in sel: sel.append(len(G) - 1)
for k in range(0, len(sel), per):
    row = [P[i] for i in sel[k:k + per]]
    while len(row) < per: row.append(np.zeros_like(P[0]))
    cv2.imwrite(os.path.join(out, "sheet_%02d.jpg" % (k // per)), np.hstack(row))
print(f"{len(fs)} frames, scroll {int(max(off))} px, {len(sel)} kept -> {(len(sel) + per - 1) // per} sheets in {out}")
