"""
Re-check what this PAT can do, after a site-role change.

Read-only throughout: sign in, GET metadata, POST VizQL Data Service queries
(which only read), and GET /allData with filter parameters. Nothing is
published, updated or deleted.

Answers two separate questions that are easy to conflate:

  1. Does VizQL Data Service work now?  That is a PERMISSION question. A
     Viewer PAT previously got 403800 on every datasource on the site. VDS is
     the route to arbitrary slicing by any field in the datasource.

  2. Do vf_ filters reach the dashboard's inner worksheets?  That is a
     WORKBOOK DESIGN question, not a permission one. The filter containers on
     this dashboard were never wired to propagate into the matrix worksheets,
     so no amount of site role will change it. Tested anyway, by md5, because
     assuming is how the first round of this went wrong.

Usage:  ../.venv/bin/python recheck_access.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.parse

import tpos

SERVER = tpos.SERVER
DS_TARGET = tpos.DS_LUID
W = 78


def rule(title: str) -> None:
    print("\n" + "=" * W)
    print(title)
    print("=" * W)


def vds(token: str, path: str, body: dict) -> tuple[int, dict]:
    status, raw, _ = tpos._http(
        "POST", f"{SERVER}/api/v1/vizql-data-service/{path}", token,
        body=body, accept="application/json")
    try:
        return status, json.loads(raw)
    except Exception:                                         # noqa: BLE001
        return status, {"raw": raw[:300].decode("utf-8", "replace")}


def verdict(status: int, payload: dict) -> str:
    code = str(payload.get("errorCode", ""))
    if status == 200:
        return "OK - VDS works for this token"
    if code == "403800":
        return "DENIED - token lacks the API Access capability"
    if code == "400803":
        return "ACCESS FINE - field name wrong, not a permission problem"
    if status == 404:
        return "NOT FOUND - datasource not reachable by this token"
    return f"HTTP {status} {code}".strip()


def main() -> int:
    with tpos.Session() as s:
        # ---------------------------------------------------- identity
        rule("A. Who is this token, and what role does it hold now?")
        status, raw, _ = tpos._http(
            "GET", f"{s.base}/users/{s.user}", s.token,
            accept="application/json")
        user = json.loads(raw).get("user", {}) if status == 200 else {}
        print(f"  name        {user.get('name', '?')}")
        print(f"  site role   {user.get('siteRole', '?')}")
        print(f"  publishing  {user.get('authSetting', '?')}")

        # ------------------------------------------------ VDS on target
        rule("B. VizQL Data Service on 'Bounce Report' (the slicing route)")
        probes = [
            ("read-metadata", {"datasource": {"datasourceLuid": DS_TARGET}}),
            ("list-supported-functions",
             {"datasource": {"datasourceLuid": DS_TARGET}}),
        ]
        captions: dict[str, str] = {}
        for path, body in probes:
            status, payload = vds(s.token, path, body)
            print(f"  {path:26} HTTP {status:3}  {verdict(status, payload)}")
            if path == "read-metadata" and status == 200:
                captions = {f["fieldCaption"].strip(): f["fieldCaption"]
                            for f in payload.get("data", [])
                            if f.get("fieldCaption")}

        if captions:
            print(f"\n  {len(captions)} fields exposed by the datasource:")
            for name in sorted(captions)[:40]:
                raw_name = captions[name]
                flag = "  <- has stray whitespace" if raw_name != name else ""
                print(f"    {raw_name!r}{flag}")

        # real query, using exact captions when we have them
        def cap(name: str) -> str:
            return captions.get(name, name)

        status, payload = vds(s.token, "query-datasource", {
            "datasource": {"datasourceLuid": DS_TARGET},
            "query": {"fields": [{"fieldCaption": cap("Cohort")},
                                 {"fieldCaption": cap("MOB")}]}})
        print(f"\n  query-datasource           HTTP {status:3}  "
              f"{verdict(status, payload)}")
        if status == 200:
            rows = payload.get("data", [])
            print(f"    returned {len(rows)} rows; first: {rows[:2]}")
        else:
            print(f"    {str(payload)[:220]}")

        # ------------------------------------- VDS across all datasources
        rule("C. VDS across every datasource this token can see")
        status, raw, _ = tpos._http(
            "GET", f"{s.base}/datasources?pageSize=200", s.token,
            accept="application/json")
        items = []
        if status == 200:
            got = json.loads(raw).get("datasources", {}).get("datasource", [])
            items = [got] if isinstance(got, dict) else got
        ok = denied = other = 0
        for ds in items:
            st, pl = vds(s.token, "read-metadata",
                         {"datasource": {"datasourceLuid": ds["id"]}})
            if st == 200:
                ok += 1
                mark = " <-- TARGET" if ds["id"] == DS_TARGET else ""
                print(f"  OK      {ds.get('name', '?')[:48]:50}{mark}")
            elif str(pl.get("errorCode", "")) == "403800":
                denied += 1
            else:
                other += 1
        print(f"\n  {len(items)} datasources visible: "
              f"{ok} readable, {denied} denied (403800), {other} other")

        # ----------------------------------------- vf_ filter propagation
        rule("D. Do vf_ filters reach 'Cohortwise POS T'? (design, not role)")

        def sheet_md5(filters: dict) -> tuple[str, int]:
            params = {"maxAge": "1"}
            for k, v in filters.items():
                params[k if k.startswith("vf_") else f"vf_{k}"] = v
            url = (f"{s.base}/views/{tpos.VIEW_ID}/allData?"
                   + urllib.parse.urlencode(params))
            st, body, _ = tpos._http("GET", url, s.token)
            if st != 200:
                return f"HTTP {st}", 0
            parts = tpos._split_multipart(body)
            text = parts.get("Cohortwise POS T", "")
            rows = max(0, len([l for l in text.splitlines() if l.strip()]) - 1)
            return hashlib.md5(text.encode()).hexdigest()[:12], rows

        base_md5, base_rows = sheet_md5({})
        print(f"  {'filter':38} {'md5':>14} {'rows':>6}  effect")
        print(f"  {'(none)':38} {base_md5:>14} {base_rows:>6}  baseline")
        for label, filters in (
            ("vf_Cohort=01-2026", {"Cohort": "01-2026"}),
            ("vf_Partner Name=Samsung Mobility", {"Partner Name": "Samsung Mobility"}),
            ("vf_Bounce Flag=T", {"Bounce Flag": "T"}),
            ("vf_NACH Status=Active", {"NACH Status": "Active"}),
            ("vf_Select View=POS", {"Select View": "POS"}),
        ):
            md5, rows = sheet_md5(filters)
            effect = "NO EFFECT" if md5 == base_md5 else "CHANGED THE DATA"
            print(f"  {label:38} {md5:>14} {rows:>6}  {effect}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
