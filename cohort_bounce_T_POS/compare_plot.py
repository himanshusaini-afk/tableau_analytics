"""
Visual comparison at MOB 1: expanding median+MAD vs rolling mean+SD vs a
frozen pre-shift baseline. Plus a z-cutoff sensitivity sweep, because the
cutoff and the baseline interact.
"""
import os
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt          # noqa: E402
import pandas as pd                      # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
MIN_HIST, FLOOR, WINDOW = 5, 2.0, 6
FIXED_REF = ["04-2025", "05-2025", "06-2025", "07-2025",
             "08-2025", "09-2025", "10-2025", "11-2025"]


def ckey(c):
    mm, yy = c.split("-")
    return int(yy), int(mm)


t = pd.read_csv(os.path.join(OUT, "sw_cells_tidy.csv"))
m1 = t[(t.mob == 1) & (~t.is_observed_zero)].copy()
m1["k"] = m1.cohort.map(ckey)
m1 = m1.sort_values("k")
cohorts = m1.cohort.tolist()
ys = m1.bounce_pct.tolist()
x = list(range(len(cohorts)))


def stats_for(hist, centre, spread):
    c = statistics.median(hist) if centre == "median" else statistics.mean(hist)
    if spread == "mad":
        mad = statistics.median([abs(h - c) for h in hist])
        s = mad / 0.6745 if mad else (statistics.pstdev(hist) or 0.0)
    else:
        s = statistics.pstdev(hist) if len(hist) > 1 else 0.0
    return c, s


def band(centre, spread, window, zcut):
    """-> (idx, centre, lo, hi, flagged idx list)"""
    idx, cen, lo, hi, flags = [], [], [], [], []
    ref = [v for c, v in zip(cohorts, ys) if c in FIXED_REF]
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
        idx.append(i); cen.append(c)
        lo.append(c - zcut * s); hi.append(c + zcut * s)
        dev = ys[i] - c
        if s and abs(dev / s) >= zcut and abs(dev) >= FLOOR:
            flags.append(i)
    return idx, cen, lo, hi, flags


SPECS = [
    ("A  expanding median + MAD", "median", "mad", "expanding", "#c0392b"),
    ("D  rolling mean + SD",      "mean",   "sd",  "rolling",   "#2980b9"),
    ("E  frozen pre-shift median + MAD", "median", "mad", "fixed", "#148f77"),
]

fig = plt.figure(figsize=(15, 13))
gs = fig.add_gridspec(4, 1, height_ratios=[1, 1, 1, 1.15], hspace=.42)

for row, (label, cen_t, sp_t, win, colour) in enumerate(SPECS):
    ax = fig.add_subplot(gs[row])
    idx, cen, lo, hi, flags = band(cen_t, sp_t, win, 3.5)

    ax.plot(x, ys, marker="o", ms=4, lw=1.6, color="#7f8c8d",
            label="actual", zorder=3)
    ax.fill_between(idx, lo, hi, color=colour, alpha=.13, label="normal band")
    ax.plot(idx, cen, ls="--", lw=1.3, color=colour, label="centre")
    if flags:
        ax.scatter([x[i] for i in flags], [ys[i] for i in flags],
                   s=130, marker="^", color=colour, zorder=5,
                   label=f"flagged ({len(flags)})")

    # highlight the four cohorts that are high but keep escaping
    for c in ("06-2026", "07-2026", "10-2026"):
        i = cohorts.index(c)
        ax.scatter([i], [ys[i]], s=70, facecolor="none",
                   edgecolor="#000000", lw=1.4, zorder=6)

    width_first = hi[0] - lo[0]
    width_last = hi[-1] - lo[-1]
    ax.set_title(f"{label}   band width {width_first:.1f}pp -> "
                 f"{width_last:.1f}pp  (x{width_last/width_first:.1f})   "
                 f"{len(flags)} flagged",
                 fontsize=10.5, loc="left")
    ax.set_xticks(x)
    ax.set_xticklabels(cohorts if row == len(SPECS) - 1 else [],
                       rotation=60, fontsize=7)
    ax.set_ylabel("bounce % (POS)", fontsize=8)
    ax.set_ylim(0, 28)
    ax.grid(alpha=.22)
    ax.legend(fontsize=7.5, loc="upper left", ncol=4)

# ------------------------------------------------- z-cutoff sensitivity sweep
ax = fig.add_subplot(gs[3])
cuts = [2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
for label, cen_t, sp_t, win, colour in SPECS:
    counts = [len(band(cen_t, sp_t, win, z)[4]) for z in cuts]
    ax.plot(cuts, counts, marker="o", lw=1.8, color=colour,
            label=label.split("  ")[0] + "  " + label.split("  ")[1])
ax.axvline(3.5, ls=":", color="#555555", lw=1.2)
ax.annotate("cutoff used\nin the notebook", (3.5, ax.get_ylim()[1] * .72),
            fontsize=7.5, ha="left", xytext=(6, 0),
            textcoords="offset points")
ax.set_xlabel("z cutoff")
ax.set_ylabel("cells flagged at MOB 1")
ax.set_title("Sensitivity: how many cells flag as the cutoff loosens",
             fontsize=10.5, loc="left")
ax.grid(alpha=.25)
ax.legend(fontsize=8)

fig.suptitle("MOB 1 — median vs rolling average vs frozen baseline\n"
             "black rings mark 06-2026, 07-2026 and 10-2026: high values that "
             "most methods miss", fontsize=12.5, y=.985)

p = os.path.join(OUT, "method_comparison.png")
fig.savefig(p, dpi=130, bbox_inches="tight")
print(f"wrote {p}")

# ------------------------------------------------- print the sweep as a table
print("\nz-cutoff sweep at MOB 1 (cells flagged):")
print(f"  {'cutoff':>8}" + "".join(f"{s[0].split()[0]:>8}" for s in SPECS))
for z in cuts:
    row = f"  {z:>8.1f}"
    for label, cen_t, sp_t, win, colour in SPECS:
        row += f"{len(band(cen_t, sp_t, win, z)[4]):>8}"
    print(row)

print("\ndoes each method catch the three escapees, by cutoff?")
for c in ("06-2026", "07-2026", "10-2026"):
    i = cohorts.index(c)
    print(f"\n  {c} = {ys[i]:.2f}%")
    for label, cen_t, sp_t, win, colour in SPECS:
        hits = [z for z in cuts if i in band(cen_t, sp_t, win, z)[4]]
        first = f"caught at z<={max(hits):.1f}" if hits else "never caught"
        print(f"    {label.split('  ')[0]:<3}{label.split('  ')[1]:<34}{first}")
