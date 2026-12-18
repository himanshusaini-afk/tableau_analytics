"""
Can structured cell data be extracted for the two inner matrices?
Fixes the GraphQL schema, finds inner worksheet names, retries crosstab,
and checks whether an upstream published datasource is queryable (VizQL).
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
        with urllib.request.urlopen(r, timeout=120, context=ctx) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)
    except Exception as e:
        return 0, str(e).encode(), {}


def gql(token, query):
    st, body, _ = req("POST", f"{SERVER}/api/metadata/graphql", token,
                      "application/json", body={"query": query})
    try:
        return st, json.loads(body)
    except Exception:
        return st, {"raw": body.decode(errors="replace")[:600]}


st, body, _ = req("POST", f"{SERVER}/api/3.30/auth/signin", accept="application/json",
                  body={"credentials": {
                      "personalAccessTokenName": pat_name,
                      "personalAccessTokenSecret": pat_secret,
                      "site": {"contentUrl": SITE}}})
cred = json.loads(body)["credentials"]
tok, site_id = cred["token"], cred["site"]["id"]
W = 76

# ------------------------------------------------- A. corrected GraphQL probe
print("=" * W)
print("A.  DASHBOARD -> INNER WORKSHEETS  (corrected GraphQL)")
print("=" * W)
st, d = gql(tok, """
{
  workbooks(filter: {name: "01.A. Bounce Summary"}) {
    name
    projectName
    dashboards { name  sheets { name } }
    sheets { name }
    embeddedDatasources { name }
    upstreamDatasources { name  luid  hasExtracts }
  }
}
""")
inner_names = []
ds_luids = []
if d.get("errors"):
    for e in d["errors"][:6]:
        print(f"  gql err: {str(e.get('message'))[:200]}")
for wb in (d.get("data") or {}).get("workbooks") or []:
    print(f"  workbook: {wb.get('name')}  [{wb.get('projectName')}]")
    print(f"\n  DASHBOARDS:")
    for dash in wb.get("dashboards") or []:
        kids = [s.get("name") for s in (dash.get("sheets") or [])]
        mark = "  <-- BRD TARGET" if dash.get("name") == "Cohort Wise Bounce" else ""
        print(f"    * {dash.get('name')}{mark}")
        for k in kids:
            print(f"        contains worksheet: {k}")
        if dash.get("name") == "Cohort Wise Bounce":
            inner_names = kids
    print(f"\n  ALL SHEETS IN WORKBOOK:")
    for s in wb.get("sheets") or []:
        print(f"    - {s.get('name')}")
    print(f"\n  EMBEDDED DATASOURCES:")
    for x in wb.get("embeddedDatasources") or []:
        print(f"    * {x.get('name')}")
    print(f"\n  UPSTREAM PUBLISHED DATASOURCES:")
    for x in wb.get("upstreamDatasources") or []:
        print(f"    * {x.get('name')}  luid={x.get('luid')}  extracts={x.get('hasExtracts')}")
        if x.get("luid"):
            ds_luids.append((x.get("name"), x.get("luid")))

# ---------------------------------------- B. crosstab with real sheet names
print("\n" + "=" * W)
print("B.  CROSSTAB EXPORT using discovered inner worksheet names")
print("=" * W)
candidates = inner_names or ["Cohort Wise Bounce T POS", "Cohort Wise Bounce T+1 POS"]
if not inner_names:
    print("  (no inner names discovered; falling back to displayed titles)")
got = []
for name in candidates:
    qs = urllib.parse.urlencode({"maxAge": "1", "sheetName": name})
    url = f"{SERVER}/api/3.30/sites/{site_id}/views/{VIEW_ID}/crosstab/excel?{qs}"
    st, b, h = req("GET", url, tok, "*/*")
    ct = h.get("Content-Type", "")[:45]
    print(f"  sheetName='{name}'")
    print(f"      -> HTTP {st}  {len(b)} bytes  {ct}")
    if st == 200 and len(b) > 2000:
        p = ("out/crosstab_" + name.replace(" ", "_").replace("+", "p")
             .replace("/", "_") + ".xlsx")
        with open(p, "wb") as fh:
            fh.write(b)
        print(f"      SAVED -> {p}")
        got.append(p)
    elif st != 200:
        txt = b.decode(errors="replace")
        import re as _re
        m = _re.search(r"<detail>(.*?)</detail>", txt, _re.S)
        print(f"      detail: {(m.group(1) if m else txt)[:220]}")

# -------------------------------- C. VizQL Data Service on upstream datasource
print("\n" + "=" * W)
print("C.  VizQL DATA SERVICE on upstream published datasource")
print("=" * W)
if not ds_luids:
    print("  No upstream PUBLISHED datasource -> the workbook uses an EMBEDDED")
    print("  datasource. VizQL Data Service requires a published datasource,")
    print("  so query-datasource / get-datasource-metadata cannot reach it.")
else:
    for nm, luid in ds_luids:
        print(f"  datasource '{nm}' luid={luid}")
        url = f"{SERVER}/api/v1/vizql-data-service/read-metadata"
        st, b, _ = req("POST", url, tok, "application/json",
                       body={"datasource": {"datasourceLuid": luid}})
        print(f"    read-metadata -> HTTP {st}  {len(b)} bytes")
        if st == 200:
            try:
                data = json.loads(b).get("data", [])
                print(f"    {len(data)} fields:")
                for f in data[:40]:
                    print(f"      . {f.get('fieldName')}  ({f.get('dataType')})")
            except Exception:
                print(f"    {b.decode(errors='replace')[:300]}")
        else:
            print(f"    {b.decode(errors='replace')[:300]}")

# ---------------------------------------- D. what DID work: the two live CSVs
print("\n" + "=" * W)
print("D.  THE TWO VIEWS THAT DO RETURN CSV (for contrast)")
print("=" * W)
for vid, nm in (("5b2107bf-18d4-4379-bccd-57c299467544", "Lead Source Wise POS"),
                ("39c3fd71-15c2-43f6-b4ba-390abb44be24", "X-Sell Bounce POS")):
    st, b, _ = req("GET", f"{SERVER}/api/3.30/sites/{site_id}/views/{vid}/data", tok, "*/*")
    lines = b.decode("utf-8-sig", errors="replace").splitlines()
    print(f"\n  {nm}: HTTP {st}, {len(b)} bytes, {len(lines)} lines")
    for ln in lines[:4]:
        print(f"    {ln[:250]}")

req("POST", f"{SERVER}/api/3.30/auth/signout", tok)
print("\nsigned out.")
