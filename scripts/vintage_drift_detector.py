"""
BRD v1.2 BR-03: the REQUIRED same-MOB vintage-drift detector, run
deterministically on the real T POS matrix already extracted from Tableau.

Two parts:
  1. Acceptance Test 2 (page 7) against the synthetic rule on page 5.
  2. The same rule applied to live data, with BR-07 coverage reporting.

THRESHOLDS BELOW ARE NOT RISK-APPROVED. BRD page 4 requires risk and BI to sign
off the historical window, benchmark method, seasonal treatment, support floors,
expected range, materiality, direction and severity bands. Everything here is
labelled as a rehearsal.
"""
import statistics

import openpyxl

# ----------------------------------------------------------------- rule config
RULE_VERSION = "rehearsal-0.1-UNAPPROVED"
MIN_HISTORY_COHORTS = 5      # "distinct historical cohorts"
MATERIALITY_PP = 2.0         # page 5 example floor
RANGE_SIGMA = 2.0            # expected range = benchmark +/- 2 sd  (placeholder)
MIN_TARGET_EXPOSURE_M = 500  # "sufficient target exposure", in source M units

W = 82


def evaluate(observed, benchmark, lo, hi, floor, support_ok):
    """BRD page 4 rule contract. Returns (is_finding, reason)."""
    if not support_ok:
        return False, "not assessed: insufficient support"
    outside = observed < lo or observed > hi          # strictly outside
    deviation = observed - benchmark
    material = abs(deviation) >= floor
    if outside and material:
        direction = "above" if deviation > 0 else "below"
        return True, f"breach {direction} range, deviation {deviation:+.2f}pp"
    if outside and not material:
        return False, f"outside range but deviation {deviation:+.2f}pp < {floor}pp floor"
    if not outside and material:
        return False, f"within range despite {deviation:+.2f}pp deviation"
    return False, f"within range, deviation {deviation:+.2f}pp"


# ============================================================ 1. ACCEPTANCE TEST
print("=" * W)
print("1.  ACCEPTANCE TEST 2 (BRD page 7) — synthetic rule from page 5")
print("=" * W)
print("    baseline 10.0% | expected range 9.0-11.0% | materiality floor 2.0pp")
print("    BRD pass condition: ONLY 13.0% qualifies.\n")
print(f"    {'observed':>9}  {'flags?':>7}  reason")
print("    " + "-" * 68)
expected_only = 13.0
all_ok = True
for obs in (13.0, 10.5, 11.0, 11.5):
    flagged, why = evaluate(obs, 10.0, 9.0, 11.0, 2.0, support_ok=True)
    should = obs == expected_only
    ok = flagged == should
    all_ok &= ok
    print(f"    {obs:>8.1f}%  {('YES' if flagged else 'no'):>7}  {why}")
print("    " + "-" * 68)
print(f"    Test 2 result: {'PASS' if all_ok else 'FAIL'} "
      f"(11.0% is the range endpoint, so not strictly outside; "
      f"11.5% is outside but sub-material)")

# ============================================================ 2. LIVE DATA RUN
print("\n" + "=" * W)
print("2.  SAME RULE ON LIVE TABLEAU DATA  —  T POS, Samsung Mobility")
print("=" * W)

# --- reparse the crosstab (same layout logic as parse_and_verify.py) ---------
ws = openpyxl.load_workbook("out/crosstab_Cohortwise_POS_T.xlsx",
                            data_only=True)["Sheet 1"]
rows = list(ws.iter_rows(values_only=True))
MOB_BASE = 8


def c(row, i):
    return row[i] if i < len(row) else None


cohort = orig = None
cells = {}
for r in rows[2:]:
    if c(r, 0) and str(c(r, 0)).strip():
        cohort = str(c(r, 0)).strip()
        orig = c(r, 4)
    pct = c(r, 5)
    mob = None
    for n in range(1, 19):
        if c(r, MOB_BASE - 1 + n) not in (None, ""):
            mob = n
            break
    if pct not in (None, "") and mob:
        cells[(cohort, mob)] = {
            "pct": float(str(pct).strip().rstrip("%")),
            "orig_m": float(str(orig).replace(",", "").rstrip("M")) if orig else None,
        }


def cohort_key(s):
    mm, yy = s.split("-")
    return (int(yy), int(mm))


cohorts = sorted({k[0] for k in cells}, key=cohort_key)

# --- run the detector for every cohort at MOB 1, newest last ----------------
TARGET_MOB = 1
print(f"  check: vintage drift | MOB {TARGET_MOB} | flag T | mode POS")
print(f"  rule version: {RULE_VERSION}")
print(f"  history requirement: >= {MIN_HISTORY_COHORTS} earlier cohorts, "
      f"exposure >= {MIN_TARGET_EXPOSURE_M}M, floor {MATERIALITY_PP}pp\n")

