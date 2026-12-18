"""
Median+MAD vs rolling average+SD — a like-for-like comparison.

Two independent choices get mixed up when people say "use a rolling average",
so we vary them separately:

  CENTRE  : median      vs  mean
  SPREAD  : MAD         vs  standard deviation
  WINDOW  : expanding   vs  rolling (trailing N)

That gives four methods. Everything else is held constant: same series, same
no-lookahead rule, same z cutoff, same materiality floor.
"""
import csv
import json
import os
import statistics

import pandas as pd

Z_CUT = 3.5          # same cutoff for every method, so only the stats differ
FLOOR_PP = 2.0       # same materiality floor
MIN_HIST = 5         # same minimum history
WINDOW = 6           # trailing window for the rolling variants

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
TIDY = os.path.join(OUT, "sw_cells_tidy.csv")


def ckey(c):
    mm, yy = c.split("-")
    return int(yy), int(mm)


# ---------------------------------------------------------------- the methods
def centre_spread(hist, centre, spread):
    """Return (centre value, spread value scaled to sd-equivalent units)."""
    if centre == "median":
        c = statistics.median(hist)
    else:
        c = statistics.mean(hist)

    if spread == "mad":
        mad = statistics.median([abs(h - c) for h in hist])
        # 0.6745 scales MAD onto the sd scale, so one z cutoff fits both
        s = mad / 0.6745 if mad else (statistics.pstdev(hist) or 0.0)
    else:
        s = statistics.pstdev(hist) if len(hist) > 1 else 0.0
    return c, s


METHODS = {
    "A median+MAD exp":   ("median", "mad", "expanding"),
    "B mean+SD exp":      ("mean",   "sd",  "expanding"),
    "C median+MAD roll":  ("median", "mad", "rolling"),
    "D mean+SD roll":     ("mean",   "sd",  "rolling"),
    # E: baseline frozen on the pre-shift period, so later bad cohorts can
    # never be absorbed into "normal". The reference never moves.
    "E median+MAD fixed": ("median", "mad", "fixed"),
}

# Cohorts used as the frozen reference for method E: everything before the
# step-up visible in the charts (Apr 2025 .. Nov 2025).
FIXED_REF = ["04-2025", "05-2025", "06-2025", "07-2025",
             "08-2025", "09-2025", "10-2025", "11-2025"]


def run(cells, mobs, centre, spread, window):
    """-> (findings set, rows with full detail)"""
    found, detail = set(), []
    for mob in mobs:
        col = sorted(((c, r["pct"]) for (c, m), r in cells.items()
                      if m == mob and not r["zero"] and r["pct"] is not None),
                     key=lambda t: ckey(t[0]))
        ys = [v for _, v in col]
        for i, (cohort, x) in enumerate(col):
            if window == "expanding":
                hist = ys[:i]
            elif window == "rolling":
                hist = ys[max(0, i - WINDOW):i]
            else:                               # fixed reference period
                if cohort in FIXED_REF:         # never judge the reference itself
                    continue
                hist = [v for c, v in col if c in FIXED_REF]
            if len(hist) < MIN_HIST:
                continue
            c, s = centre_spread(hist, centre, spread)
            dev = x - c
            z = (dev / s) if s else 0.0
            hit = abs(z) >= Z_CUT and abs(dev) >= FLOOR_PP
            detail.append({
                "mob": mob, "cohort": cohort, "value": round(x, 2),
                "centre": round(c, 2), "spread": round(s, 2),
                "deviation_pp": round(dev, 2), "z": round(z, 2),
                "band_lo": round(c - Z_CUT * s, 2),
                "band_hi": round(c + Z_CUT * s, 2),
                "band_width": round(2 * Z_CUT * s, 1),
                "n_hist": len(hist), "flagged": hit,
            })
            if hit:
                found.add((mob, cohort))
    return found, detail


# --------------------------------------------------------------------- load
t = pd.read_csv(TIDY)
cells = {(r.cohort, int(r.mob)): {"pct": r.bounce_pct,
                                  "zero": bool(r.is_observed_zero)}
         for r in t.itertuples()}
mobs = sorted({m for _, m in cells})

results, details = {}, {}
for name, (c, s, w) in METHODS.items():
    f, d = run(cells, mobs, c, s, w)
    results[name] = f
    details[name] = d

W = 86
print("=" * W)
print("COMPARISON — four methods, identical cutoffs")
print("=" * W)
print(f"  z cutoff {Z_CUT} | floor {FLOOR_PP}pp | min history {MIN_HIST} | window {WINDOW}\n")
print(f"  {'method':<22}{'centre':>9}{'spread':>9}{'window':>12}{'assessed':>10}{'findings':>10}")
print("  " + "-" * 74)
for name, (c, s, w) in METHODS.items():
    print(f"  {name:<22}{c:>9}{s:>9}{w:>12}"
          f"{len(details[name]):>10}{len(results[name]):>10}")
print("  " + "-" * 74)

