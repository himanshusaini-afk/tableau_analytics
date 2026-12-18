"""
Pull the current T POS (+ T+1) matrices and run the vertical anomaly scan.
Writes output/anomaly_findings.csv and output/anomaly_coverage.csv.
"""
import csv
import json
import os

import anomaly
import tpos

W = 94

with tpos.Session() as s:
    fresh = s.freshness()
    sheets = tpos.fetch_alldata(s, tag="anomaly")

t_cells = tpos.parse_alldata(sheets, "Cohortwise POS T")
tp_cells = tpos.parse_alldata(sheets, "Cohortwise POS T+")

print("=" * W)
print("VERTICAL ANOMALY SCAN — Cohort Wise Bounce, T POS, Samsung Mobility")
print("=" * W)
print(f"  source as-of : {fresh['datasource_updated_at_utc']} (UTC)")
print(f"  retrieved    : {fresh['retrieved_at_utc']}")
print(f"  scope        : cohorts {tpos.COHORT_FIRST}..{tpos.COHORT_LAST}")
print(f"  cells         : {len(t_cells)} (T), {len(tp_cells)} (T+)")

res = anomaly.scan(t_cells)
st = res["settings"]
print(f"  rule          : {res['rule_version']}  "
      f"min_history={st['MIN_HISTORY']} floor={st['MATERIALITY_PP']}pp "
      f"z>={st['Z_THRESHOLD']} local_window={st['LOCAL_WINDOW']}")

# ------------------------------------------------------------------ findings
print("\n" + "=" * W)
print(f"FINDINGS  ({len(res['findings'])})")
print("=" * W)
if not res["findings"]:
    print("  none met both the z threshold and the materiality floor.")
else:
    print(f"  {'MOB':>4}{'cohort':>10}{'value':>9}{'median':>9}{'dev':>9}"
          f"{'z':>8}{'n':>5}  {'detector':<12}dir")
    print("  " + "-" * 88)
    for f in res["findings"]:
        print(f"  {f['mob']:>4}{f['cohort']:>10}{f['value']:>8.2f}%"
              f"{f['median']:>8.2f}%{f['deviation_pp']:>+8.2f}p"
              f"{f['z']:>8.2f}{f['history_n']:>5}  {f['detector']:<12}"
              f"{f['direction']}")
    print("  " + "-" * 88)

# ------------------------------------------------------------------ coverage
print("\n" + "=" * W)
print("COVERAGE — what was actually assessed")
print("=" * W)
print(f"  {'MOB':>4}{'series n':>10}{'assessed':>10}{'short hist':>12}"
      f"{'zeros':>8}{'planned':>9}")
print("  " + "-" * 60)
tot_p = tot_a = 0
for c in res["coverage"]:
    tot_p += c["planned"]
    tot_a += c["assessed"]
    print(f"  {c['mob']:>4}{c['series_n']:>10}{c['assessed']:>10}"
          f"{c['skipped_short_history']:>12}{c['observed_zeros']:>8}"
          f"{c['planned']:>9}")
print("  " + "-" * 60)
print(f"  assessed {tot_a} of {tot_p} cells "
      f"({tot_a / tot_p * 100:.0f}%)")
print("  The rest lack 5 earlier cohorts at that MOB, or are observed zeros.")
print("  An 'all clear' can only be claimed for the assessed portion.")

# ------------------------------------------------- T vs T+1 spread at MOB 1
print("\n" + "=" * W)
print("T vs T+1 SPREAD AT MOB 1 — how much cures by next presentation")
print("=" * W)
rows = anomaly.spread_scan(t_cells, tp_cells, mob=1)
print(f"  {'cohort':<10}{'T':>8}{'T+1':>8}{'spread':>9}{'cured':>8}{'z':>8}")
print("  " + "-" * 54)
for r in rows:
    z = "" if r.get("spread_z") is None else f"{r['spread_z']:>8.2f}"
    print(f"  {r['cohort']:<10}{r['t']:>7.2f}%{r['t_plus']:>7.2f}%"
          f"{r['spread_pp']:>8.2f}p{r['cured_share_pct']:>7.1f}%{z}")
print("  " + "-" * 54)
spreads = [r["spread_pp"] for r in rows]
print(f"  spread median {sorted(spreads)[len(spreads)//2]:.2f}pp, "
      f"range {min(spreads):.2f}–{max(spreads):.2f}pp")

# ----------------------------------------------------------------- write out
os.makedirs(tpos.OUT, exist_ok=True)
if res["findings"]:
    p = os.path.join(tpos.OUT, "anomaly_findings.csv")
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(res["findings"][0].keys()))
        w.writeheader()
        for f in res["findings"]:
            w.writerow(f)
    print(f"\n  wrote {os.path.basename(p)}")

p2 = os.path.join(tpos.OUT, "anomaly_coverage.csv")
with open(p2, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(res["coverage"][0].keys()))
    w.writeheader()
    for c in res["coverage"]:
        w.writerow(c)
print(f"  wrote {os.path.basename(p2)}")

p3 = os.path.join(tpos.OUT, "anomaly_run.json")
with open(p3, "w") as fh:
    json.dump({"source_as_of_utc": fresh["datasource_updated_at_utc"],
               "retrieved_at_utc": fresh["retrieved_at_utc"], **res}, fh, indent=2)
print(f"  wrote {os.path.basename(p3)}")
