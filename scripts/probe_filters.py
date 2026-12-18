"""
Can we drive report STATE (bounce flag, mode, partner) from the API, and can
the PDF export give us the second matrix that crosstab won't?
"""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request

import pymupdf

SERVER = "https://reports.dmifinance.in"
SITE = "dmi"
VIEW_ID = "5189a1d3-b8ce-4b91-8abb-b114a711b2b7"

pat_name = pat_secret = None
with open(".env") as fh:
    for line in fh:
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        if k.strip().lower() == "token name":
            pat_name = v.strip()
        elif k.strip().lower() == "secret":
            pat_secret = v.strip()

ctx = ssl.create_default_context()


def req(method, url, token=None, accept="*/*", body=None):
    hdrs = {"Accept": accept}
    if token:
        hdrs["X-Tableau-Auth"] = token
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=180, context=ctx) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)
    except Exception as e:
        return 0, str(e).encode(), {}


st, body, _ = req("POST", f"{SERVER}/api/3.30/auth/signin", accept="application/json",
                  body={"credentials": {
                      "personalAccessTokenName": pat_name,
                      "personalAccessTokenSecret": pat_secret,
                      "site": {"contentUrl": SITE}}})
cred = json.loads(body)["credentials"]
tok, site_id = cred["token"], cred["site"]["id"]
BASE = f"{SERVER}/api/3.30/sites/{site_id}/views/{VIEW_ID}"
W = 76

# --------------------------------------------- A. PDF text = both matrices?
print("=" * W)
print("A.  PDF EXPORT  —  does it carry BOTH matrices as real text?")
print("=" * W)
st, pdf, _ = req("GET", f"{BASE}/pdf?type=A3&orientation=landscape&maxAge=1", tok)
print(f"  HTTP {st}, {len(pdf)} bytes")
if st == 200:
    with open("out/cohort.pdf", "wb") as fh:
        fh.write(pdf)
    doc = pymupdf.open("out/cohort.pdf")
    print(f"  pages: {doc.page_count}")
    alltext = ""
    for p in doc:
        alltext += p.get_text("text")
    print(f"  extracted text chars: {len(alltext)}")
    for probe in ("Cohort Wise Bounce T POS", "Cohort Wise Bounce T+1 POS",
                  "12.83", "14.83", "11.29", "12.28", "Last Update", "Bounce Flag"):
        print(f"    {'FOUND   ' if probe in alltext else 'missing '} '{probe}'")
    # show the T+1 region if present
    i = alltext.find("T+1")
    if i > 0:
        print("\n  --- text around 'T+1' ---")
        print("  " + alltext[i - 120:i + 700].replace("\n", " | ")[:900])

# ------------------------------------- B. does vf_ change the report state?
print("\n" + "=" * W)
print("B.  FILTER / PARAMETER CONTROL via URL params")
print("=" * W)


def crosstab(params, label):
    qs = urllib.parse.urlencode({**params, "maxAge": "1",
                                 "sheetName": "Cohortwise POS T"})
    st, b, h = req("GET", f"{BASE}/crosstab/excel?{qs}", tok)
    import hashlib
    md5 = hashlib.md5(b).hexdigest()[:12] if st == 200 else "-"
    print(f"  {label:<46} HTTP {st:<4} {len(b):>7}b  md5={md5}")
    return st, b, md5


print("  baseline (no params):")
_, _, base_md5 = crosstab({}, "no params")

print("\n  changing the 'Select View' mode parameter:")
for mode in ("POS", "Sanction Amount", "Count"):
    crosstab({"vf_Select View": mode}, f"vf_Select View={mode}")
    crosstab({"Select View": mode}, f"Select View={mode} (param style)")

print("\n  changing the Bounce Flag:")
for flag in ("T", "T+1", "T+24"):
    crosstab({"vf_Bounce Flag": flag}, f"vf_Bounce Flag={flag}")

print("\n  changing Partner Name (a real dimension filter):")
for p in ("Samsung Mobility", "All"):
    crosstab({"vf_Partner Name": p}, f"vf_Partner Name={p}")

print("\n  narrowing Cohort (should shrink the result):")
crosstab({"vf_Cohort": "10-2026"}, "vf_Cohort=10-2026")

print(f"\n  baseline md5 was {base_md5}; identical md5 means the param had no effect.")

# ---------------------------------- C. image with filters (visual confirmation)
print("\n" + "=" * W)
print("C.  IMAGE EXPORT WITH A FILTER  (does the render change?)")
print("=" * W)
import hashlib
for label, params in (("unfiltered", {}),
                      ("vf_Bounce Flag=T+24", {"vf_Bounce Flag": "T+24"}),
                      ("vf_Select View=Count", {"vf_Select View": "Count"})):
    qs = urllib.parse.urlencode({**params, "resolution": "high", "maxAge": "1"})
    st, b, _ = req("GET", f"{BASE}/image?{qs}", tok)
    print(f"  {label:<28} HTTP {st}  {len(b):>8}b  md5={hashlib.md5(b).hexdigest()[:12]}")
    if st == 200:
        fn = "out/img_" + label.replace("=", "_").replace(" ", "").replace("+", "p") + ".png"
        with open(fn, "wb") as fh:
            fh.write(b)

req("POST", f"{SERVER}/api/3.30/auth/signout", tok)
print("\nsigned out.")
