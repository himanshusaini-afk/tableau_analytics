"""Isolate why the data/image export endpoints return 406."""
import json
import ssl
import urllib.error
import urllib.request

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


def req(method, url, token=None, accept="*/*", body=None, ctype="application/json"):
    hdrs = {"Accept": accept}
    if token:
        hdrs["X-Tableau-Auth"] = token
    if body:
        hdrs["Content-Type"] = ctype
    r = urllib.request.Request(
        url, data=json.dumps(body).encode() if body else None, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=60, context=ctx) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)
    except Exception as e:
        return 0, str(e).encode(), {}


st, body, _ = req("POST", f"{SERVER}/api/3.30/auth/signin",
                  accept="application/json",
                  body={"credentials": {
                      "personalAccessTokenName": pat_name,
                      "personalAccessTokenSecret": pat_secret,
                      "site": {"contentUrl": SITE}}})
cred = json.loads(body)["credentials"]
tok, site_id = cred["token"], cred["site"]["id"]
print(f"authenticated. site={site_id}\n")

print("=" * 78)
print("Endpoint x API-version matrix   (view = Cohort Wise Bounce)")
print("=" * 78)
print(f"{'api':<7}{'endpoint':<22}{'accept':<26}{'status':>7}  {'bytes':>7}  type")
print("-" * 78)

endpoints = ["/data", "/image", "/pdf", "/crosstab/excel"]
versions = ["3.30", "3.26", "3.21", "3.10", "3.4"]

specific = {"/data": "text/csv",
            "/image": "image/png",
            "/pdf": "application/pdf",
            "/crosstab/excel":
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}

interesting = []
for api in versions:
    for ep in endpoints:
        for accept in ("*/*", specific[ep]):
            url = f"{SERVER}/api/{api}/sites/{site_id}/views/{VIEW_ID}{ep}"
            st, body, hdrs = req("GET", url, tok, accept)
            ct = hdrs.get("Content-Type", "")[:34]
            print(f"{api:<7}{ep:<22}{accept[:25]:<26}{st:>7}  {len(body):>7}  {ct}")
            if st == 200:
                interesting.append((api, ep, body, ct))
                break
print("-" * 78)

# also confirm a JSON endpoint still works at each version
print("\ncontrol: GET /views/{id}  (JSON metadata)")
for api in versions:
    st, body, hdrs = req("GET", f"{SERVER}/api/{api}/sites/{site_id}/views/{VIEW_ID}",
                         tok, "application/json")
    print(f"  api {api:<6} -> {st}  {hdrs.get('Content-Type','')[:30]}")

# dump one full 406 body to look for a real message
print("\nfull body of a 406 response:")
st, body, hdrs = req("GET", f"{SERVER}/api/3.30/sites/{site_id}/views/{VIEW_ID}/data",
                     tok, "text/csv")
print(f"  status={st}")
print(f"  headers={json.dumps({k: v for k, v in hdrs.items()}, indent=2)[:900]}")
print(f"  body={body.decode(errors='replace')[:900]}")

if interesting:
    print("\n\nSUCCESSFUL EXPORTS:")
    import os
    os.makedirs("out", exist_ok=True)
    for api, ep, body, ct in interesting:
        ext = {"/data": "csv", "/image": "png", "/pdf": "pdf",
               "/crosstab/excel": "xlsx"}[ep]
        p = f"out/cohort_{ep.strip('/').replace('/', '_')}_{api}.{ext}"
        with open(p, "wb") as fh:
            fh.write(body)
        print(f"  {p}  ({len(body)} bytes, {ct})")
        if ext == "csv":
            txt = body.decode("utf-8-sig", errors="replace").splitlines()
            print(f"    lines={len(txt)}")
            for ln in txt[:15]:
                print("      " + ln[:300])

req("POST", f"{SERVER}/api/3.30/auth/signout", tok)
print("\nsigned out.")
