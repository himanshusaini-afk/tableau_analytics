"""
Rigorous test: do vf_ filters actually change the crosstab DATA?

Earlier I compared raw row counts and MD5s. Both are unreliable (the xlsx
embeds a timestamp, so MD5 changes on every call regardless). This compares
PARSED CONTENT: distinct cohorts, cell count, and specific cell values.
"""
import tpos

W = 78


def fingerprint(cells):
    cos = tpos.cohorts_in(cells)
    probe = {k: cells[k]["bounce_pct_display"]
             for k in (("09-2026", 1), ("10-2026", 1), ("04-2026", 1))
             if k in cells}
    return {"cells": len(cells), "cohorts": len(cos),
            "range": f"{cos[0]}..{cos[-1]}" if cos else "-", "probe": probe}


with tpos.Session() as s:
    fresh = s.freshness()
    print("=" * W)
    print("SOURCE FRESHNESS (UTC)")
    print("=" * W)
    for k, v in fresh.items():
        print(f"  {k:<28}: {v}")

    cases = [
        ("baseline (no filters)", {}),
        ("vf_Cohort=10-2026", {"vf_Cohort": "10-2026"}),
        ("vf_Partner Name=Samsung Mobility", {"vf_Partner Name": "Samsung Mobility"}),
        ("vf_MOB Band=1", {"vf_MOB Band": "1"}),
        ("vf_NACH Status=Active", {"vf_NACH Status": "Active"}),
        ("vf_Select View=Count", {"vf_Select View": "Count"}),
        ("vf_Bounce Flag=T+24", {"vf_Bounce Flag": "T+24"}),
    ]

    print("\n" + "=" * W)
    print("DOES THE CROSSTAB RESPECT vf_ FILTERS?  (parsed-content comparison)")
    print("=" * W)
    print(f"  {'case':<34}{'cells':>6}{'cohorts':>8}{'range':>18}")
    print("  " + "-" * 70)

    results = {}
    for label, filt in cases:
        try:
            path = s.fetch_crosstab(filt, tag="probe")
            fp = fingerprint(tpos.parse_crosstab(path))
            results[label] = fp
            print(f"  {label:<34}{fp['cells']:>6}{fp['cohorts']:>8}"
                  f"{fp['range']:>18}")
        except Exception as e:                                # noqa: BLE001
            print(f"  {label:<34}  ERROR {str(e)[:90]}")

    print("  " + "-" * 70)
    base = results.get("baseline (no filters)")
    if base:
        print("\n  probe cell values per case (MOB 1):")
        print(f"  {'case':<34}{'09-2026':>10}{'10-2026':>10}{'04-2026':>10}")
        print("  " + "-" * 70)
        for label in results:
            p = results[label]["probe"]
            print(f"  {label:<34}{p.get(('09-2026',1),'-'):>10}"
                  f"{p.get(('10-2026',1),'-'):>10}"
                  f"{p.get(('04-2026',1),'-'):>10}")
        print("  " + "-" * 70)
        identical = [l for l, r in results.items()
                     if l != "baseline (no filters)"
                     and r["cells"] == base["cells"]
                     and r["probe"] == base["probe"]]
        print(f"\n  cases identical to baseline: {len(identical)} of "
              f"{len(results) - 1}")
        for l in identical:
            print(f"    = {l}")
        if len(identical) == len(results) - 1:
            print("\n  CONCLUSION: the crosstab endpoint IGNORES every vf_ filter.")
            print("  It always returns the SAVED view state (Samsung Mobility,")
            print("  POS, flag T). Filter-sliced trend lines are NOT available")
            print("  through this endpoint - no error is raised, the filter is")
            print("  silently dropped.")
