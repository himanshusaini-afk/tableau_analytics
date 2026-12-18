"""Did the source refresh between this morning's pull and now?"""
import json
import re
import ssl
import urllib.error
import urllib.request

import openpyxl
import pymupdf

SERVER = "https://reports.dmifinance.in"
SITE = "dmi"
DS_LUID = "b7ed3aca-b9d9-474f-bc53-2e1e988be211"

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
    data = json.dumps(body).encode() if body else None
    if body:
        hdrs["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120, context=ctx) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


st, b = req("POST", f"{SERVER}/api/3.30/auth/signin", accept="application/json",
            body={"credentials": {"personalAccessTokenName": pat_name,
                                  "personalAccessTokenSecret": pat_secret,
                                  "site": {"contentUrl": SITE}}})
cred = json.loads(b)["credentials"]
tok, site_id = cred["token"], cred["site"]["id"]

W = 76
print("=" * W)
print("DID THE SOURCE REFRESH?")
print("=" * W)

st, b = req("GET", f"{SERVER}/api/3.30/sites/{site_id}/datasources/{DS_LUID}",
            tok, accept="application/json")
ds = json.loads(b).get("datasource", {})
print(f"  datasource.updatedAt now : {ds.get('updatedAt')}")
print(f"  (this morning it read)   : 2026-12-01T00:54:49Z")

# Last Update label from each PDF we have on disk
for label, path in (("morning pull", "out/cohort.pdf"),
                    ("just now", "out/tour/view.pdf")):
    try:
        t = pymupdf.open(path)[0].get_text("text")
        m = re.search(r"Last Update:\s*([^\n|]+)", t)
        print(f"  PDF '{label}' Last Update : {m.group(1).strip() if m else '?'}")
    except Exception as e:
        print(f"  PDF '{label}': {e}")

# ---- compare golden cells between the two crosstabs ------------------------
MOB_BASE = 8


def parse(path):
    ws = openpyxl.load_workbook(path, data_only=True)["Sheet 1"]
    rows = list(ws.iter_rows(values_only=True))
    out, cohort = {}, None

    def c(r, i):
        return r[i] if i < len(r) else None

    for r in rows[2:]:
        if c(r, 0) and str(c(r, 0)).strip():
            cohort = str(c(r, 0)).strip()
        pct = c(r, 5)
        mob = None
        for n in range(1, 19):
            if c(r, MOB_BASE - 1 + n) not in (None, ""):
                mob = n
                break
        if pct not in (None, "") and mob:
            out[(cohort, mob)] = str(pct).strip()
    return out, len(rows)


old, n_old = parse("out/crosstab_Cohortwise_POS_T.xlsx")
new, n_new = parse("out/tour/crosstab.xlsx")

print(f"\n  crosstab rows: morning={n_old}  now={n_new}")
print(f"  cells parsed : morning={len(old)}  now={len(new)}")

print("\n" + "=" * W)
print("GOLDEN CELLS — morning vs now")
print("=" * W)
golden = [("09-2026", 1), ("10-2026", 1), ("09-2026", 2), ("08-2026", 1),
          ("08-2026", 2), ("04-2026", 1), ("08-2025", 9), ("09-2025", 8)]
print(f"  {'cohort':<9}{'MOB':>4}{'morning':>10}{'now':>10}   status")
print("  " + "-" * 60)
changed = 0
for k in golden:
    o, n = old.get(k, "-"), new.get(k, "-")
    same = o == n
    changed += 0 if same else 1
    print(f"  {k[0]:<9}{k[1]:>4}{o:>10}{n:>10}   {'same' if same else 'CHANGED'}")
print("  " + "-" * 60)
print(f"  {changed} of {len(golden)} golden cells changed")

# any brand-new cells?
added = set(new) - set(old)
removed = set(old) - set(new)
print(f"\n  new cells appearing : {len(added)}")
for k in sorted(added, key=lambda x: (x[0], x[1]))[:10]:
    print(f"    + {k[0]} MOB {k[1]} = {new[k]}")
print(f"  cells disappearing  : {len(removed)}")
for k in sorted(removed, key=lambda x: (x[0], x[1]))[:10]:
    print(f"    - {k[0]} MOB {k[1]} (was {old[k]})")

req("POST", f"{SERVER}/api/3.30/auth/signout", tok)
