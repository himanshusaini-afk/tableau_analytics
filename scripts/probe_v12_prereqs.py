"""
BRD v1.2 names four unproven prerequisites. Test the ones that are testable:
  A. Custom views  -> can they capture filter state and expose it to MCP's
                      get-custom-view-data? (would solve filter switching)
  B. Freshness     -> is real refresh-completion evidence reachable (BR-02)?
  C. PAT lifetime  -> what does unattended credential renewal face?
"""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request

SERVER = "https://reports.dmifinance.in"
SITE = "dmi"
VIEW_ID = "5189a1d3-b8ce-4b91-8abb-b114a711b2b7"
WB_ID = "90e43e85-2281-4f43-8c0f-e9d8ffec5375"
DS_LUID = "b7ed3aca-b9d9-474f-bc53-2e1e988be211"   # Bounce Report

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


def req(method, url, token=None, body=None, accept="*/*"):
    hdrs = {"Accept": accept}
    if token:
        hdrs["X-Tableau-Auth"] = token
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120, context=ctx) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return 0, str(e).encode()


def jget(path, token):
    st, b = req("GET", f"{SERVER}/api/3.30{path}", token, accept="application/json")
    try:
        return st, json.loads(b)
    except Exception:
        return st, {"raw": b.decode(errors="replace")[:400]}


st, body = req("POST", f"{SERVER}/api/3.30/auth/signin",
               accept="application/json", body={"credentials": {
                   "personalAccessTokenName": pat_name,
                   "personalAccessTokenSecret": pat_secret,
                   "site": {"contentUrl": SITE}}})
cred = json.loads(body)["credentials"]
tok, site_id = cred["token"], cred["site"]["id"]
W = 76

# ======================================================= A. CUSTOM VIEWS
print("=" * W)
print("A.  CUSTOM VIEWS  —  can they carry a saved filter state?")
print("=" * W)
st, r = jget(f"/sites/{site_id}/customviews?pageSize=100", tok)
print(f"  list customviews (site-wide): HTTP {st}")
if st == 200:
    cvs = r.get("customViews", {}).get("customView", [])
    if isinstance(cvs, dict):
        cvs = [cvs]
    print(f"  total custom views visible: {len(cvs)}")
    for cv in cvs[:25]:
        v = cv.get("view", {}) or {}
        print(f"    - '{cv.get('name')}'  view={v.get('name')}  "
              f"shared={cv.get('shared')}  id={cv.get('id')}")
    mine = [c for c in cvs if (c.get("view") or {}).get("id") == VIEW_ID]
    print(f"\n  custom views on OUR target view: {len(mine)}")
    for cv in mine:
        print(f"    * '{cv.get('name')}' id={cv.get('id')} shared={cv.get('shared')}")
        for ep, acc in (("/data", "text/csv"), ("/image", "image/png")):
            s2, b2 = req("GET",
                         f"{SERVER}/api/3.30/sites/{site_id}/customviews/{cv['id']}{ep}",
                         tok)
            print(f"        {ep:<8} -> HTTP {s2}, {len(b2)} bytes")
else:
    print(f"  {str(r)[:300]}")

# can this identity CREATE a custom view? (needs write perm on the workbook)
print("\n  can this Viewer identity save a custom view?")
st, r = jget(f"/sites/{site_id}/views/{VIEW_ID}", tok)
print(f"    (REST has no create-customview endpoint; custom views are saved")
print(f"     from the Tableau UI only. So this is a UI action, not an API one.)")

# ======================================================= B. FRESHNESS EVIDENCE
print("\n" + "=" * W)
print("B.  REFRESH / FRESHNESS EVIDENCE  (BR-02 needs completion, not a label)")
print("=" * W)
checks = [
    ("extract refresh tasks", f"/sites/{site_id}/tasks/extractRefreshes?pageSize=100"),
    ("jobs (background)",     f"/sites/{site_id}/jobs?pageSize=100"),
    ("datasource detail",     f"/sites/{site_id}/datasources/{DS_LUID}"),
    ("workbook detail",       f"/sites/{site_id}/workbooks/{WB_ID}"),
    ("view detail",           f"/sites/{site_id}/views/{VIEW_ID}"),
]
for label, path in checks:
    st, r = jget(path, tok)
    note = ""
    if st == 200:
        if label == "datasource detail":
            ds = r.get("datasource", {})
            note = (f"updatedAt={ds.get('updatedAt')} "
                    f"hasExtracts={ds.get('hasExtracts')} "
                    f"type={ds.get('type')}")
        elif label == "workbook detail":
            wbd = r.get("workbook", {})
            note = f"updatedAt={wbd.get('updatedAt')}"
        elif label == "view detail":
            vd = r.get("view", {})
            note = f"updatedAt={vd.get('updatedAt')}"
        else:
            pag = r.get("pagination", {})
            note = f"totalAvailable={pag.get('totalAvailable')}"
    else:
        err = r.get("error", {}) if isinstance(r, dict) else {}
        note = f"{err.get('code', '')} {err.get('detail', str(r)[:120])}"[:150]
    print(f"  {label:<24} HTTP {st:<5} {note}")

# ======================================================= C. PAT / identity
print("\n" + "=" * W)
print("C.  UNATTENDED IDENTITY  (BR-01 needs a non-interactive principal)")
print("=" * W)
st, r = jget(f"/sites/{site_id}/users/{cred['user']['id']}", tok)
if st == 200:
    u = r.get("user", {})
    for k in ("name", "fullName", "siteRole", "authSetting", "lastLogin"):
        print(f"  {k:<12}: {u.get(k)}")
print("\n  Tableau Cloud PAT policy (documented, not probed):")
print("    - expires after 15 consecutive days of non-use")
print("    - hard expiry at 1 year; refreshed on each successful sign-in")
print("    - a PAT tied to a NAMED HUMAN is not an unattended identity")

req("POST", f"{SERVER}/api/3.30/auth/signout", tok)
print("\nsigned out.")
