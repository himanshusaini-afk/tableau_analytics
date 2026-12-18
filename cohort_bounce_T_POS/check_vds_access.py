"""
What exactly is missing for VizQL Data Service (VDS)?

Checks, for the 'Bounce Report' published data source:
  - the permission capabilities currently granted to THIS USER directly
  - whether 'API Access' (VIZQL_DATA_API_ACCESS) appears at all
  - the live VDS responses for read-metadata and query-datasource

Scope: user-level permissions only. Group rules are ignored throughout --
the grant on this account was made directly on the user, and the only group
membership is the automatic 'All Users', which carries no grant.

Run:  cd cohort_bounce_T_POS && ../.venv/bin/python check_vds_access.py
      Optional argv[1]: a user LUID for section C to report on, so a site
      admin can inspect our rule using their own PAT. Defaults to whoever
      the PAT resolves to.
      Read-only: writes no files, changes no server state.

===========================================================================
ENDPOINTS HIT
===========================================================================
Host and site come from tpos.py:
    SERVER = https://reports.dmifinance.in
    SITE   = dmi            API = 3.30
    DS_LUID = b7ed3aca-b9d9-474f-bc53-2e1e988be211   ('Bounce Report')

Two separate APIs are exercised on that one host, and telling them apart is
the whole point of this script:

    REST API                        /api/3.30/...
    VizQL Data Service (VDS)        /api/v1/vizql-data-service/...

REST calls are site-scoped. tpos.Session.base resolves to
    {SERVER}/api/3.30/sites/{site_id}
where site_id is handed back by sign-in (currently
c4154ea5-0e6b-40bd-9edf-b835e79baec1). jget() prepends that base, so the
section A-C paths below are written relative to it.

  auth  (inside tpos.Session, not called directly here)
    POST {SERVER}/api/3.30/auth/signin               on `with tpos.Session()`
    POST {SERVER}/api/3.30/auth/signout              on block exit

  A. who am I  (identity + site role of the PAT)
    GET  {base}/users/{user_id}
    -- /users/{user_id}/groups is NOT called; see Scope note above

  B. data source metadata  (name, type, project, updatedAt, isCertified)
    GET  {base}/datasources/{DS_LUID}

  C. permission RULES for this user  (is 'API Access' granted?)
    GET  {base}/datasources/{DS_LUID}/permissions
    Returns permission *rules*, filtered here to user-level entries whose
    id matches this PAT. Tableau exposes no REST endpoint for a user's
    *effective* permissions -- the effective grid is UI-only -- so this is
    the closest available, and it needs a privileged token to read at all.

  D. the three VDS endpoints under test. Note these are NOT site-scoped and
     NOT versioned with the 3.30 REST API -- they sit at the server root
     under /api/v1/, so they are built from SERVER directly, not from base:
    POST {SERVER}/api/v1/vizql-data-service/read-metadata
    POST {SERVER}/api/v1/vizql-data-service/query-datasource
    POST {SERVER}/api/v1/vizql-data-service/list-supported-functions

Every call above carries the same X-Tableau-Auth token from one sign-in.
That is what makes the result diagnostic: if A-C return 200 and D returns
403, the failure is the missing VIZQL_DATA_API_ACCESS capability, not auth,
not the token, and not connectivity.

Reading section D's status code:
    200                    -> VDS works for this token on this data source
    400 + errorCode 400803 -> access is FINE; the request named a field that
                              does not exist. Check fieldCaption spelling
                              and whitespace, not permissions.
    403 + errorCode 403800 -> VDS is enabled on the site; this token lacks
                              the capability on this data source
    404                    -> VDS is not enabled on the site at all
    0                      -> never reached the server (VPN / DNS / TLS);
                              tpos._http returns 0 on connection failure

History: a Viewer PAT returned 403800 on all 37 datasources on the site,
because site role caps publish-tier capabilities and API Access is one of
them -- no per-datasource grant can lift it. A Creator PAT returns 200.
===========================================================================
"""
import json
import sys

import tpos

DS_LUID = tpos.DS_LUID
SERVER = tpos.SERVER
W = 80

# Which user's permission rule should section C report on?
# Defaults to whoever the PAT in ../.env resolves to. Pass a user LUID as
# argv[1] so a site admin running this with THEIR own PAT can still inspect
# the rule for our account:
#     ../.venv/bin/python check_vds_access.py a43bb0e3-262e-4c20-8a95-66ba170c2944
TARGET_USER = sys.argv[1] if len(sys.argv) > 1 else None


