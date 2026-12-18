"""
Definitive audit: which of the dashboard's 21 filters reach the cohort matrix?

The decisive probe is a value that cannot match anything. If a filter is wired
to the matrix worksheet, an unmatchable value empties it. If the parameter is
dropped, the matrix comes back untouched.

    vf_Zone=ZZZ_NOPE          ->   0 rows   LIVE
    vf_Cohort=ZZZ_NOPE        -> 210 rows   DROPPED

Two things make the weaker tests useless here, both of which produced a wrong
answer earlier in this project:

  * Row counts alone. A Zone filter re-cuts the VALUES of a 19x20 grid and
    leaves its shape alone, so 210 rows before and after proves nothing.
  * A value the saved view already has. The view is saved as Partner =
    Samsung Mobility, so filtering to it is a no-op.

md5 is also avoided: two renders of the same slice can serialise rows in a
different order, so the hash moves while the data does not. Outstanding POS
and a sample of cells are compared instead.

Read-only: GETs only.

Usage:  ../.venv/bin/python -u filter_audit.py
"""
from __future__ import annotations

import csv
import io
import urllib.parse

import tpos

SHEET = "Cohortwise POS T"
SENTINEL = "ZZZ_NOPE"
PROBE_CELLS = [("04-2025", 1), ("01-2026", 1), ("02-2026", 5)]

# Every filter on the dashboard's shelf, in the order it appears on screen.
SHELF = [
    "Select View", "Cohort", "Partner Name", "Record Type", "Program Type",
    "Sourcing Program", "Product Type", "DPD Bucket", "State", "Loan Tenor",
    "Bureau Score Band", "Loan Category", "NACH Status", "Restructure Flag",
    "MOB Band", "Zone", "Employment Type", "Bureau Profile",
    "Customer Segment", "CPV Flag", "DP Band",
]

# Not on the shelf, but probed earlier in this project; kept so the record is
# complete and nobody re-tests them hoping for a different answer.
EXTRA = ["Bounce Flag", "MOB", "Region", "Lead Source"]


def snapshot(session, filters: dict) -> dict:
    params = {"maxAge": "1"}
    for key, value in filters.items():
        params[f"vf_{key}"] = value
    url = (f"{session.base}/views/{tpos.VIEW_ID}/allData?"
           + urllib.parse.urlencode(params))
    status, body, _ = tpos._http("GET", url, session.token)
    if status != 200:
        return {"http": status, "rows": -1, "pos": -1, "cells": {}}
    parts = tpos._split_multipart(body)
    text = parts.get(SHEET, "")
    rows = max(0, len([l for l in text.splitlines() if l.strip()]) - 1)
    pos, cells = 0.0, {}
    if rows:
        try:
            parsed = tpos.parse_alldata(parts, SHEET)
            pos = sum(r["base_m"] or 0 for r in parsed.values())
            for key in PROBE_CELLS:
                rec = parsed.get(key)
                cells[key] = rec["bounce_pct_display"] if rec else None
        except Exception:                                     # noqa: BLE001
            pass
    return {"http": status, "rows": rows, "pos": round(pos), "cells": cells}


def classify(base: dict, got: dict) -> str:
    if got["http"] != 200:
        return f"HTTP {got['http']}"
    if got["rows"] == 0:
        return "LIVE"                      # unmatchable value emptied it
    same = (got["rows"] == base["rows"]
            and got["pos"] == base["pos"]
            and got["cells"] == base["cells"])
    return "DROPPED" if same else "LIVE"


def harvest(session) -> dict[str, list[str]]:
    """Real member values for the filters, from sibling views in the workbook."""
    views = {
        "a3c04cdd-eed8-45e0-84fc-c7f1da84034e": ["Partner Name"],
        "5b2107bf-18d4-4379-bccd-57c299467544": ["Lead Source"],
        "5b9bd973-f47c-4051-a221-599639a46b45": ["Zone Modified"],
        "7c901251-52e9-49e6-ae79-bdb2d62e339d": ["DPD Bucket"],
        "39c3fd71-15c2-43f6-b4ba-390abb44be24": ["Lead Source X-Sell"],
    }
    found: dict[str, set[str]] = {}
    for view_id, columns in views.items():
        url = f"{session.base}/views/{view_id}/allData?maxAge=1"
        status, body, _ = tpos._http("GET", url, session.token)
        if status != 200:
            continue
        for text in tpos._split_multipart(body).values():
            if not text.strip():
                continue
            rows = list(csv.DictReader(io.StringIO(text)))
            if not rows:
                continue
            for want in columns:
                col = next((c for c in rows[0]
                            if c and c.strip() == want), None)
                if col is None:
                    continue
                for row in rows:
                    val = (row.get(col) or "").strip()
                    if val and val not in ("All", "*"):
                        found.setdefault(want, set()).add(val)
    return {k: sorted(v) for k, v in found.items()}


def main() -> int:
    with tpos.Session() as s:
        base = snapshot(s, {})
        print(f"BASELINE  rows={base['rows']}  POS={base['pos']:,}M  "
              f"cells={base['cells']}\n")

        print("=" * 74)
        print("PASS 1  unmatchable value per filter. Empty matrix = wired up.")
        print("=" * 74)
        print(f"  {'filter':24}{'rows':>6}{'POS (M)':>12}   verdict")
        print("  " + "-" * 60)
        verdicts: dict[str, str] = {}
        for name in SHELF + EXTRA:
            got = snapshot(s, {name: SENTINEL})
            verdict = classify(base, got)
            verdicts[name] = verdict
            tag = "" if name in SHELF else "  (not on the shelf)"
            print(f"  {name:24}{got['rows']:>6}{got['pos']:>12,}   "
                  f"{verdict}{tag}")

        live = [n for n, v in verdicts.items() if v == "LIVE"]
        print(f"\n  LIVE: {len(live)} -> {live}")

        print("\n" + "=" * 74)
        print("PASS 2  'Select View' with its real radio labels")
        print("  This is the control that picks POS / Sanction Amount / Count,")
        print("  so if it works the other two measure families populate.")
        print("=" * 74)
        for value in ("POS", "Sanction Amount", "Count", "SA"):
            got = snapshot(s, {"Select View": value})
            print(f"  Select View={value:18} rows={got['rows']:>4} "
                  f"POS={got['pos']:>12,}  {classify(base, got)}")

        print("\n" + "=" * 74)
        print("PASS 3  real member values for the filters that came back LIVE")
        print("=" * 74)
        members = harvest(s)
        plan: list[tuple[str, str]] = []
        for name in live:
            source = {"Zone": "Zone Modified",
                      "Partner Name": "Partner Name",
                      "Lead Source": "Lead Source",
                      "DPD Bucket": "DPD Bucket"}.get(name)
            values = members.get(source, []) if source else []
            if name == "MOB Band":
                values = ["1-3", "4-6", "7-9", "10-12"]
            for value in values[:4]:
                plan.append((name, value))
        if not plan:
            print("  no member lists available for the live filters")
        for name, value in plan:
            got = snapshot(s, {name: value})
            print(f"  {name} = {value:24} rows={got['rows']:>4} "
                  f"POS={got['pos']:>12,}  {classify(base, got)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
