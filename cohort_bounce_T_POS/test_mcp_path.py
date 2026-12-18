"""
Does the MCP server's own filter mechanism work?

The bundle shows MCP's get-view-data is a thin wrapper:
    viewFilters: record(string, string)  ->  vf_<name>=<value>
    GET /sites/{site}/views/{viewId}/data

So MCP issues exactly the request we already tested. Confirm that, and also
test /allData, a second endpoint the bundle uses that we had not tried.
"""
import urllib.parse

import tpos

W = 78
EP = ["data", "allData"]
CASES = [
    ("no filters", {}),
    ("vf_Cohort=10-2026", {"vf_Cohort": "10-2026"}),
    ("vf_Bounce Flag=T+24", {"vf_Bounce Flag": "T+24"}),
    ("vf_Partner Name=Samsung Mobility", {"vf_Partner Name": "Samsung Mobility"}),
]

# the dashboard, and a plain worksheet in the same workbook for contrast
TARGETS = [
    ("DASHBOARD  Cohort Wise Bounce", tpos.VIEW_ID),
    ("WORKSHEET  Lead Source Wise POS", "5b2107bf-18d4-4379-bccd-57c299467544"),
]

with tpos.Session() as s:
    for tname, vid in TARGETS:
        print("=" * W)
        print(tname)
        print("=" * W)
        for ep in EP:
            print(f"\n  endpoint /{ep}")
            print(f"    {'case':<36}{'HTTP':>6}{'bytes':>9}{'lines':>7}")
            print("    " + "-" * 60)
            seen = {}
            for label, filt in CASES:
                q = urllib.parse.urlencode({**filt, "maxAge": "1"})
                st, b, h = tpos._http(
                    "GET", f"{s.base}/views/{vid}/{ep}?{q}", s.token)
                txt = b.decode("utf-8-sig", errors="replace")
                lines = len(txt.splitlines())
                print(f"    {label:<36}{st:>6}{len(b):>9}{lines:>7}")
                if st == 200:
                    seen[label] = txt[:4000]
            if len(seen) > 1:
                base = seen.get("no filters")
                same = [k for k, v in seen.items()
                        if k != "no filters" and v == base]
                print("    " + "-" * 60)
                print(f"    identical to unfiltered: {len(same)}/{len(seen) - 1}"
                      f"  -> filters {'IGNORED' if len(same) == len(seen) - 1 else 'HAVE EFFECT'}")

    # show what allData actually returns on the worksheet, if anything new
    print("\n" + "=" * W)
    print("SAMPLE: /allData on the plain worksheet")
    print("=" * W)
    st, b, h = tpos._http(
        "GET", f"{s.base}/views/5b2107bf-18d4-4379-bccd-57c299467544/allData?maxAge=1",
        s.token)
    print(f"  HTTP {st}  {len(b)} bytes  {h.get('Content-Type','')}")
    if st == 200 and len(b) > 10:
        for ln in b.decode("utf-8-sig", errors="replace").splitlines()[:5]:
            print(f"    {ln[:200]}")
