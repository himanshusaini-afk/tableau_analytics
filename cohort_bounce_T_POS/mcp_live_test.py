"""
Call the REAL MCP server over stdio and ask get-view-data for our dashboard.

Run twice: with the 'view-all-data' feature flag off (default) and on, to show
exactly what MCP hands back in each case. Backs up and restores features.json.
"""
import json
import os
import shutil
import subprocess
import sys
import time

VIEW_ID = "5189a1d3-b8ce-4b91-8abb-b114a711b2b7"
ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), ".env")

# locate the npx-cached bundle
import glob
cands = glob.glob(os.path.expanduser(
    "~/.npm/_npx/*/node_modules/@tableau/mcp-server"))
if not cands:
    sys.exit("mcp-server bundle not found")
BUNDLE = cands[0]
FEATURES = os.path.join(BUNDLE, "build", "features.json")
BACKUP = FEATURES + ".orig"

pat_name = pat_secret = None
with open(ENV_PATH) as fh:
    for line in fh:
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        if k.strip().lower() == "token name":
            pat_name = v.strip()
        elif k.strip().lower() == "secret":
            pat_secret = v.strip()


def set_flag(value: bool):
    with open(FEATURES) as fh:
        d = json.load(fh)
    d["view-all-data"] = value
    with open(FEATURES, "w") as fh:
        json.dump(d, fh, indent=2)


def call_mcp(label):
    env = {
        **os.environ,
        "SERVER": "https://reports.dmifinance.in",
        "SITE_NAME": "dmi",
        "AUTH": "pat",
        "PAT_NAME": pat_name,
        "PAT_VALUE": pat_secret,
        "TRANSPORT": "stdio",
        "INCLUDE_TOOLS": "get-view-data,get-view,list-views",
        "MAX_RESULT_LIMIT": "500",
        "LOG_LEVEL": "error",
        "DEFAULT_NOTIFICATION_LEVEL": "error",
        "TELEMETRY_PROVIDER": "noop",
    }
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "probe", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "get-view-data",
                    "arguments": {"viewId": VIEW_ID}}},
    ]
    print("=" * 80)
    print(f"MCP CALL — {label}")
    print("=" * 80)
    p = subprocess.Popen(
        ["npx", "-y", "@tableau/mcp-server@latest"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, env=env, bufsize=1)

    import threading
    out_lines: list[str] = []

    def reader():
        for ln in p.stdout:
            out_lines.append(ln)

    threading.Thread(target=reader, daemon=True).start()

    for m in msgs:
        p.stdin.write(json.dumps(m) + "\n")
        p.stdin.flush()
        time.sleep(1.0)

    # wait for the id=3 response, up to 180s
    deadline = time.time() + 180
    while time.time() < deadline:
        if any('"id":3' in l.replace(" ", "") for l in out_lines):
            break
        time.sleep(1.0)
    time.sleep(2)
    try:
        p.stdin.close()
        p.terminate()
        p.wait(timeout=15)
    except Exception:
        p.kill()
    stderr_tail = p.stderr.read()[-800:] if p.stderr else ""

    for line in out_lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            m = json.loads(line)
        except Exception:
            continue
        if m.get("id") == 2:
            names = [t["name"] for t in m.get("result", {}).get("tools", [])]
            print(f"  tools registered: {names}")
            for t in m.get("result", {}).get("tools", []):
                if t["name"] == "get-view-data":
                    props = list(t.get("inputSchema", {})
                                 .get("properties", {}).keys())
                    print(f"  get-view-data accepts: {props}")
        if m.get("id") == 3:
            res = m.get("result", {})
            if m.get("error"):
                print(f"  ERROR: {str(m['error'])[:300]}")
                continue
            content = res.get("content", [])
            print(f"  isError={res.get('isError')}  content parts={len(content)}")
            for c in content[:1]:
                txt = c.get("text", "")
                print(f"  returned {len(txt)} chars of {c.get('type')}")
                print("  " + "-" * 76)
                # try to pretty-print the structure
                try:
                    data = json.loads(txt)
                    if isinstance(data, list):
                        print(f"  {len(data)} sheet object(s):")
                        for sh in data:
                            if not isinstance(sh, dict):
                                continue
                            print(f"    sheetName={sh.get('sheetName')!r} "
                                  f"status={sh.get('sheetStatus')} "
                                  f"cols={len(sh.get('columns') or [])} "
                                  f"rows={len(sh.get('rows') or [])}")
                        tgt = next((s for s in data if isinstance(s, dict)
                                    and s.get("sheetName", "").strip()
                                    == "Cohortwise POS T"), None)
                        if tgt:
                            print(f"\n    >>> Cohortwise POS T")
                            print(f"    columns: {tgt.get('columns')}")
                            for r in (tgt.get("rows") or [])[:4]:
                                print(f"    {r}")
                    else:
                        print("  " + txt[:600])
                except Exception:
                    print("  " + repr(txt[:600]))
                print("  " + "-" * 76)
    if not any('"id":3' in l.replace(" ", "") for l in out_lines):
        print("  no tools/call response received")
        if stderr_tail:
            print(f"  stderr tail: {stderr_tail}")


shutil.copy2(FEATURES, BACKUP)
try:
    set_flag(False)
    call_mcp("view-all-data = FALSE  (shipped default)")
    set_flag(True)
    call_mcp("view-all-data = TRUE")
finally:
    shutil.move(BACKUP, FEATURES)
    with open(FEATURES) as fh:
        print(f"\nfeatures.json restored; view-all-data = "
              f"{json.load(fh)['view-all-data']}")
