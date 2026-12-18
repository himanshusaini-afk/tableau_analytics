"""
Who actually owns the things you need permission on?
Resolves owner LUIDs to names for the view, workbook, data source and projects.
"""
import json

import tpos

W = 80
WB_ID = "90e43e85-2281-4f43-8c0f-e9d8ffec5375"


def jget(s, path):
    st, b, _ = tpos._http("GET", f"{s.base}{path}", s.token,
                          accept="application/json")
    try:
        return st, json.loads(b)
    except Exception:
        return st, {"raw": b.decode(errors="replace")[:300]}


def who(s, uid, cache={}):
    if not uid:
        return "(none)"
    if uid in cache:
        return cache[uid]
    st, r = jget(s, f"/users/{uid}")
    if st == 200:
        u = r.get("user", {})
        cache[uid] = f"{u.get('name')}  [{u.get('siteRole')}]"
    else:
        cache[uid] = f"(cannot resolve {uid[:8]}… HTTP {st})"
    return cache[uid]


with tpos.Session() as s:
    print("=" * W)
    print("OWNERS OF THE THINGS YOU NEED")
    print("=" * W)

    # ---- the data source that VDS needs permission on -------------------
    st, r = jget(s, f"/datasources/{tpos.DS_LUID}")
    ds = r.get("datasource", {}) if st == 200 else {}
    print("\n  [1] PUBLISHED DATA SOURCE  <- grant 'API Access' here")
    print(f"      name    : {ds.get('name')}")
    print(f"      luid    : {tpos.DS_LUID}")
    print(f"      project : {(ds.get('project') or {}).get('name')}")
    print(f"      owner   : {who(s, (ds.get('owner') or {}).get('id'))}")

    # ---- the workbook / dashboard --------------------------------------
    st, r = jget(s, f"/workbooks/{WB_ID}")
    wb = r.get("workbook", {}) if st == 200 else {}
    print("\n  [2] WORKBOOK  <- ask here to publish 'Cohortwise POS T' as its own view")
    print(f"      name    : {wb.get('name')}")
    print(f"      project : {(wb.get('project') or {}).get('name')}")
    print(f"      owner   : {who(s, (wb.get('owner') or {}).get('id'))}")
    print(f"      updatedAt: {wb.get('updatedAt')}")

    # ---- projects and their leaders ------------------------------------
    print("\n  [3] PROJECTS")
    st, r = jget(s, "/projects?pageSize=200")
    projects = r.get("projects", {}).get("project", []) if st == 200 else []
    if isinstance(projects, dict):
        projects = [projects]
    for p in projects:
        if p.get("name") in ("Datasources", "Collections"):
            print(f"      '{p.get('name')}'  id={p.get('id')}")
            print(f"        owner : {who(s, (p.get('owner') or {}).get('id'))}")
            print(f"        contentPermissions: {p.get('contentPermissions')}")

    # ---- site admins ----------------------------------------------------
    print("\n  [4] SITE ADMINISTRATORS  <- for site settings / service account")
    st, r = jget(s, "/users?pageSize=1000")
    if st != 200:
        err = r.get("error", {})
        print(f"      cannot list users (HTTP {st}: {err.get('code','')})")
        print("      a Viewer is not allowed to enumerate users — ask your")
        print("      Tableau champion or whoever provisioned your PAT")
    else:
        users = r.get("users", {}).get("user", [])
        if isinstance(users, dict):
            users = [users]
        admins = [u for u in users
                  if "Admin" in str(u.get("siteRole", ""))]
        print(f"      {len(admins)} admin(s) of {len(users)} users:")
        for u in admins[:15]:
            print(f"        {u.get('name')}  [{u.get('siteRole')}]")
