"""Single focused check: does get-view-data return the matrix via the local config?"""
import json
import os
import subprocess
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(HERE, "mcp", "node_modules", "@tableau",
                     "mcp-server", "build", "index.js")
VIEW_ID = "5189a1d3-b8ce-4b91-8abb-b114a711b2b7"

pat_name = pat_secret = None
with open(os.path.join(os.path.dirname(HERE), ".env")) as fh:
    for line in fh:
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        if k.strip().lower() == "token name":
            pat_name = v.strip()
        elif k.strip().lower() == "secret":
            pat_secret = v.strip()

ENV = {**os.environ,
       "SERVER": "https://reports.dmifinance.in", "SITE_NAME": "dmi",
       "AUTH": "pat", "PAT_NAME": pat_name, "PAT_VALUE": pat_secret,
       "TRANSPORT": "stdio",
       "INCLUDE_TOOLS": "get-view-data,get-view,list-views",
       "MAX_RESULT_LIMIT": "5000",
       "INCLUDE_VIEW_IDS": VIEW_ID,
       "LOG_LEVEL": "error", "DEFAULT_NOTIFICATION_LEVEL": "error",
       "TELEMETRY_PROVIDER": "noop"}

p = subprocess.Popen(["node", ENTRY], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     text=True, env=ENV, bufsize=1)
lines: list[str] = []
threading.Thread(target=lambda: [lines.append(l) for l in p.stdout],
                 daemon=True).start()

for m in ({"jsonrpc": "2.0", "id": 1, "method": "initialize",
           "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                      "clientInfo": {"name": "v", "version": "0"}}},
          {"jsonrpc": "2.0", "method": "notifications/initialized"},
          {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
           "params": {"name": "get-view-data",
                      "arguments": {"viewId": VIEW_ID}}}):
    p.stdin.write(json.dumps(m) + "\n")
    p.stdin.flush()
    time.sleep(1.5)

print("waiting for get-view-data (up to 300s)...")
deadline = time.time() + 300
while time.time() < deadline:
    if any('"id":9' in l.replace(" ", "") for l in lines):
        print(f"  response after ~{int(300 - (deadline - time.time()))}s")
        break
    time.sleep(2)
time.sleep(1)
try:
    p.stdin.close(); p.terminate(); p.wait(timeout=10)
except Exception:
    p.kill()

W = 78
for l in lines:
    l = l.strip()
    if not l.startswith("{"):
        continue
    try:
        m = json.loads(l)
    except Exception:
        continue
    if m.get("id") != 9:
        continue
    res = m.get("result", {})
    txt = (res.get("content") or [{}])[0].get("text", "")
    print("=" * W)
    print(f"get-view-data  isError={res.get('isError')}  chars={len(txt)}")
    print("=" * W)
    data = json.loads(txt)
    for sh in data:
        print(f"  {sh.get('sheetName'):<24} status={sh.get('sheetStatus')} "
              f"cols={len(sh.get('columns') or []):>3} "
              f"rows={len(sh.get('rows') or []):>4}")
    tgt = next((x for x in data
                if x.get("sheetName", "").strip() == "Cohortwise POS T"), None)
    if tgt:
        print(f"\n  columns: {tgt['columns'][:6]} ...")
        print("\n  first 3 rows (Cohort, MOB, Bounce%):")
        for r in tgt["rows"][:3]:
            print(f"    {r[0]:<9} MOB {r[1]:<3} {r[2]}")
        last = tgt["rows"][-1]
        print(f"  last row : {last[0]} MOB {last[1]} {last[2]}")
        print(f"\n  => {len(tgt['rows'])} rows of the T POS matrix, through MCP.")
