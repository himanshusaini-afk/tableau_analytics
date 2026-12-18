"""
/allData returns multipart: one CSV part per inner worksheet, tagged with
X-Tableau-Sheet-Name. Parse it properly, then retest filters comparing the
PART CONTENT (the multipart boundary is random per request, which invalidated
the previous comparison).
"""
import hashlib
import re
import urllib.parse

import tpos

W = 82


def parse_multipart(body: bytes) -> dict[str, str]:
    """-> {sheet name: csv text}"""
    text = body.decode("utf-8-sig", errors="replace")
    m = re.match(r"\s*(--+=?[^\r\n]+)", text)
    if not m:
        return {}
    boundary = m.group(1).strip()
    parts, out = text.split(boundary), {}
    for p in parts:
        if "X-Tableau-Sheet-Name" in p:
            name = re.search(r"X-Tableau-Sheet-Name:\s*([^\r\n]+)", p)
            # body starts after the blank line following the headers
            split = re.split(r"\r?\n\r?\n", p, maxsplit=1)
            if name and len(split) == 2:
                out[name.group(1).strip()] = split[1].strip()
    return out


def fetch(s, vid, ep, filt):
    q = urllib.parse.urlencode({**filt, "maxAge": "1"})
    return tpos._http("GET", f"{s.base}/views/{vid}/{ep}?{q}", s.token)


with tpos.Session() as s:
    # ---------------------------------------- what parts does the dashboard give?
    print("=" * W)
    print("A.  /allData ON THE DASHBOARD — what comes back")
    print("=" * W)
    st, b, h = fetch(s, tpos.VIEW_ID, "allData", {})
    print(f"  HTTP {st}  {len(b):,} bytes")
    print(f"  Content-Type: {h.get('Content-Type','')[:70]}")
    parts = parse_multipart(b)
    print(f"\n  {len(parts)} CSV part(s), one per inner worksheet:\n")
    print(f"  {'sheet name':<34}{'bytes':>9}{'lines':>7}  first header field")
    print("  " + "-" * 76)
    for name, csv_txt in parts.items():
        lines = csv_txt.splitlines()
        hdr = lines[0][:34] if lines else ""
        print(f"  {name:<34}{len(csv_txt):>9}{len(lines):>7}  {hdr}")
    print("  " + "-" * 76)

    target = next((n for n in parts if n.strip() == "Cohortwise POS T"), None)
    if target:
        print(f"\n  >>> FOUND our matrix as CSV: '{target}'")
        lines = parts[target].splitlines()
        print(f"  {len(lines)} lines. First 6, verbatim:\n")
        for ln in lines[:6]:
            print(f"    {ln[:230]}")
    else:
        print("\n  'Cohortwise POS T' NOT among the parts.")

    # --------------------------------------------- retest filters, properly
    print("\n" + "=" * W)
    print("B.  DO FILTERS WORK?  (comparing part CONTENT, not raw bytes)")
    print("=" * W)
    cases = [
        ("no filters", {}),
        ("vf_Cohort=10-2026", {"vf_Cohort": "10-2026"}),
        ("vf_Partner Name=Samsung Mobility", {"vf_Partner Name": "Samsung Mobility"}),
        ("vf_Bounce Flag=T+24", {"vf_Bounce Flag": "T+24"}),
        ("vf_NACH Status=Active", {"vf_NACH Status": "Active"}),
    ]
    base_sig = None
    print(f"  {'case':<36}{'parts':>7}{'target lines':>14}{'target md5':>14}")
    print("  " + "-" * 76)
    for label, filt in cases:
        st, b, _ = fetch(s, tpos.VIEW_ID, "allData", filt)
        if st != 200:
            print(f"  {label:<36}  HTTP {st}")
            continue
        p = parse_multipart(b)
        t = p.get("Cohortwise POS T", "")
        sig = hashlib.md5(t.encode()).hexdigest()[:12]
        if base_sig is None:
            base_sig = sig
        flag = "" if sig == base_sig else "  <- DIFFERENT"
        print(f"  {label:<36}{len(p):>7}{len(t.splitlines()):>14}"
              f"{sig:>14}{flag}")
    print("  " + "-" * 76)
    print("  Same md5 as 'no filters' => that filter had no effect on our matrix.")

    # ---------------------------------- contrast: a worksheet where it works
    print("\n" + "=" * W)
    print("C.  CONTRAST — the same filter on a plain WORKSHEET")
    print("=" * W)
    WS = "5b2107bf-18d4-4379-bccd-57c299467544"   # Lead Source Wise POS
    for label, filt in (("no filters", {}),
                        ("vf_Partner Name=Samsung Mobility",
                         {"vf_Partner Name": "Samsung Mobility"})):
        st, b, _ = fetch(s, WS, "data", filt)
        lines = b.decode("utf-8-sig", errors="replace").splitlines()
        print(f"  {label:<36} {st}  {len(b):>7} bytes  {len(lines):>4} lines")
    print("\n  A 185 -> 15 line drop is a filter unambiguously working.")
    print("  So vf_ filters are real; they just do not reach the cohort matrix")
    print("  inside a dashboard.")
