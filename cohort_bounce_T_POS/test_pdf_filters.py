"""
The crosstab ignores vf_ filters. Does the PDF path honour them?

We already know PDF respects vf_Bounce Flag. The question that matters for
filter-sliced trend lines is whether it respects a DIMENSION filter. Test with
cohort values that are known-valid, so a null result can't be blamed on a bad
value.
"""
import os
import re
import urllib.parse

import pymupdf

import tpos

COHORT_RE = re.compile(r"^(0[1-9]|1[0-2])-20\d\d$")
W = 78


def fetch_pdf(s, params, tag):
    os.makedirs(tpos.DATA, exist_ok=True)
    q = {"type": "A3", "orientation": "landscape", "maxAge": "1", **params}
    url = f"{s.base}/views/{tpos.VIEW_ID}/pdf?" + urllib.parse.urlencode(q)
    st, b, _ = tpos._http("GET", url, s.token)
    if st != 200:
        return None, st, 0
    p = os.path.join(tpos.DATA, f"pdf_{tag}.pdf")
    with open(p, "wb") as fh:
        fh.write(b)
    return p, st, len(b)


def summarise(path):
    """Which matrices are present, and how many distinct cohort rows."""
    page = pymupdf.open(path)[0]
    words = page.get_text("words")
    titles = []
    for b in page.get_text("blocks"):
        m = re.match(r"^Cohort Wise Bounce (T\S*) POS$", b[4].strip())
        if m:
            titles.append(m.group(1))
    cohorts = sorted({w[4] for w in words if COHORT_RE.match(w[4])},
                     key=tpos.ckey)
    flag = None
    bf = next((w[1] for w in words if w[4] == "Flag"), None)
    if bf is not None:
        c = [w for w in words if bf + 5 < w[1] < bf + 40 and w[0] < 400]
        if c:
            flag = sorted(c, key=lambda w: w[1])[0][4]
    return titles, cohorts, flag


with tpos.Session() as s:
    print("=" * W)
    print("DOES THE PDF PATH HONOUR vf_ FILTERS?")
    print("=" * W)
    cases = [
        ("no filters", {}),
        ("vf_Cohort=10-2026", {"vf_Cohort": "10-2026"}),
        ("vf_Cohort=09-2026,10-2026", {"vf_Cohort": "09-2026,10-2026"}),
        ("vf_Bounce Flag=T+24", {"vf_Bounce Flag": "T+24"}),
        ("vf_Select View=Count", {"vf_Select View": "Count"}),
    ]
    print(f"  {'case':<30}{'bytes':>8}{'matrices':>16}{'cohort rows':>13}")
    print("  " + "-" * 70)
    base_cohorts = None
    for label, params in cases:
        tag = re.sub(r"[^A-Za-z0-9]+", "_", label)
        p, st, n = fetch_pdf(s, params, tag)
        if not p:
            print(f"  {label:<30}  HTTP {st}")
            continue
        titles, cohorts, flag = summarise(p)
        if base_cohorts is None:
            base_cohorts = cohorts
        print(f"  {label:<30}{n:>8}{'+'.join(titles):>16}{len(cohorts):>13}")
    print("  " + "-" * 70)

    print("\n  detail — cohort rows actually rendered per case:")
    for label, params in cases:
        tag = re.sub(r"[^A-Za-z0-9]+", "_", label)
        p = os.path.join(tpos.DATA, f"pdf_{tag}.pdf")
        if not os.path.exists(p):
            continue
        titles, cohorts, flag = summarise(p)
        shown = ",".join(cohorts[:4]) + (" ..." if len(cohorts) > 4 else "")
        print(f"    {label:<30} flag={str(flag):<8} [{shown}]")

    print("\n  READING: if 'vf_Cohort=10-2026' still renders 19 cohort rows,")
    print("  dimension filters are ignored on the PDF path too, and the only")
    print("  state you can change remotely is Bounce Flag.")
