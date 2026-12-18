"""
Probe the BRD's actual target view to find out WHAT KIND OF DATA is retrievable.
Read-only. Tests: view metadata, summary CSV data, crosstab, image, and the
sibling sheets in the same workbook (the T / T+1 / T+24 matrices).
"""
import json
import os
import ssl
import sys
import urllib.error
import urllib.request

SERVER = "https://reports.dmifinance.in"
SITE = "dmi"
API = "3.30"
VIEW_ID = "5189a1d3-b8ce-4b91-8abb-b114a711b2b7"   # Cohort Wise Bounce
WB_ID = "90e43e85-2281-4f43-8c0f-e9d8ffec5375"     # 01.A. Bounce Summary
OUT = "out"
os.makedirs(OUT, exist_ok=True)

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


def raw(method, path, token=None, accept="*/*"):
    req = urllib.request.Request(
        f"{SERVER}/api/{API}{path}",
        headers={"Accept": accept, **({"X-Tableau-Auth": token} if token else {})},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers.get("Content-Type", "")
    except Exception as e:
        return 0, str(e).encode(), ""


def js(method, path, token=None, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(
        f"{SERVER}/api/{API}{path}", data=data,
        headers={"Accept": "application/json", "Content-Type": "application/json",
                 **({"X-Tableau-Auth": token} if token else {})},
        method=method)
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        b = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(b)
        except Exception:
            return e.code, {"raw": b[:500]}


st, resp = js("POST", "/auth/signin", body={"credentials": {
    "personalAccessTokenName": pat_name,
    "personalAccessTokenSecret": pat_secret,
    "site": {"contentUrl": SITE}}})
if st != 200:
    sys.exit(f"signin failed {st}: {resp}")
tok = resp["credentials"]["token"]
site_id = resp["credentials"]["site"]["id"]
print("authenticated as Viewer (shashank.roy)\n")

W = 72
# ---------------------------------------------------------------- view metadata
print("=" * W); print("A.  VIEW METADATA  (get-view)"); print("=" * W)
st, r = js("GET", f"/sites/{site_id}/views/{VIEW_ID}", tok)
if st == 200:
    v = r.get("view", {})
    print(f"  name       : {v.get('name')}")
    print(f"  contentUrl : {v.get('contentUrl')}")
    print(f"  workbook   : {v.get('workbook', {}).get('id')}")
    print(f"  project    : {v.get('project', {}).get('name')}")
    print(f"  createdAt  : {v.get('createdAt')}")
    print(f"  updatedAt  : {v.get('updatedAt')}")
    print(f"  viewUrlName: {v.get('viewUrlName')}")
else:
    print(f"  HTTP {st}: {str(r)[:300]}")

# ------------------------------------------------- sibling sheets in workbook
print("\n" + "=" * W); print("B.  ALL SHEETS IN WORKBOOK 01_A_BounceSummary"); print("=" * W)
st, r = js("GET", f"/sites/{site_id}/workbooks/{WB_ID}/views?pageSize=200", tok)
sheets = r.get("views", {}).get("view", []) if st == 200 else []
if isinstance(sheets, dict):
    sheets = [sheets]
print(f"  {len(sheets)} sheets visible")
for s in sheets:
    print(f"    - {s.get('name'):<45} {s.get('id')}")

# ------------------------------------------------------------- summary CSV data
print("\n" + "=" * W); print("C.  STRUCTURED CELL DATA  (get-view-data -> CSV)"); print("=" * W)
st, body, ctype = raw("GET", f"/sites/{site_id}/views/{VIEW_ID}/data", tok, "text/csv")
print(f"  HTTP {st}   content-type={ctype}   bytes={len(body)}")
if st == 200:
    path = f"{OUT}/cohort_wise_bounce_data.csv"
    with open(path, "wb") as fh:
        fh.write(body)
    text = body.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    print(f"  SAVED -> {path}   ({len(lines)} lines)")
    print("\n  --- header ---")
    print("  " + (lines[0][:400] if lines else "(empty)"))
    print("\n  --- first 12 data rows ---")
    for ln in lines[1:13]:
        print("  " + ln[:400])
else:
    print(f"  DENIED/ERROR: {body.decode(errors='replace')[:400]}")

# ------------------------------------------------------------------- crosstab
print("\n" + "=" * W); print("D.  CROSSTAB EXPORT  (preserves the matrix layout)"); print("=" * W)
st, body, ctype = raw(
    "GET", f"/sites/{site_id}/views/{VIEW_ID}/crosstab/excel", tok,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
print(f"  HTTP {st}   content-type={ctype}   bytes={len(body)}")
if st == 200:
    path = f"{OUT}/cohort_wise_bounce_crosstab.xlsx"
    with open(path, "wb") as fh:
        fh.write(body)
    print(f"  SAVED -> {path}")
else:
    print(f"  DENIED/ERROR: {body.decode(errors='replace')[:300]}")

# ---------------------------------------------------------------------- image
print("\n" + "=" * W); print("E.  RENDERED IMAGE  (get-view-image)"); print("=" * W)
st, body, ctype = raw("GET", f"/sites/{site_id}/views/{VIEW_ID}/image?resolution=high",
                      tok, "image/png")
print(f"  HTTP {st}   content-type={ctype}   bytes={len(body)}")
if st == 200:
    path = f"{OUT}/cohort_wise_bounce.png"
    with open(path, "wb") as fh:
        fh.write(body)
    print(f"  SAVED -> {path}")
else:
    print(f"  DENIED/ERROR: {body.decode(errors='replace')[:300]}")

js("POST", "/auth/signout", tok)
print("\nsigned out.")
