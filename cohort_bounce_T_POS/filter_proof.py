"""
Decisive test of whether vf_ filters reach 'Cohortwise POS T'.

Row counts cannot answer this. A filter on Partner or NACH Status changes the
VALUES in a cohort x MOB grid while leaving the grid the same shape, so
"210 rows either way" is not evidence of anything. This script therefore
compares the actual bounce percentages cell by cell.

Three things the earlier pass did not control for:

  1. CACHING. Every previous call used maxAge=1, so Tableau was allowed to
     serve a cached render. A cached response would look filter-insensitive
     even if filtering worked. Everything here uses maxAge=0.

  2. ABSURD VALUES. Asking for a value that cannot match anything is the
     cleanest possible probe. If the filter is applied, vf_Cohort=ZZZ-9999
     MUST empty the matrix. If the data comes back unchanged, the parameter
     was dropped. This distinguishes "applied but matched everything" from
     "ignored", which equal row counts cannot.

  3. FIELD NAME VALIDATION. Tableau rejects unknown field names with HTTP 400
     but silently drops unmatched VALUES for known fields. So a 200 tells us
     the field exists, and only a data change tells us the filter acted.

Read-only: GETs only.

Usage:  ../.venv/bin/python filter_proof.py
"""
from __future__ import annotations

import hashlib
import urllib.parse

import tpos

PLAIN_VIEW = "5b2107bf-18d4-4379-bccd-57c299467544"   # Lead Source Wise POS
PROBE_CELLS = [("04-2025", 1), ("01-2026", 1), ("02-2026", 5), ("10-2026", 1)]
W = 96


def fetch(session, view_id: str, filters: dict, sheet: str):
    """-> (http status, row count, md5, {cell: displayed pct})."""
    params = {"maxAge": "0"}            # defeat the render cache
    for key, value in filters.items():
        params[key if key.startswith("vf_") else f"vf_{key}"] = value
    url = (f"{session.base}/views/{view_id}/allData?"
           + urllib.parse.urlencode(params))
    status, body, _ = tpos._http("GET", url, session.token)
    if status != 200:
        return status, 0, "-", {}
    parts = tpos._split_multipart(body)
    text = parts.get(sheet, "")
    rows = max(0, len([l for l in text.splitlines() if l.strip()]) - 1)
    md5 = hashlib.md5(text.encode()).hexdigest()[:10]

    values = {}
    try:
        cells = tpos.parse_alldata(parts, sheet)
        for key in PROBE_CELLS:
            rec = cells.get(key)
            values[key] = rec["bounce_pct_display"] if rec else "(absent)"
    except Exception:                                         # noqa: BLE001
        pass
    return status, rows, md5, values


def main() -> int:
    with tpos.Session() as s:
        print("=" * W)
        print("A. Sanity check: do absurd values change a PLAIN worksheet?")
        print("   If filtering works at all for this token, it must show here.")
        print("=" * W)
        sheet = "Bounce T Partner Wise"
        for label, filters in (
            ("(no filter)", {}),
            ("vf_Partner Name=Samsung Mobility", {"Partner Name": "Samsung Mobility"}),
            ("vf_Partner Name=ZZZ_NO_SUCH_PARTNER", {"Partner Name": "ZZZ_NO_SUCH_PARTNER"}),
        ):
            st, rows, md5, _ = fetch(s, PLAIN_VIEW, filters, sheet)
            print(f"   {label:38} HTTP {st}  rows {rows:4}  md5 {md5}")

        print()
        print("=" * W)
        print("B. The dashboard matrix: same probes, plus real cell VALUES")
        print("   'applied' would mean the values move. 'dropped' means they")
        print("   are byte-identical no matter what is asked for.")
        print("=" * W)
        sheet = "Cohortwise POS T"
        base = fetch(s, tpos.VIEW_ID, {}, sheet)
        header = "   " + f"{'filter':40}{'HTTP':>5}{'rows':>6}{'md5':>12}   " \
                 + "  ".join(f"{c}/M{m}" for c, m in PROBE_CELLS)
        print(header)
        print("   " + "-" * (len(header) - 3))

        def show(label, result):
            st, rows, md5, vals = result
            cells = "  ".join(f"{vals.get(k, '-'):>12}" for k in PROBE_CELLS)
            same = "" if result[2] != base[2] else "   <- identical to baseline"
            print(f"   {label:40}{st:>5}{rows:>6}{md5:>12}   {cells}{same}")

        show("(no filter)  BASELINE", base)
        for label, filters in (
            ("vf_Cohort=01-2026", {"Cohort": "01-2026"}),
            ("vf_Cohort=ZZZ-9999  (cannot match)", {"Cohort": "ZZZ-9999"}),
            ("vf_Partner Name=ZZZ  (cannot match)", {"Partner Name": "ZZZ"}),
            ("vf_NACH Status=ZZZ  (cannot match)", {"NACH Status": "ZZZ"}),
            ("vf_Bounce Flag=T+", {"Bounce Flag": "T+"}),
            ("vf_Select View=SA", {"Select View": "SA"}),
            ("vf_Zone=ZZZ  (cannot match)", {"Zone": "ZZZ"}),
            ("vf_State=ZZZ  (cannot match)", {"State": "ZZZ"}),
        ):
            show(label, fetch(s, tpos.VIEW_ID, filters, sheet))

        print()
        print("=" * W)
        print("C. Which field names does the view even acknowledge?")
        print("   HTTP 400 = no such field. HTTP 200 = field exists, and the")
        print("   value was either honoured or silently dropped.")
        print("=" * W)
        for name in ("Cohort", "Partner Name", "NACH Status", "Bounce Flag",
                     "Select View", "MOB", "MOB Band", "Zone", "State",
                     "Region", "Sourcing Program", "Lead Source",
                     "DEFINITELY_NOT_A_FIELD"):
            st, rows, md5, _ = fetch(s, tpos.VIEW_ID, {name: "ZZZ"}, sheet)
            tag = ("rejected (no such field)" if st == 400
                   else "accepted" if st == 200 else f"HTTP {st}")
            moved = ("" if md5 == base[2] else "  AND THE DATA MOVED")
            print(f"   vf_{name:26} HTTP {st}  {tag}{moved}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
