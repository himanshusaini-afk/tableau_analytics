"""
Heatmap of the T POS matrix with anomalies ringed, plus the T vs T+1 spread.
Reads output/anomaly_run.json written by run_anomaly.py.
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as patches      # noqa: E402
import matplotlib.pyplot as plt           # noqa: E402

import anomaly                            # noqa: E402
import tpos                               # noqa: E402

RUN = os.path.join(tpos.OUT, "anomaly_run.json")
if not os.path.exists(RUN):
    raise SystemExit("run_anomaly.py first")
run = json.load(open(RUN))

with tpos.Session() as s:
    sheets = tpos.fetch_alldata(s, tag="plot")
t_cells = tpos.parse_alldata(sheets, "Cohortwise POS T")
tp_cells = tpos.parse_alldata(sheets, "Cohortwise POS T+")

cohorts = sorted({c for c, _ in t_cells}, key=tpos.ckey)
mobs = sorted({m for _, m in t_cells})
ci = {c: i for i, c in enumerate(cohorts)}
mi = {m: i for i, m in enumerate(mobs)}

fig = plt.figure(figsize=(15, 11))
gs = fig.add_gridspec(2, 1, height_ratios=[2.1, 1], hspace=0.28)
ax = fig.add_subplot(gs[0])

# ------------------------------------------------------------------- heatmap
grid = [[float("nan")] * len(mobs) for _ in cohorts]
for (c, m), r in t_cells.items():
    if r.get("is_observed_zero") or r.get("bounce_pct") is None:
        continue
    grid[ci[c]][mi[m]] = r["bounce_pct"]

im = ax.imshow(grid, aspect="auto", cmap="RdYlGn_r",
               interpolation="nearest")
cb = fig.colorbar(im, ax=ax, pad=0.015)
cb.set_label("bounce % (POS)")

ax.set_xticks(range(len(mobs)))
ax.set_xticklabels(mobs, fontsize=8)
ax.set_yticks(range(len(cohorts)))
ax.set_yticklabels(cohorts, fontsize=8)
ax.set_xlabel("MOB (months on book)")
ax.set_ylabel("origination cohort")
ax.set_title(
    "T POS matrix — anomalies ringed  (vertical scan: each cell vs EARLIER "
    "cohorts at the same MOB)\n"
    f"rule {run['rule_version']} · "
    f"source as-of {run['source_as_of_utc']} · "
    f"{len(run['findings'])} findings · grey = blank or observed 0.00%",
    fontsize=11, loc="left")

# mark blanks / zeros
for c in cohorts:
    for m in mobs:
        r = t_cells.get((c, m))
        if r is None or r.get("is_observed_zero"):
            ax.add_patch(patches.Rectangle(
                (mi[m] - .5, ci[c] - .5), 1, 1,
                facecolor="#d9d9d9", edgecolor="white", lw=.4, zorder=2))

# ring the findings
for f in run["findings"]:
    c, m = f["cohort"], f["mob"]
    if c not in ci or m not in mi:
        continue
    up = f["direction"] == "above"
    ax.add_patch(patches.Rectangle(
        (mi[m] - .48, ci[c] - .48), .96, .96, fill=False,
        edgecolor="#111111" if up else "#1f4e79", lw=2.1, zorder=4))
    ax.text(mi[m], ci[c], "▲" if up else "▼", ha="center", va="center",
            fontsize=6, color="#111111" if up else "#1f4e79", zorder=5)

ax.plot([], [], "s", mfc="none", mec="#111111", mew=2,
        label="anomaly above norm")
ax.plot([], [], "s", mfc="none", mec="#1f4e79", mew=2,
        label="anomaly below norm")
ax.legend(loc="upper right", fontsize=8, framealpha=.9)

# ---------------------------------------------------------------- spread plot
ax2 = fig.add_subplot(gs[1])
rows = anomaly.spread_scan(t_cells, tp_cells, mob=1)
xs = [ci[r["cohort"]] for r in rows]
ax2.plot(xs, [r["t"] for r in rows], marker="o", ms=4, lw=1.6,
         color="#c0392b", label="T POS")
ax2.plot(xs, [r["t_plus"] for r in rows], marker="o", ms=4, lw=1.6,
         color="#2980b9", label="T+1 POS")
ax2.fill_between(xs, [r["t_plus"] for r in rows], [r["t"] for r in rows],
                 color="#95a5a6", alpha=.30, label="spread (cures by T+1)")

for r in rows:
    z = r.get("spread_z")
    if z is not None and abs(z) >= 3.0:
        ax2.annotate(f"{r['cohort']}\nspread {r['spread_pp']:.2f}pp\n"
                     f"only {r['cured_share_pct']:.0f}% cured  (z={z:+.1f})",
                     (ci[r["cohort"]], r["t_plus"]), fontsize=7.5,
                     ha="center", va="top", xytext=(0, -16),
                     textcoords="offset points",
                     bbox=dict(boxstyle="round,pad=.3", fc="#fff3cd",
                               ec="#856404", lw=.8))

ax2.set_xticks(range(len(cohorts)))
ax2.set_xticklabels(cohorts, rotation=60, fontsize=8)
ax2.set_xlim(-0.5, len(cohorts) - 0.5)
ax2.set_ylabel("bounce % (POS)")
ax2.set_xlabel("origination cohort")
ax2.set_title("MOB 1: T vs T+1 — the gap is bounce that clears by the next "
              "presentation", fontsize=10, loc="left")
ax2.grid(alpha=.25)
ax2.legend(fontsize=8, loc="upper left")

out = os.path.join(tpos.OUT, "anomaly_map.png")
fig.savefig(out, dpi=135, bbox_inches="tight")
print(f"wrote {out}")
print(f"  {len(run['findings'])} findings ringed")
print(f"  spread panel: {len(rows)} cohorts at MOB 1")
