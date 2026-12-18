"""
Second comparison figure — the three things that actually separate the methods:

  1. band width over time      does the test weaken as data arrives?
  2. baseline drift over time  does "normal" follow the deterioration?
  3. which cells each flags    do they agree?
"""
import os
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt          # noqa: E402
import numpy as np                       # noqa: E402
import pandas as pd                      # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
MIN_HIST, FLOOR, WINDOW, ZCUT = 5, 2.0, 6, 3.5
FIXED_REF = ["04-2025", "05-2025", "06-2025", "07-2025",
             "08-2025", "09-2025", "10-2025", "11-2025"]

METHODS = [
    ("A  median+MAD, all history", "median", "mad", "expanding", "#c0392b", "-"),
    ("B  mean+SD, all history",    "mean",   "sd",  "expanding", "#e67e22", "-"),
    ("C  median+MAD, rolling 6",   "median", "mad", "rolling",   "#8e44ad", "--"),
    ("D  mean+SD, rolling 6",      "mean",   "sd",  "rolling",   "#2980b9", "--"),
    ("E  median+MAD, frozen base", "median", "mad", "fixed",     "#148f77", "-"),
]


def ckey(c):
    mm, yy = c.split("-")
    return int(yy), int(mm)


def stats_for(hist, centre, spread):
    c = statistics.median(hist) if centre == "median" else statistics.mean(hist)
    if spread == "mad":
        mad = statistics.median([abs(h - c) for h in hist])
        s = mad / 0.6745 if mad else (statistics.pstdev(hist) or 0.0)
    else:
        s = statistics.pstdev(hist) if len(hist) > 1 else 0.0
    return c, s


t = pd.read_csv(os.path.join(OUT, "sw_cells_tidy.csv"))


def series(mob):
    d = t[(t.mob == mob) & (~t.is_observed_zero)].copy()
    d["k"] = d.cohort.map(ckey)
    d = d.sort_values("k")
    return d.cohort.tolist(), d.bounce_pct.tolist()


def evaluate(mob, centre, spread, window, zcut=ZCUT):
    cohorts, ys = series(mob)
    ref = [v for c, v in zip(cohorts, ys) if c in FIXED_REF]
    rows = []
    for i in range(len(ys)):
        if window == "expanding":
            hist = ys[:i]
        elif window == "rolling":
            hist = ys[max(0, i - WINDOW):i]
        else:
            if cohorts[i] in FIXED_REF:
                continue
            hist = ref
        if len(hist) < MIN_HIST:
            continue
        c, s = stats_for(hist, centre, spread)
        dev = ys[i] - c
        rows.append({"i": i, "cohort": cohorts[i], "value": ys[i],
                     "centre": c, "width": 2 * zcut * s,
                     "flag": bool(s) and abs(dev / s) >= zcut and abs(dev) >= FLOOR})
    return cohorts, ys, rows


MOB = 1
cohorts, ys, _ = evaluate(MOB, "median", "mad", "expanding")
xall = list(range(len(cohorts)))

fig = plt.figure(figsize=(15, 14))
gs = fig.add_gridspec(3, 1, height_ratios=[1, 1, 1.25], hspace=.45)

# ---------------------------------------------------- 1. band width over time
ax = fig.add_subplot(gs[0])
for label, cen, sp, win, colour, ls in METHODS:
    _, _, rows = evaluate(MOB, cen, sp, win)
    ax.plot([r["i"] for r in rows], [r["width"] for r in rows],
            marker="o", ms=4, lw=1.9, ls=ls, color=colour, label=label)
ax.set_xticks(xall); ax.set_xticklabels([], fontsize=7)
ax.set_ylabel("width of the 'normal' band (pp)")
ax.set_title("1. Does the test weaken as history grows?   "
             "flat = good, rising = the band swallows real problems",
             fontsize=11, loc="left")
ax.grid(alpha=.25); ax.legend(fontsize=8, ncol=2)
ax.annotate("every moving baseline\nroughly doubles",
            (len(cohorts) - 4, 18), fontsize=8, color="#555555")
