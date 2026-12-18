"""
Why is /data empty while /image works? Introspect workbook structure via the
Metadata API (GraphQL) and test the crosstab endpoint properly.
"""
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


def req(method, url, token=None, accept="*/*", body=None, raw_body=None):
    hdrs = {"Accept": accept}
    if token:
        hdrs["X-Tableau-Auth"] = token
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    elif raw_body is not None:
        hdrs["Content-Type"] = "application/json"
        data = raw_body
    r = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=90, context=ctx) as resp:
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
W = 76

# ---------------------------------------------------------------- Metadata API
print("=" * W)
print("A.  WORKBOOK STRUCTURE via Metadata API (GraphQL)")
print("=" * W)
q = """
{
  workbooks(filter: {name: "01.A. Bounce Summary"}) {
    name
    projectName
    updatedAt
    dashboards { name  upstreamDatasources { name } }
    sheets {
      name
      __typename
      ... on Worksheet {
        datasourceFields { name  __typename }
        sheetFieldInstances { name }
        worksheetFields { name }
      }
    }
    embeddedDatasources { name  fields { name  __typename } }
    upstreamDatasources { name  hasExtracts }
  }
}
"""
st, body, _ = req("POST", f"{SERVER}/api/metadata/graphql", tok,
                  "application/json", body={"query": q})
print(f"  HTTP {st}")
if st == 200:
    d = json.loads(body)
    if d.get("errors"):
        print("  GraphQL errors:")
        for e in d["errors"][:6]:
            print(f"    - {str(e.get('message'))[:220]}")
    wbs = (d.get("data") or {}).get("workbooks") or []
    for wb in wbs:
        print(f"\n  Workbook: {wb.get('name')}  [project={wb.get('projectName')}]")
        print(f"  updatedAt: {wb.get('updatedAt')}")
        dash = wb.get("dashboards") or []
        print(f"\n  DASHBOARDS ({len(dash)}):")
        for x in dash:
            print(f"    * {x.get('name')}")
        sh = wb.get("sheets") or []
        print(f"\n  SHEETS ({len(sh)}):")
        for x in sh:
            print(f"    - {x.get('name'):<42} {x.get('__typename')}")
        eds = wb.get("embeddedDatasources") or []
        print(f"\n  EMBEDDED DATASOURCES ({len(eds)}):")
        for x in eds:
            flds = x.get("fields") or []
            print(f"    * {x.get('name')}  ({len(flds)} fields)")
        ups = wb.get("upstreamDatasources") or []
        print(f"\n  UPSTREAM PUBLISHED DATASOURCES ({len(ups)}):")
        for x in ups:
            print(f"    * {x.get('name')}  hasExtracts={x.get('hasExtracts')}")
else:
    print(f"  {body.decode(errors='replace')[:500]}")

# ------------------------------------------------- is the target a dashboard?
print("\n" + "=" * W)
print("B.  IS 'Cohort Wise Bounce' A DASHBOARD OR A WORKSHEET?")
print("=" * W)
q2 = """
{
  dashboards(filter: {name: "Cohort Wise Bounce"}) {
    name
    workbook { name }
    sheets { name }
    upstreamFields { name }
  }
  worksheets(filter: {name: "Cohort Wise Bounce"}) {
    name
    workbook { name }
  }
}
"""
st, body, _ = req("POST", f"{SERVER}/api/metadata/graphql", tok,
                  "application/json", body={"query": q2})
if st == 200:
    d = json.loads(body)
    if d.get("errors"):
        for e in d["errors"][:5]:
            print(f"  err: {str(e.get('message'))[:200]}")
    dd = (d.get("data") or {})
    dash = dd.get("dashboards") or []
    wsh = dd.get("worksheets") or []
    print(f"  matched as DASHBOARD : {len(dash)}")
    for x in dash:
        inner = x.get("sheets") or []
        print(f"    * '{x.get('name')}' in workbook '{(x.get('workbook') or {}).get('name')}'")
        print(f"      contains {len(inner)} inner worksheet(s):")
        for s in inner:
            print(f"        - {s.get('name')}")
        uf = x.get("upstreamFields") or []
        print(f"      upstream fields: {len(uf)}")
        for f in uf[:40]:
            print(f"        . {f.get('name')}")
    print(f"  matched as WORKSHEET : {len(wsh)}")
    for x in wsh:
        print(f"    * '{x.get('name')}' in '{(x.get('workbook') or {}).get('name')}'")
else:
    print(f"  HTTP {st}: {body.decode(errors='replace')[:400]}")

# ------------------------------------------------------------ crosstab attempt
print("\n" + "=" * W)
print("C.  CROSSTAB ENDPOINT - why 400?")
print("=" * W)
st, body, _ = req("GET", f"{SERVER}/api/3.30/sites/{site_id}/views/{VIEW_ID}/crosstab/excel",
                  tok, "*/*")
print(f"  no params      -> HTTP {st}: {body.decode(errors='replace')[:420]}")
for sheet in ("Cohort Wise Bounce T POS", "Cohort Wise Bounce T+1 POS"):
    import urllib.parse
    qs = urllib.parse.urlencode({"sheetName": sheet})
    st, body, hdrs = req(
        "GET", f"{SERVER}/api/3.30/sites/{site_id}/views/{VIEW_ID}/crosstab/excel?{qs}",
        tok, "*/*")
    ct = hdrs.get("Content-Type", "")
    print(f"  sheetName='{sheet}' -> HTTP {st} ({len(body)} bytes, {ct[:40]})")
    if st == 200 and len(body) > 2000:
        p = f"out/crosstab_{sheet.replace(' ', '_').replace('+', 'p')}.xlsx"
        with open(p, "wb") as fh:
            fh.write(body)
        print(f"    SAVED -> {p}")
    elif st != 200:
        print(f"    {body.decode(errors='replace')[:300]}")

# ------------------------------------------- /data on every view in workbook
print("\n" + "=" * W)
print("D.  /data SIZE FOR EVERY VIEW IN THE WORKBOOK")
print("=" * W)
st, body, _ = req("GET",
                  f"{SERVER}/api/3.30/sites/{site_id}/workbooks/"
                  f"90e43e85-2281-4f43-8c0f-e9d8ffec5375/views?pageSize=200",
                  tok, "application/json")
views = json.loads(body).get("views", {}).get("view", []) if st == 200 else []
if isinstance(views, dict):
    views = [views]
print(f"  {'view name':<40}{'csv bytes':>11}{'csv lines':>11}")
print("  " + "-" * 62)
for v in views:
    st, b, _ = req("GET", f"{SERVER}/api/3.30/sites/{site_id}/views/{v['id']}/data",
                   tok, "*/*")
    n = len(b)
    lines = len(b.decode("utf-8-sig", errors="replace").splitlines())
    print(f"  {v.get('name','')[:39]:<40}{n:>11}{lines:>11}")
    if n > 50:
        p = f"out/data_{v.get('name','x').replace(' ', '_').replace('&','and')}.csv"
        with open(p, "wb") as fh:
            fh.write(b)

req("POST", f"{SERVER}/api/3.30/auth/signout", tok)
print("\nsigned out.")