def jget(s, path):
    """GET a *site-scoped* REST path and parse the JSON body.

    Hits {SERVER}/api/3.30/sites/{site_id}{path}, i.e. `path` is relative to
    tpos.Session.base. Returns (http_status, parsed_dict); on a non-JSON body
    the raw text is returned under the 'raw' key instead of raising.
    """
    st, b, _ = tpos._http("GET", f"{s.base}{path}", s.token,
                          accept="application/json")
    try:
        return st, json.loads(b)
    except Exception:
        return st, {"raw": b.decode(errors="replace")[:400]}


# entering the context manager performs POST {SERVER}/api/3.30/auth/signin
# with the PAT from ../.env; leaving it performs .../auth/signout
with tpos.Session() as s:
    print("=" * W)
    print("A.  WHO AM I")
    print("=" * W)
    # GET {SERVER}/api/3.30/sites/{site_id}/users/{user_id}
    # Which identity does the PAT actually resolve to? A grant made for a
    # different person is invisible to this token.
    st, r = jget(s, f"/users/{s.user}")
    u = r.get("user", {}) if st == 200 else {}
    print(f"  user     : {u.get('name')}")
    print(f"  userId   : {s.user}")
    print(f"  siteRole : {u.get('siteRole')}")

    # NOTE: the group lookup (/users/{user_id}/groups) was deliberately
    # removed. API Access here is granted directly to the user, not via a
    # group, so the group list was noise -- it only ever reported the
    # automatic 'All Users' membership, which carries no grant. Section C
    # below now considers user-level permission rules only.

    print("\n" + "=" * W)
    print("B.  DATA SOURCE")
    print("=" * W)
    # GET {SERVER}/api/3.30/sites/{site_id}/datasources/{DS_LUID}
    # Plain REST metadata. A 200 here proves the token can see the data
    # source; VDS being 403 later is therefore about the capability, not
    # about visibility. updatedAt also doubles as the freshness check.
    st, r = jget(s, f"/datasources/{DS_LUID}")
    ds = r.get("datasource", {}) if st == 200 else {}
    print(f"  name      : {ds.get('name')}")
    print(f"  luid      : {DS_LUID}")
    print(f"  type      : {ds.get('type')}")
    print(f"  project   : {(ds.get('project') or {}).get('name')}")
    print(f"  updatedAt : {ds.get('updatedAt')}  (UTC)")
    print(f"  isCertified: {ds.get('isCertified')}")

    print("\n" + "=" * W)
    print("C.  PERMISSION CAPABILITIES ON THIS DATA SOURCE")
    print("=" * W)
    # GET {SERVER}/api/3.30/sites/{site_id}/datasources/{DS_LUID}/permissions
    # Expect HTTP 403 (errorCode 403004) as a Viewer: reading the permissions
    # dialog is itself a privileged action. That is a known limitation of
    # this check, not a second fault -- it just means the grant can only be
    # confirmed by a project leader or site admin in the Tableau UI.
    st, r = jget(s, f"/datasources/{DS_LUID}/permissions")
    if st != 200:
        err = r.get("error", {})
        print(f"  HTTP {st} — cannot read permissions "
              f"({err.get('code','')}: {str(err.get('detail',''))[:120]})")
        print("  (a Viewer normally cannot read the permissions dialog;")
        print("   ask a project leader or site admin to check it)")
    else:
        # User-level rules ONLY. Group rules (gc['group']) are skipped by
        # design: the grant for this account was made directly on the user,
        # so a group rule here would be a different grant path and would
        # only confuse the verdict.
        target = TARGET_USER or s.user
        if TARGET_USER:
            print(f"  (reporting on user {target}, passed on the command "
                  f"line, not on the signed-in PAT {s.user})")
        caps = r.get("permissions", {}).get("granteeCapabilities", [])
        if isinstance(caps, dict):
            caps = [caps]
        found_api = False
        seen_this_user = False
        for gc in caps:
            if not gc.get("user"):
                continue                      # group rule -- not in scope
            who = gc.get("user", {}).get("id")
            mine = (who == target)
            if mine:
                seen_this_user = True
            cl = gc.get("capabilities", {}).get("capability", [])
            if isinstance(cl, dict):
                cl = [cl]
            names = [f"{c.get('name')}={c.get('mode')}" for c in cl]
            # the VDS capability is reported under one of several spellings
            # depending on API version, hence the substring match
            has_api = any("ExecuteAPI" in n or "APIAccess" in n
                          or "VizqlDataApi" in n for n in names)
            if mine and has_api:
                found_api = True
            print(f"  user {who}{'  <-- TARGET' if mine else ''}: {names}")
        if not seen_this_user:
            print(f"  (no user-level rule found for {target})")
        print(f"\n  'API Access' granted to {target}: {found_api}")
        if found_api:
            print("  NOTE: granted != effective. A Viewer site role caps")
            print("  publish-tier capabilities, so API Access can be ticked")
            print("  here and still be denied at D. Section D is the truth.")

    print("\n" + "=" * W)
    print("D.  LIVE VDS CALLS")
    print("=" * W)
    # The three VizQL Data Service endpoints, all POST with a JSON body.
    # Built from SERVER, *not* from s.base: VDS lives at the server root
    # under /api/v1/ and takes no /sites/{site_id} segment.
    #
    #   read-metadata            -> lists the fields of the data source.
    #                               The cheapest possible VDS probe; needs
    #                               nothing but the capability.
    #   query-datasource         -> the call the notebooks actually want.
    #                               Asks for two columns (Cohort, MOB) so a
    #                               success returns real rows, not just a
    #                               schema.
    #   list-supported-functions -> service-level, barely data-dependent.
    #                               If even this 403s, the block is on the
    #                               token rather than on this data source.
    #
    # All three are expected to agree. They diverge only if a grant landed
    # partially, which is worth knowing.
    #
    # GOTCHA: fieldCaption must match the data source EXACTLY, including
    # stray whitespace, or query-datasource returns HTTP 400 / 400803
    # 'Unknown Field'. Two captions in 'Bounce Report' carry a trailing
    # space -- 'MOB ' and 'Rem. Count % ' -- so 'MOB' is rejected while
    # 'MOB ' works. Rather than hardcode that, resolve captions from
    # read-metadata below. (tpos.parse_alldata hits the same quirk in the
    # CSV path and normalises it in its pick() helper.)
    st, b, _ = tpos._http(
        "POST", f"{SERVER}/api/v1/vizql-data-service/read-metadata", s.token,
        body={"datasource": {"datasourceLuid": DS_LUID}},
        accept="application/json")
    captions = {}
    if st == 200:
        try:
            captions = {f["fieldCaption"].strip(): f["fieldCaption"]
                        for f in json.loads(b).get("data", [])}
        except Exception:
            captions = {}

    def cap(name: str) -> str:
        """Exact fieldCaption for a trimmed field name.

        Falls back to the name as given when metadata is unavailable, so the
        permission error (not a KeyError) is still what gets reported.
        """
        return captions.get(name, name)

    for name, path, body in (
        ("read-metadata", "/api/v1/vizql-data-service/read-metadata",
         {"datasource": {"datasourceLuid": DS_LUID}}),
        ("query-datasource", "/api/v1/vizql-data-service/query-datasource",
         {"datasource": {"datasourceLuid": DS_LUID},
          "query": {"fields": [{"fieldCaption": cap("Cohort")},
                               {"fieldCaption": cap("MOB")}]}}),
        ("list-supported-functions",
         "/api/v1/vizql-data-service/list-supported-functions",
         {"datasource": {"datasourceLuid": DS_LUID}}),
    ):
        # POST {SERVER}/api/v1/vizql-data-service/{endpoint}
        # Same X-Tableau-Auth token as sections A-C, set by tpos._http.
        st, b, _ = tpos._http("POST", f"{SERVER}{path}", s.token, body=body,
                              accept="application/json")
        print(f"\n  {name}: HTTP {st}")
        txt = b.decode(errors="replace")
        try:
            d = json.loads(txt)
            print(f"    errorCode : {d.get('errorCode')}")
            print(f"    message   : {str(d.get('message'))[:220]}")
            if st == 200:
                print(f"    payload   : {txt[:400]}")
        except Exception:
            print(f"    {txt[:300]}")

    print("\n" + "=" * W)
    print("E.  HOW TO READ SECTION D")
    print("=" * W)
    print("  200    = VDS works for this token on this data source")
    print("  400803 = access is fine; a field name in the request is wrong")
    print("           (captions must match exactly, incl. trailing spaces)")
    print("  403800 = service is on, this token lacks the capability.")
    print("           If it fails on EVERY datasource, suspect the site")
    print("           role, not a per-datasource grant: API Access is a")
    print("           publish-tier capability and a Viewer licence caps it.")
    print("  404    = service not enabled on this site at all")
    print("  0      = never reached the server (VPN / DNS / TLS)")
