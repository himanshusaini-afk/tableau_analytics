"""
Draw the vertical MOB trend lines from output/mob_series.csv.

Panel 1: one line per MOB, x = cohort. Reading down a MOB column in Tableau
         becomes a left-to-right line here.
Panel 2: the focus MOB alone, with its mean and +/-2 sd band.
"""
import csv
import os
import statistics
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt   # noqa: E402

import tpos                        # noqa: E402

FOCUS = int(sys.argv[1]) if len(sys.argv) > 1 else 1
SRC = os.path.join(tpos.OUT, "mob_series.csv")
if not os.path.exists(SRC):
    sys.exit("run_trend.py first")

series = defaultdict(list)
with open(SRC) as fh:
    for row in csv.DictReader(fh):
        series[int(row["mob"])].append(
            (row["cohort"], float(row["bounce_pct"])))

cohorts = sorted({c for v in series.values() for c, _ in v}, key=tpos.ckey)
xpos = {c: i for i, c in enumerate(cohorts)}

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 10))

# ---------------------------------------------------------------- all columns
cmap = plt.get_cmap("viridis")
mob_keys = sorted(series)
for m in mob_keys:
    pts = series[m]
    if len(pts) < 2:
        continue
    xs = [xpos[c] for c, _ in pts]
    ys = [v for _, v in pts]
    ax1.plot(xs, ys, marker="o", ms=3, lw=1.2,
             color=cmap(m / max(mob_keys)), label=f"MOB {m}", alpha=.85)

ax1.set_title("Cohort Wise Bounce — T POS · vertical MOB trend lines\n"
              "each line holds MOB fixed and reads down successive cohorts",
              fontsize=12, loc="left")
ax1.set_xticks(range(len(cohorts)))
ax1.set_xticklabels(cohorts, rotation=60, fontsize=8)
ax1.set_ylabel("bounce % (POS)")
ax1.grid(alpha=.25)
ax1.legend(ncol=7, fontsize=7, loc="upper left")

# ------------------------------------------------------------------- focus MOB
pts = series.get(FOCUS, [])
xs = [xpos[c] for c, _ in pts]
ys = [v for _, v in pts]
ax2.plot(xs, ys, marker="o", color="#c0392b", lw=2, label=f"MOB {FOCUS}")
if len(ys) > 1:
    mu, sd = statistics.mean(ys), statistics.pstdev(ys)
    ax2.axhline(mu, color="#2c3e50", ls="--", lw=1,
                label=f"mean {mu:.2f}%")
    ax2.axhspan(mu - 2 * sd, mu + 2 * sd, color="#2c3e50", alpha=.08,
                label=f"±2 sd ({mu - 2 * sd:.2f}–{mu + 2 * sd:.2f}%)")
    for x, y, (c, _) in zip(xs, ys, pts):
        if abs(y - mu) > 2 * sd:
            ax2.annotate(f"{c}\n{y:.2f}%", (x, y), fontsize=7,
                         ha="center", va="bottom",
                         xytext=(0, 6), textcoords="offset points")

ax2.set_title(f"MOB {FOCUS} alone — the vintage comparison at a single loan age",
              fontsize=11, loc="left")
ax2.set_xticks(range(len(cohorts)))
ax2.set_xticklabels(cohorts, rotation=60, fontsize=8)
ax2.set_ylabel("bounce % (POS)")
ax2.set_xlabel("origination cohort")
ax2.grid(alpha=.25)
ax2.legend(fontsize=8)

fig.tight_layout()
out = os.path.join(tpos.OUT, f"mob_trend_focus{FOCUS}.png")
fig.savefig(out, dpi=140)
print(f"wrote {out}")
print(f"  panel 1: {len([m for m in mob_keys if len(series[m]) >= 2])} MOB lines")
print(f"  panel 2: MOB {FOCUS}, n={len(ys)}")
