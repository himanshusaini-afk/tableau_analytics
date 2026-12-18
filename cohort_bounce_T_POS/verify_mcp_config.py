"""
Start the LOCAL patched MCP server exactly as mcp.json.proposed would, and
verify: which tools register, that get-view-data returns the real matrix, and
whether scoping (INCLUDE_VIEW_IDS) behaves.
"""
import json
import os
import subprocess
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(HERE, "mcp", "node_modules", "@tableau",
                     "mcp-server", "build", "index.js")
VIEW_ID = "5189a1d3-b8ce-4b91-8abb-b114a711b2b7"
OTHER_VIEW = "5b2107bf-18d4-4379-bccd-57c299467544"   # Lead Source Wise POS
ENV_PATH = os.path.join(os.path.dirname(HERE), ".env")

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

ENV = {
    **os.environ,
    "SERVER": "https://reports.dmifinance.in",
    "SITE_NAME": "dmi",
    "AUTH": "pat",
    "PAT_NAME": pat_name,
    "PAT_VALUE": pat_secret,
    "TRANSPORT": "stdio",
    "INCLUDE_TOOLS": ("list-views,get-view,get-view-data,get-view-image,"
                      "list-datasources,get-datasource-metadata,"
                      "query-datasource,list-custom-views,get-custom-view-data"),
    "MAX_RESULT_LIMIT": "5000",
    "INCLUDE_WORKBOOK_IDS": "90e43e85-2281-4f43-8c0f-e9d8ffec5375",
    "INCLUDE_VIEW_IDS": VIEW_ID,
    "INCLUDE_DATASOURCE_IDS": "b7ed3aca-b9d9-474f-bc53-2e1e988be211",
    "LOG_LEVEL": "error",
    "DEFAULT_NOTIFICATION_LEVEL": "error",
    "TELEMETRY_PROVIDER": "noop",
}

MSGS = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize",
     "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "verify", "version": "0"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
     "params": {"name": "get-view-data", "arguments": {"viewId": VIEW_ID}}},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
     "params": {"name": "get-view-data", "arguments": {"viewId": OTHER_VIEW}}},
    {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
     "params": {"name": "query-datasource", "arguments": {
         "datasourceLuid": "b7ed3aca-b9d9-474f-bc53-2e1e988be211",
         "query": {"fields": [{"fieldCaption": "Cohort"}]}}}},
]

print(f"entry: {ENTRY}")
print(f"exists: {os.path.exists(ENTRY)}")
feat = os.path.join(os.path.dirname(ENTRY), "features.json")
print(f"view-all-data flag: {json.load(open(feat))['view-all-data']}\n")

p = subprocess.Popen(["node", ENTRY], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     text=True, env=ENV, bufsize=1)
lines: list[str] = []
threading.Thread(target=lambda: [lines.append(l) for l in p.stdout],
                 daemon=True).start()

for m in MSGS:
    p.stdin.write(json.dumps(m) + "\n")
    p.stdin.flush()
    time.sleep(1.2)

deadline = time.time() + 240
while time.time() < deadline:
    if any('"id":5' in l.replace(" ", "") for l in lines):
        break
    time.sleep(1.5)
time.sleep(2)
try:
    p.stdin.close()
    p.terminate()
    p.wait(timeout=10)
except Exception:
    p.kill()

W = 80
responses = {}
for l in lines:
    l = l.strip()
    if not l.startswith("{"):
        continue
    try:
        m = json.loads(l)
    except Exception:
        continue
    if "id" in m:
        responses[m["id"]] = m

print("=" * W)
print("TOOLS REGISTERED")
print("=" * W)
tools = responses.get(2, {}).get("result", {}).get("tools", [])
for t in tools:
    props = list(t.get("inputSchema", {}).get("properties", {}).keys())
    print(f"  {t['name']:<28} args={props}")

for rid, label in ((3, "get-view-data on Cohort Wise Bounce (IN scope)"),
                   (4, "get-view-data on another view (OUT of scope)"),
                   (5, "query-datasource (needs VDS permission)")):
    print("\n" + "=" * W)
    print(f"id={rid}  {label}")
    print("=" * W)
    m = responses.get(rid)
    if not m:
        print("  no response")
        continue
    if m.get("error"):
        print(f"  JSON-RPC error: {str(m['error'])[:260]}")
        continue
    res = m.get("result", {})
    content = res.get("content", [])
    txt = content[0].get("text", "") if content else ""
    print(f"  isError={res.get('isError')}  chars={len(txt)}")
    try:
        data = json.loads(txt)
        if isinstance(data, list):
            for sh in data:
                if isinstance(sh, dict) and sh.get("sheetName"):
                    print(f"    {sh['sheetName']:<24} "
                          f"cols={len(sh.get('columns') or []):>3} "
                          f"rows={len(sh.get('rows') or []):>4}")
            tgt = next((x for x in data if isinstance(x, dict)
                        and x.get("sheetName", "").strip() == "Cohortwise POS T"), None)
            if tgt and tgt.get("rows"):
                print(f"\n    sample row: {tgt['rows'][0][:6]}")
        else:
            print(f"    {txt[:300]}")
    except Exception:
        print(f"    {txt[:300]}")