ax.annotate("frozen stays flat", (len(cohorts) - 5, 7.2), fontsize=8,
            color="#148f77")

# -------------------------------------------------- 2. baseline drift
ax = fig.add_subplot(gs[1])
ax.plot(xall, ys, marker="o", ms=4, lw=1.5, color="#7f8c8d",
        label="actual bounce %", zorder=3)
for label, cen, sp, win, colour, ls in METHODS:
    _, _, rows = evaluate(MOB, cen, sp, win)
    ax.plot([r["i"] for r in rows], [r["centre"] for r in rows],
            lw=1.9, ls=ls, color=colour, label=label)
ax.set_xticks(xall); ax.set_xticklabels([], fontsize=7)
ax.set_ylabel("bounce % (POS)")
ax.set_title("2. What each method calls 'normal'   "
             "lines that climb are absorbing the deterioration",
             fontsize=11, loc="left")
ax.grid(alpha=.25); ax.legend(fontsize=8, ncol=2, loc="upper left")
ax.annotate("rolling 'normal' reaches ~15%\n(pre-shift normal was ~11%)",
            (12.2, 15.6), fontsize=8, color="#8e44ad")

# ------------------------------------------- 3. which cells each method flags
ax = fig.add_subplot(gs[2])
mobs_all = sorted(t.mob.unique())
cells, labels = [], []
for label, cen, sp, win, colour, ls in METHODS:
    flagged = set()
    for mb in mobs_all:
        try:
            _, _, rows = evaluate(mb, cen, sp, win)
        except Exception:
            continue
        for r in rows:
            if r["flag"]:
                flagged.add((mb, r["cohort"]))
    cells.append(flagged)
    labels.append(label.split("  ")[0])

union = sorted({c for s in cells for c in s},
               key=lambda k: (ckey(k[1]), k[0]))
grid = np.zeros((len(cells), len(union)))
for r, s in enumerate(cells):
    for c_i, key in enumerate(union):
        grid[r, c_i] = 1 if key in s else 0

ax.imshow(grid, aspect="auto", cmap="Greens", vmin=0, vmax=1.4)
ax.set_yticks(range(len(labels)))
ax.set_yticklabels([m[0] + "  " + m.split("  ")[-1]
                    for m in [x for x in labels]], fontsize=9)
ax.set_yticklabels(labels, fontsize=10)
ax.set_xticks(range(len(union)))
ax.set_xticklabels([f"{c}\nMOB {m}" for m, c in union],
                   rotation=90, fontsize=6.5)
for r in range(len(cells)):
    for c_i in range(len(union)):
        if grid[r, c_i]:
            ax.text(c_i, r, "\u2713", ha="center", va="center",
                    fontsize=8, color="#145a32")
ax.set_xticks([i - .5 for i in range(len(union) + 1)], minor=True)
ax.set_yticks([i - .5 for i in range(len(cells) + 1)], minor=True)
ax.grid(which="minor", color="white", lw=1.2)
ax.tick_params(which="minor", length=0)
counts = [int(g.sum()) for g in grid]
ax.set_title("3. Which cells each method flags   "
             f"({len(union)} distinct cells flagged by at least one method; "
             f"counts {counts})", fontsize=11, loc="left")

fig.suptitle("Median vs rolling average vs frozen baseline — what actually "
             "differs\nMOB 1 for panels 1 and 2; all MOBs for panel 3",
             fontsize=12.5, y=.975)

p = os.path.join(OUT, "method_comparison_2.png")
fig.savefig(p, dpi=130, bbox_inches="tight")
print(f"wrote {p}")

print("\ncells flagged by each method (all MOBs):")
for lab, s in zip(labels, cells):
    print(f"  {lab}: {len(s)}")
print(f"\nflagged by ALL five : {len(set.intersection(*cells))}")
print(f"flagged by only one : "
      f"{sum(1 for k in union if sum(k in s for s in cells) == 1)}")
