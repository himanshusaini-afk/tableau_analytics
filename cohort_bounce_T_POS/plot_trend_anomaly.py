"""
Small multiples: one panel per MOB column (the vertical trend), with its
rolling median band and the flagged anomalies marked on the line.

This is the clearest single view of "trend + anomaly" — each panel is one
vertical column of the Tableau matrix, read left to right as a time series.
"""
import json
import os
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt          # noqa: E402

import anomaly                           # noqa: E402
import tpos                              # noqa: E402

RUN = os.path.join(tpos.OUT, "anomaly_run.json")
run = json.load(open(RUN)) if os.path.exists(RUN) else {"findings": []}
flagged = {(f["cohort"], f["mob"]): f for f in run["findings"]}

with tpos.Session() as s:
    fresh = s.freshness()
    sheets = tpos.fetch_alldata(s, tag="trendplot")
cells = tpos.parse_alldata(sheets, "Cohortwise POS T")

cohorts = sorted({c for c, _ in cells}, key=tpos.ckey)
xpos = {c: i for i, c in enumerate(cohorts)}

PANELS = [1, 2, 3, 4, 5, 6, 7, 8]
fig, axes = plt.subplots(4, 2, figsize=(15.5, 15), sharex=True)
axes = axes.ravel()

for ax, mob in zip(axes, PANELS):
    col = anomaly._series(cells, mob)          # zeros/blanks already removed
    if not col:
        ax.set_visible(False)
        continue
    xs = [xpos[c] for c, _ in col]
    ys = [v for _, v in col]

    # expanding median + MAD band, using only EARLIER cohorts (no lookahead)
    bx, bmed, blo, bhi = [], [], [], []
    for i in range(anomaly.MIN_HISTORY, len(col)):
        hist = ys[:i]
        med = statistics.median(hist)
        mad = statistics.median([abs(h - med) for h in hist]) or 0.0
        # MAD -> comparable to sd, then the z threshold expressed as a band
        sd_like = mad / 0.6745 if mad else (statistics.pstdev(hist) or 0.0)
        bx.append(xs[i])
        bmed.append(med)
        blo.append(med - anomaly.Z_THRESHOLD * sd_like)
        bhi.append(med + anomaly.Z_THRESHOLD * sd_like)

    if bx:
        ax.fill_between(bx, blo, bhi, color="#2c3e50", alpha=.09,
                        label="expected band")
        ax.plot(bx, bmed, ls="--", lw=1.1, color="#2c3e50",
                label="running median")

    ax.plot(xs, ys, marker="o", ms=4, lw=1.7, color="#7f8c8d",
            label=f"MOB {mob} actual", zorder=3)

    # mark anomalies
    up_x, up_y, dn_x, dn_y = [], [], [], []
    for c, v in col:
        f = flagged.get((c, mob))
        if not f:
            continue
        (up_x if f["direction"] == "above" else dn_x).append(xpos[c])
        (up_y if f["direction"] == "above" else dn_y).append(v)
        ax.annotate(f"{c}\n{v:.2f}% ({f['deviation_pp']:+.1f}p)",
                    (xpos[c], v), fontsize=6.6, ha="center",
                    va="bottom" if f["direction"] == "above" else "top",
                    xytext=(0, 9 if f["direction"] == "above" else -9),
                    textcoords="offset points",
                    bbox=dict(boxstyle="round,pad=.22",
                              fc="#ffe9e9" if f["direction"] == "above"
                                 else "#e8f1fb",
                              ec="#b03a2e" if f["direction"] == "above"
                                 else "#1f4e79", lw=.7))
    if up_x:
        ax.scatter(up_x, up_y, s=120, marker="^", color="#c0392b",
                   zorder=5, label="anomaly above")
    if dn_x:
        ax.scatter(dn_x, dn_y, s=120, marker="v", color="#1f4e79",
                   zorder=5, label="anomaly below")

    n_assessed = max(0, len(col) - anomaly.MIN_HISTORY)
    ax.set_title(f"MOB {mob}   n={len(col)} cohorts · {n_assessed} assessable · "
                 f"{len(up_x) + len(dn_x)} flagged",
                 fontsize=9.5, loc="left")
    ax.set_ylabel("bounce % (POS)", fontsize=8)
    ax.grid(alpha=.22)
    ax.tick_params(labelsize=7)
    if mob == 1:
        ax.legend(fontsize=7, loc="upper left", ncol=2, framealpha=.9)

for ax in axes[len(PANELS):]:
    ax.set_visible(False)
for ax in axes[-2:]:
    ax.set_xticks(range(len(cohorts)))
    ax.set_xticklabels(cohorts, rotation=70, fontsize=7)
    ax.set_xlabel("origination cohort", fontsize=8)

fig.suptitle(
    "Vertical MOB trends with anomalies — Cohort Wise Bounce, T POS, "
    "Samsung Mobility\n"
    f"each panel is one MOB column read down the cohorts · "
    f"band = running median ±{anomaly.Z_THRESHOLD}σ(MAD) from EARLIER cohorts "
    f"only · source as-of {fresh['datasource_updated_at_utc']}",
    fontsize=12, y=0.997)
fig.tight_layout(rect=[0, 0, 1, 0.975])

out = os.path.join(tpos.OUT, "trend_with_anomalies.png")
fig.savefig(out, dpi=125, bbox_inches="tight")
print(f"wrote {out}")
print(f"  panels: {PANELS}")
print(f"  anomalies marked: {sum(1 for (c, m) in flagged if m in PANELS)}")