# ------------------------------------------------------------ agreement grid
print("\n" + "=" * W)
print("DO THEY AGREE?  (pairwise overlap of flagged cells)")
print("=" * W)
names = list(METHODS)
print(f"  {'':<22}" + "".join(f"{n.split()[0]:>8}" for n in names))
for a in names:
    row = f"  {a:<22}"
    for b in names:
        row += f"{len(results[a] & results[b]):>8}"
    print(row)
print("\n  diagonal = that method's own count; off-diagonal = cells both flagged")

# --------------------------------------------------- A vs B cell-by-cell diff
A, B = "A median+MAD exp", "B mean+SD exp"
only_a = sorted(results[A] - results[B])
only_b = sorted(results[B] - results[A])
both = sorted(results[A] & results[B])
print("\n" + "=" * W)
print(f"{A}  vs  {B}   (same window, only the statistics differ)")
print("=" * W)
print(f"  both flag        : {len(both)}")
print(f"  median+MAD only  : {len(only_a)}")
print(f"  mean+SD only     : {len(only_b)}")

da = {(d["mob"], d["cohort"]): d for d in details[A]}
db = {(d["mob"], d["cohort"]): d for d in details[B]}

if only_a:
    print(f"\n  caught by MEDIAN+MAD, missed by MEAN+SD:")
    print(f"    {'mob':>4}{'cohort':>9}{'value':>8}"
          f"{'med':>8}{'z':>7}  |{'mean':>8}{'z':>7}")
    for k in only_a:
        x, y = da[k], db[k]
        print(f"    {k[0]:>4}{k[1]:>9}{x['value']:>7.2f}%"
              f"{x['centre']:>7.2f}%{x['z']:>7.2f}  |"
              f"{y['centre']:>7.2f}%{y['z']:>7.2f}")
if only_b:
    print(f"\n  caught by MEAN+SD, missed by MEDIAN+MAD:")
    print(f"    {'mob':>4}{'cohort':>9}{'value':>8}"
          f"{'med':>8}{'z':>7}  |{'mean':>8}{'z':>7}")
    for k in only_b:
        x, y = da[k], db[k]
        print(f"    {k[0]:>4}{k[1]:>9}{x['value']:>7.2f}%"
              f"{x['centre']:>7.2f}%{x['z']:>7.2f}  |"
              f"{y['centre']:>7.2f}%{y['z']:>7.2f}")

# ------------------------------------------------ band width drift at MOB 1
print("\n" + "=" * W)
print("BAND WIDTH AT MOB 1 — does the test weaken as history grows?")
print("=" * W)
print(f"  {'cohort':<9}{'value':>8}" + "".join(
    f"{n.split()[0]:>22}" for n in names))
print(f"  {'':<9}{'':>8}" + "".join(f"{'centre  width  flag':>22}" for _ in names))
print("  " + "-" * 97)
m1 = {n: {d["cohort"]: d for d in details[n] if d["mob"] == 1} for n in names}
order = sorted({c for n in names for c in m1[n]}, key=ckey)
for c in order:
    row = f"  {c:<9}"
    v = next((m1[n][c]["value"] for n in names if c in m1[n]), None)
    row += f"{v:>7.2f}%"
    for n in names:
        d = m1[n].get(c)
        if not d:
            row += f"{'-':>22}"
        else:
            row += (f"{d['centre']:>8.2f}{d['band_width']:>7.1f}"
                    f"{'  FLAG' if d['flagged'] else '      '}")
    print(row)
print("  " + "-" * 97)

for n in names:
    ws = [d["band_width"] for d in details[n] if d["mob"] == 1]
    if ws:
        print(f"  {n:<22} width first={ws[0]:>5.1f}p  last={ws[-1]:>5.1f}p  "
              f"growth x{ws[-1]/ws[0]:.1f}")

# ---------------------------------------------- the three escapees at MOB 1
print("\n" + "=" * W)
print("THE KEY TEST — cells that escaped method A. Does any method catch them?")
print("=" * W)
print("  (06-2026 and 07-2026 at MOB 1 are HIGHER than 01-2026, which A flagged)")
print(f"\n  {'cohort':<9}{'value':>8}" + "".join(f"{n.split()[0]:>12}" for n in names))
print("  " + "-" * 60)
for c in ("01-2026", "05-2026", "06-2026", "07-2026", "10-2026"):
    row = f"  {c:<9}"
    v = next((m1[n][c]["value"] for n in names if c in m1[n]), None)
    row += f"{v:>7.2f}%" if v else f"{'-':>8}"
    for n in names:
        d = m1[n].get(c)
        row += f"{('FLAG' if d['flagged'] else 'miss') if d else '-':>12}"
    print(row)
print("  " + "-" * 60)

# ----------------------------------------------------------------- write out
rows = []
for n in names:
    for d in details[n]:
        rows.append({"method": n, **d})
pd.DataFrame(rows).to_csv(os.path.join(OUT, "method_comparison.csv"), index=False)
print(f"\nwrote output/method_comparison.csv  ({len(rows)} rows)")
with open(os.path.join(OUT, "method_comparison.json"), "w") as fh:
    json.dump({n: sorted(f"{m}|{c}" for m, c in results[n]) for n in names},
              fh, indent=2)
print("wrote output/method_comparison.json")
