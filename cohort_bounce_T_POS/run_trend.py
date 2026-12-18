"""
Pull the T POS matrix and emit vertical MOB trend lines.

"Vertical" = hold MOB fixed, read down successive cohorts 04-2025 .. 10-2026.
That is the same-loan-age (vintage) comparison.

Outputs into output/:
  matrix_display.csv   cohort x MOB grid, exactly as shown on screen
  cells_tidy.csv       one row per (cohort, MOB) with numerator/denominator
  mob_series.csv       long format, ready to plot: mob, seq, cohort, pct
  mob_summary.csv      per-MOB stats for the vertical column
"""
import csv
import os
import sys

import tpos

MOB_FOCUS = int(sys.argv[1]) if len(sys.argv) > 1 else 1
W = 86

os.makedirs(tpos.OUT, exist_ok=True)

with tpos.Session() as s:
    fresh = s.freshness()
    xlsx = s.fetch_crosstab(tag="tpos")
    png = s.fetch_png(tag="tpos")

cells = tpos.parse_crosstab(xlsx)
cohorts = tpos.cohorts_in(cells)
mobs = tpos.mobs_in(cells)

print("=" * W)
print("COHORT WISE BOUNCE — T POS")
print("=" * W)
print(f"  scope        : cohorts {tpos.COHORT_FIRST} .. {tpos.COHORT_LAST}")
print(f"  matrix       : {tpos.SHEET}   (mode POS, flag T)")
print(f"  source as-of : {fresh['datasource_updated_at_utc']}  (UTC)")
print(f"  retrieved    : {fresh['retrieved_at_utc']}")
print(f"  cohorts      : {len(cohorts)}  ({cohorts[0]} .. {cohorts[-1]})")
print(f"  MOB columns  : {mobs[0]} .. {mobs[-1]}")
print(f"  cells        : {len(cells)}")
print(f"  raw xlsx     : {os.path.relpath(xlsx, tpos.HERE)}")
print(f"  citation png : {os.path.relpath(png, tpos.HERE)}")

# ------------------------------------------------------- 1. display matrix CSV
p = os.path.join(tpos.OUT, "matrix_display.csv")
with open(p, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["cohort"] + [f"MOB{m}" for m in mobs])
    for co in cohorts:
        w.writerow([co] + [cells[(co, m)]["bounce_pct_display"]
                           if (co, m) in cells else "" for m in mobs])

# ------------------------------------------------------------- 2. tidy cells
p2 = os.path.join(tpos.OUT, "cells_tidy.csv")
with open(p2, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=[
        "cohort", "mob", "bounce_pct", "bounce_pct_display", "bounced_m",
        "base_m", "orig_amount_m", "rem_pos_pct", "wt_avg_tenor",
        "wt_avg_roi", "is_observed_zero", "source_as_of_utc"])
    w.writeheader()
    for co in cohorts:
        for m in mobs:
            r = cells.get((co, m))
            if not r:
                continue
            w.writerow({k: r.get(k) for k in
                        ("cohort", "mob", "bounce_pct", "bounce_pct_display",
                         "bounced_m", "base_m", "orig_amount_m", "rem_pos_pct",
                         "wt_avg_tenor", "wt_avg_roi", "is_observed_zero")}
                       | {"source_as_of_utc": fresh["datasource_updated_at_utc"]})

# -------------------------------------------- 3. vertical series, all MOBs
p3 = os.path.join(tpos.OUT, "mob_series.csv")
with open(p3, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["mob", "seq", "cohort", "bounce_pct", "bounced_m", "base_m"])
    for m in mobs:
        for i, r in enumerate(tpos.mob_series(cells, m), start=1):
            w.writerow([m, i, r["cohort"], r["bounce_pct"],
                        r["bounced_m"], r["base_m"]])

# ------------------------------------------------------- 4. per-MOB summary
p4 = os.path.join(tpos.OUT, "mob_summary.csv")
summaries = [tpos.describe_series(cells, m) for m in mobs]
keys = ["mob", "n", "first_cohort", "last_cohort", "min", "max", "mean",
        "median", "stdev", "latest", "latest_cohort", "first_to_last_pp",
        "zeros_excluded", "blanks"]
with open(p4, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
    w.writeheader()
    for d in summaries:
        if d.get("n"):
            w.writerow(d)

print(f"\n  wrote: {', '.join(os.path.basename(x) for x in (p, p2, p3, p4))}")

# ============================================================ the focus series
print("\n" + "=" * W)
print(f"VERTICAL TREND LINE — MOB {MOB_FOCUS}  (same loan age, down the cohorts)")
print("=" * W)
series = tpos.mob_series(cells, MOB_FOCUS)
print(f"  {'#':>3}  {'cohort':<9}{'bounce %':>10}{'bounced':>12}{'base':>14}"
      f"{'vs prev':>10}")
print("  " + "-" * 80)
prev = None
for i, r in enumerate(series, start=1):
    delta = f"{r['bounce_pct'] - prev:+.2f}pp" if prev is not None else "-"
    print(f"  {i:>3}  {r['cohort']:<9}{r['bounce_pct_display']:>10}"
          f"{(r['bounced_m'] or 0):>11,.1f}M{(r['base_m'] or 0):>13,.1f}M"
          f"{delta:>10}")
    prev = r["bounce_pct"]
print("  " + "-" * 80)

d = tpos.describe_series(cells, MOB_FOCUS)
print(f"  n={d['n']}  min={d['min']:.2f}%  max={d['max']:.2f}%  "
      f"mean={d['mean']:.2f}%  median={d['median']:.2f}%  sd={d['stdev']:.2f}")
print(f"  latest {d['latest_cohort']} = {d['latest']:.2f}%  "
      f"({d['latest'] - d['mean']:+.2f}pp vs mean)")
print(f"  excluded from the line: {d['zeros_excluded']} observed-zero cell(s), "
      f"{d['blanks']} blank(s)")

# ------------------------------------------------- coverage across every MOB
print("\n" + "=" * W)
print("EVERY VERTICAL COLUMN AT A GLANCE")
print("=" * W)
print(f"  {'MOB':>4}{'n':>5}{'span':>20}{'mean':>9}{'sd':>8}{'latest':>9}"
      f"{'zeros':>7}{'blanks':>8}")
print("  " + "-" * 80)
for d in summaries:
    if not d.get("n"):
        continue
    span = f"{d['first_cohort']}..{d['last_cohort']}"
    print(f"  {d['mob']:>4}{d['n']:>5}{span:>20}"
          f"{d['mean']:>8.2f}%{d['stdev']:>8.2f}{d['latest']:>8.2f}%"
          f"{d['zeros_excluded']:>7}{d['blanks']:>8}")
print("  " + "-" * 80)
print("  n shrinks as MOB grows: only older cohorts have reached high loan ages.")
print("  That is the single most important property of a vertical line here —")
print("  the newest cohorts are structurally absent from the right-hand columns.")
