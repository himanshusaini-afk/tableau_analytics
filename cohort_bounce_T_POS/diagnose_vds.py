"""
VDS still returns 403. Work out exactly why.

Checks, in order:
  1. fresh sign-in (rules out a cached session token)
  2. which identity the PAT actually belongs to
  3. VDS against EVERY visible datasource - if any works, the service is fine
     and it is a per-datasource permission question
  4. the workbook-datasource path, which uses different permissions
  5. whether anything about our capabilities changed at all
"""
import json
import ssl
import urllib.error
import urllib.request

SERVER = "https://reports.dmifinance.in"
SITE = "dmi"
API = "3.30"
DS_TARGET = "b7ed3aca-b9d9-474f-bc53-2e1e988be211"   # Bounce Report
WB_TARGET = "90e43e85-2281-4f43-8c0f-e9d8ffec5375"   # 01.A. Bounce Summary

import os
ENV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   ".env")
pat_name = pat_secret = None
with open(ENV) as fh:
    for line in fh:
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        if k.strip().lower() == "token name":
            pat_name = v.strip()
        elif k.strip().lower() == "secret":
            pat_secret = v.strip()

ctx = ssl.create_default_context()
W = 80


def req(method, url, token=None, body=None, accept="application/json"):
    hdrs = {"Accept": accept}
    if token:
        hdrs["X-Tableau-Auth"] = token
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=90, context=ctx) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:                                  # noqa: BLE001
        return 0, str(e).encode()


# ---------------------------------------------------- 1. fresh sign-in
print("=" * W)
print("1.  FRESH SIGN-IN  (a brand new session token, no caching)")
print("=" * W)
st, body = req("POST", f"{SERVER}/api/{API}/auth/signin", body={"credentials": {
    "personalAccessTokenName": pat_name,
    "personalAccessTokenSecret": pat_secret,
    "site": {"contentUrl": SITE}}})
if st != 200:
    raise SystemExit(f"sign-in failed {st}: {body[:300]}")
cred = json.loads(body)["credentials"]
TOK, SITE_ID, USER_ID = cred["token"], cred["site"]["id"], cred["user"]["id"]
BASE = f"{SERVER}/api/{API}/sites/{SITE_ID}"
print(f"  new token issued, site {SITE_ID}")

st, body = req("GET", f"{BASE}/users/{USER_ID}", TOK)
u = json.loads(body)["user"]
print(f"\n  THE PAT BELONGS TO : {u['name']}")
print(f"  site role          : {u['siteRole']}")
print(f"  last login         : {u.get('lastLogin')}")
print(f"\n  >>> If the API Access grant was made for a DIFFERENT person,")
print(f"  >>> this token will never see it. Confirm the grant was made for")
print(f"  >>> '{u['name']}' specifically, or for a group containing them.")

st, body = req("GET", f"{BASE}/users/{USER_ID}/groups", TOK)
try:
    g = json.loads(body).get("groups", {}).get("group", [])
    g = [g] if isinstance(g, dict) else g
    print(f"\n  group memberships  : {[x.get('name') for x in g]}")
except Exception:
    print("\n  group memberships  : could not read")


# -------------------------------------- 2. VDS across every datasource
def vds(path, body):
    st, b = req("POST", f"{SERVER}/api/v1/vizql-data-service/{path}", TOK,
                body=body)
    try:
        j = json.loads(b)
    except Exception:
        j = {"raw": b.decode(errors="replace")[:200]}
    return st, j


print("\n" + "=" * W)
print("2.  VDS AGAINST EVERY VISIBLE DATASOURCE")
print("=" * W)
st, body = req("GET", f"{BASE}/datasources?pageSize=200", TOK)
ds_list = json.loads(body).get("datasources", {}).get("datasource", []) \
    if st == 200 else []
ds_list = [ds_list] if isinstance(ds_list, dict) else ds_list
print(f"  {len(ds_list)} datasources visible. Testing read-metadata on each.\n")
print(f"  {'datasource':<42}{'luid':<10}{'HTTP':>6}  note")
print("  " + "-" * 76)
working = []
for ds in ds_list:
    s, j = vds("read-metadata", {"datasource": {"datasourceLuid": ds["id"]}})
    mark = "  <-- TARGET" if ds["id"] == DS_TARGET else ""
    note = ""
    if s == 200:
        note = f"OK  {len(j.get('data', []))} fields"
        working.append(ds)
    else:
        note = f"{j.get('errorCode', '')}"
    print(f"  {ds['name'][:41]:<42}{ds['id'][:8]:<10}{s:>6}  {note}{mark}")
print("  " + "-" * 76)
print(f"\n  datasources where VDS WORKS: {len(working)} of {len(ds_list)}")
if working:
    print("  >>> The service is enabled and your token CAN use it.")
    print("  >>> So this is a per-datasource permission, and the grant has not")
    print("  >>> been applied to 'Bounce Report'.")
    for ds in working[:10]:
        print(f"      works: {ds['name']}")
else:
    print("  >>> VDS works on NO datasource. Either the grant never landed,")
    print("  >>> or it was applied to a different user.")

# -------------------------------------- 3. the workbook-datasource path
print("\n" + "=" * W)
print("3.  WORKBOOK-DATASOURCE PATH  (different permission set)")
print("=" * W)
print("  Docs: querying a workbook datasource needs View + API Access +")
print("  Full Data Query on the WORKBOOK, not the published datasource.\n")
for label, payload in (
    ("workbookLuid", {"datasource": {"workbookLuid": WB_TARGET}}),
    ("workbookDatasourceId", {"datasource": {"workbookDatasourceId": WB_TARGET}}),
):
    s, j = vds("read-metadata", payload)
    print(f"  {label:<24} HTTP {s}  {str(j.get('errorCode', j))[:60]}")

# -------------------------------------- 4. has anything changed?
print("\n" + "=" * W)
print("4.  WHAT WE CAN SEE ON THE TARGET DATASOURCE")
print("=" * W)
st, body = req("GET", f"{BASE}/datasources/{DS_TARGET}", TOK)
if st == 200:
    ds = json.loads(body)["datasource"]
    print(f"  name      : {ds.get('name')}")
    print(f"  updatedAt : {ds.get('updatedAt')}")
    print(f"  owner     : {(ds.get('owner') or {}).get('id')}")
st, body = req("GET", f"{BASE}/datasources/{DS_TARGET}/permissions", TOK)
print(f"  permissions readable: {'yes' if st == 200 else f'no (HTTP {st})'}")
if st == 200:
    print(json.dumps(json.loads(body), indent=2)[:1200])

# -------------------------------------- 5. the three VDS endpoints again
print("\n" + "=" * W)
print("5.  THE THREE VDS ENDPOINTS ON THE TARGET")
print("=" * W)
for path, payload in (
    ("read-metadata", {"datasource": {"datasourceLuid": DS_TARGET}}),
    ("list-supported-functions", {"datasource": {"datasourceLuid": DS_TARGET}}),
    ("query-datasource", {"datasource": {"datasourceLuid": DS_TARGET},
                          "query": {"fields": [{"fieldCaption": "Cohort"}]}}),
):
    s, j = vds(path, payload)
    print(f"  {path:<26} HTTP {s}  {str(j.get('message', j))[:72]}")

req("POST", f"{SERVER}/api/{API}/auth/signout", TOK)
print("\nsigned out.")
