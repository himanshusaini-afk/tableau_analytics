"""
Same vertical MOB trend line, via the /allData path instead of the xlsx
crosstab. Shorter, cleaner, and identical numbers — a cross-check of both
extraction routes against each other.
"""
import tpos

W = 84
MOB = 1

with tpos.Session() as s:
    fresh = s.freshness()
    sheets = tpos.fetch_alldata(s)
    xlsx = s.fetch_crosstab(tag="crosscheck")

print("=" * W)
print("A.  WHAT /allData RETURNED")
print("=" * W)
print(f"  source as-of : {fresh['datasource_updated_at_utc']} (UTC)")
for name, csv_txt in sheets.items():
    n = len(csv_txt.splitlines())
    print(f"    {name:<26}{n:>6} lines"
          f"{'   <-- target' if name.strip() == 'Cohortwise POS T' else ''}")

cells_new = tpos.parse_alldata(sheets, "Cohortwise POS T")
cells_old = tpos.parse_crosstab(xlsx)

print("\n" + "=" * W)
print("B.  CROSS-CHECK — /allData vs xlsx crosstab")
print("=" * W)
print(f"  /allData cells : {len(cells_new)}")
print(f"  crosstab cells : {len(cells_old)}")
keys = sorted(set(cells_new) | set(cells_old), key=lambda k: (tpos.ckey(k[0]), k[1]))
diff = [k for k in keys
        if cells_new.get(k, {}).get("bounce_pct_display")
        != cells_old.get(k, {}).get("bounce_pct_display")]
print(f"  cells differing: {len(diff)}")
for k in diff[:8]:
    print(f"    {k}: allData={cells_new.get(k, {}).get('bounce_pct_display')!r} "
          f"crosstab={cells_old.get(k, {}).get('bounce_pct_display')!r}")
if not diff:
    print("  => both routes agree on every cell.")

print("\n" + "=" * W)
print(f"C.  VERTICAL TREND LINE — MOB {MOB}  (from /allData)")
print("=" * W)
series = tpos.mob_series(cells_new, MOB)
print(f"  {'#':>3}  {'cohort':<9}{'bounce %':>10}{'bounced':>12}{'base':>14}")
print("  " + "-" * 60)
for i, r in enumerate(series, start=1):
    print(f"  {i:>3}  {r['cohort']:<9}{r['bounce_pct_display']:>10}"
          f"{(r['bounced_m'] or 0):>11,.1f}M{(r['base_m'] or 0):>13,.1f}M")
d = tpos.describe_series(cells_new, MOB)
print("  " + "-" * 60)
print(f"  n={d['n']}  mean={d['mean']:.2f}%  sd={d['stdev']:.2f}  "
      f"latest {d['latest_cohort']}={d['latest']:.2f}%")

# the T+ matrix comes free in the same call
print("\n" + "=" * W)
print("D.  THE T+ MATRIX, SAME SINGLE CALL (no extra request, no filter)")
print("=" * W)
try:
    tplus = tpos.parse_alldata(sheets, "Cohortwise POS T+")
    print(f"  Cohortwise POS T+ : {len(tplus)} cells")
    print(f"\n  {'cohort':<9}{'T POS':>9}{'T+ POS':>9}{'spread':>10}")
    print("  " + "-" * 40)
    for co in ("08-2026", "09-2026", "10-2026"):
        a = cells_new.get((co, 1), {}).get("bounce_pct")
        b = tplus.get((co, 1), {}).get("bounce_pct")
        if a is not None and b is not None:
            print(f"  {co:<9}{a:>8.2f}%{b:>8.2f}%{a - b:>9.2f}pp")
except Exception as e:                                        # noqa: BLE001
    print(f"  {e}")