print(f"  {'target':<9}{'obs':>7}{'bench':>8}{'range':>16}{'dev':>8}"
      f"{'hist':>5}  outcome")
print("  " + "-" * 78)

planned = assessed = findings = 0
finding_rows = []
for tgt in cohorts:
    rec = cells.get((tgt, TARGET_MOB))
    if not rec:
        continue
    planned += 1
    # "earlier eligible vintages known by cutoff, never the target or later"
    hist = [cells[(c0, TARGET_MOB)]["pct"] for c0 in cohorts
            if cohort_key(c0) < cohort_key(tgt) and (c0, TARGET_MOB) in cells]
    exposure_ok = (rec["orig_m"] or 0) >= MIN_TARGET_EXPOSURE_M
    support_ok = len(hist) >= MIN_HISTORY_COHORTS and exposure_ok
    if not support_ok:
        why = ("insufficient history" if len(hist) < MIN_HISTORY_COHORTS
               else "insufficient exposure")
        print(f"  {tgt:<9}{rec['pct']:>6.2f}%{'-':>8}{'-':>16}{'-':>8}"
              f"{len(hist):>5}  not assessed: {why}")
        continue
    assessed += 1
    bench = statistics.mean(hist)
    sd = statistics.pstdev(hist) if len(hist) > 1 else 0.0
    lo, hi = bench - RANGE_SIGMA * sd, bench + RANGE_SIGMA * sd
    flagged, why = evaluate(rec["pct"], bench, lo, hi, MATERIALITY_PP, True)
    if flagged:
        findings += 1
        finding_rows.append((tgt, rec, bench, lo, hi, why))
    print(f"  {tgt:<9}{rec['pct']:>6.2f}%{bench:>7.2f}%"
          f"{f'{lo:.2f}-{hi:.2f}%':>16}{rec['pct'] - bench:>+7.2f}p"
          f"{len(hist):>5}  {'FINDING' if flagged else 'no finding'}")

print("  " + "-" * 78)

# ----------------------------------------------------- BR-07 coverage framing
print(f"\n  BR-07 coverage for this run:")
print(f"    scope           : Samsung Mobility / T POS / MOB {TARGET_MOB} / "
      f"cohorts {cohorts[0]}..{cohorts[-1]}")
print(f"    planned slices  : {planned}")
print(f"    assessed slices  : {assessed}")
print(f"    not assessed    : {planned - assessed} (listed above with reasons)")
print(f"    findings        : {findings}")
if assessed < planned:
    print(f"\n    => A 'no qualifying anomaly' conclusion is NOT permitted for the")
    print(f"       full scope: {planned - assessed} planned slices were not assessed.")
    print(f"       BR-07 allows it only for a named, nonempty, FULLY assessed scope.")

# ------------------------------------------------- the October question itself
print("\n" + "=" * W)
print("3.  WHAT THIS SAYS ABOUT THE BRD's OCTOBER EXAMPLE")
print("=" * W)
oct_rec = cells.get(("10-2026", 1))
hist = [cells[(c0, 1)]["pct"] for c0 in cohorts
        if cohort_key(c0) < cohort_key("10-2026") and (c0, 1) in cells]
bench = statistics.mean(hist)
sd = statistics.pstdev(hist)
lo, hi = bench - 2 * sd, bench + 2 * sd
flagged, why = evaluate(oct_rec["pct"], bench, lo, hi, MATERIALITY_PP, True)
print(f"  Oct-2026 MOB 1 observed : {oct_rec['pct']:.2f}%")
print(f"  benchmark (18 earlier cohorts, mean): {bench:.2f}%")
print(f"  expected range (+/-2sd) : {lo:.2f}% to {hi:.2f}%")
print(f"  deviation               : {oct_rec['pct'] - bench:+.2f} pp")
print(f"  materiality floor       : {MATERIALITY_PP} pp")
print(f"  outcome                 : {'FINDING' if flagged else 'NO FINDING'}  ({why})")
print()
print("  v1.0 led with '+2.00 pp vs September' as the headline. Under v1.2's")
print("  vintage rule that single-cohort step is only descriptive. Against its")
print("  own 18-cohort history at the same loan age, October is close to normal.")
print("  Same data, opposite conclusion - which is exactly why v1.2 replaced the")
print("  adjacent-cohort comparison with a benchmarked one.")
print()
print(f"  NOTE: thresholds are {RULE_VERSION}. Risk/BI sign-off on window,")
print("  benchmark method, seasonality, support floors and severity is still")
print("  required before any of this counts as a real assessment.")
