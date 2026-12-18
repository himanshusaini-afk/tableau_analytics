"""
Test Tableau Cloud PAT sign-in and discover what the token can reach.
Reads credentials from .env. Never prints the secret or the session token.
"""
import json
import re
import ssl
import sys
import urllib.error
import urllib.request

SERVER = "https://reports.dmifinance.in"
SITE = "dmi"
API = "3.30"

# ---- read creds from .env (format is "Token name: X" / "Secret: Y") ---------
pat_name = pat_secret = None
with open(".env") as fh:
    for line in fh:
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        k = key.strip().lower()
        if k in ("token name", "pat_name", "token"):
            pat_name = val.strip()
        elif k in ("secret", "pat_value"):
            pat_secret = val.strip()

if not pat_name or not pat_secret:
    sys.exit("Could not parse PAT name/secret from .env")

print(f"PAT name  : {pat_name}")
print(f"PAT secret: <{len(pat_secret)} chars, redacted>")
print(f"Server    : {SERVER}   Site: '{SITE}'   API: {API}\n")

ctx = ssl.create_default_context()


def call(method, path, token=None, body=None):
    url = f"{SERVER}/api/{API}{path}"
    hdrs = {"Accept": "application/json", "Content-Type": "application/json"}
    if token:
        hdrs["X-Tableau-Auth"] = token
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"raw": raw[:600]}
    except Exception as e:
        return 0, {"error": str(e)}


# ---- 1. sign in -------------------------------------------------------------
print("=" * 72)
print("STEP 1  Sign in with PAT")
print("=" * 72)
status, resp = call(
    "POST", "/auth/signin",
    body={"credentials": {
        "personalAccessTokenName": pat_name,
        "personalAccessTokenSecret": pat_secret,
        "site": {"contentUrl": SITE},
    }},
)
if status != 200:
    print(f"FAILED  HTTP {status}")
    print(json.dumps(resp, indent=2)[:1500])
    sys.exit(1)

cred = resp["credentials"]
token = cred["token"]
site_id = cred["site"]["id"]
user_id = cred["user"]["id"]
print("SUCCESS  authenticated")
print(f"  site luid : {site_id}")
print(f"  user luid : {user_id}")
print(f"  auth token: <redacted>")

# ---- 2. who am I / what role -----------------------------------------------
print("\n" + "=" * 72)
print("STEP 2  Identity and site role")
print("=" * 72)
status, resp = call("GET", f"/sites/{site_id}/users/{user_id}", token)
if status == 200:
    u = resp.get("user", {})
    for k in ("name", "fullName", "siteRole", "authSetting", "lastLogin"):
        print(f"  {k:<12}: {u.get(k)}")
else:
    print(f"  could not read user ({status}): {str(resp)[:300]}")

# ---- 3. what content is visible --------------------------------------------
print("\n" + "=" * 72)
print("STEP 3  Reachable content")
print("=" * 72)
for label, path in (
    ("projects",    f"/sites/{site_id}/projects?pageSize=100"),
    ("workbooks",   f"/sites/{site_id}/workbooks?pageSize=100"),
    ("datasources", f"/sites/{site_id}/datasources?pageSize=100"),
    ("views",       f"/sites/{site_id}/views?pageSize=100"),
):
    status, resp = call("GET", path, token)
    if status != 200:
        print(f"  {label:<12}: DENIED/ERROR {status} - {str(resp)[:160]}")
        continue
    pag = resp.get("pagination", {})
    total = pag.get("totalAvailable", "?")
    print(f"  {label:<12}: HTTP 200, totalAvailable={total}")

# ---- 4. find the Cohort Wise Bounce workbook/view --------------------------
print("\n" + "=" * 72)
print("STEP 4  Locate the BRD's workbook and view")
print("=" * 72)
status, resp = call("GET", f"/sites/{site_id}/workbooks?pageSize=1000", token)
wbs = resp.get("workbooks", {}).get("workbook", []) if status == 200 else []
if isinstance(wbs, dict):
    wbs = [wbs]
print(f"  workbooks visible: {len(wbs)}")
hits = [w for w in wbs if re.search(r"bounce|cohort|01_A", w.get("name", ""), re.I)]
for w in hits:
    print(f"    * {w.get('name')}  (id={w.get('id')}, project={w.get('project',{}).get('name')})")
if not hits and wbs:
    print("  no name match; first 15 visible workbooks:")
    for w in wbs[:15]:
        print(f"    - {w.get('name')}  [{w.get('project',{}).get('name')}]")

status, resp = call("GET", f"/sites/{site_id}/views?pageSize=1000", token)
vws = resp.get("views", {}).get("view", []) if status == 200 else []
if isinstance(vws, dict):
    vws = [vws]
print(f"\n  views visible: {len(vws)}")
vhits = [v for v in vws if re.search(r"bounce|cohort", v.get("name", ""), re.I)]
for v in vhits:
    print(f"    * {v.get('name')}  (id={v.get('id')}, contentUrl={v.get('contentUrl')})")
if not vhits and vws:
    print("  no name match; first 15 visible views:")
    for v in vws[:15]:
        print(f"    - {v.get('name')}  [{v.get('contentUrl')}]")

# ---- 5. sign out ------------------------------------------------------------
call("POST", "/auth/signout", token)
print("\nsigned out.")
