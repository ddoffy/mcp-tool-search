"""Score search_tools on real requests: is an expected tool in the top 3?  Run: python3 eval/run.py"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVE = r'''
import json, sys
tools = json.load(open(sys.argv[1]))
for line in sys.stdin:
    m = json.loads(line)
    if "id" in m:
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": tools} if m["method"] == "tools/list" else {}}), flush=True)
'''

sets = json.load(open(os.path.join(HERE, "requests.json")))
cases = [(name, q, want) for name, group in sets.items() for q, want in group]
calls = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "search_tools", "arguments": {"query": q}}}) + "\n"
                for i, (_, q, _) in enumerate(cases))
proxy = os.path.join(HERE, "..", "search_proxy.py")
out = subprocess.run([sys.executable, proxy, sys.executable, "-c", SERVE, os.path.join(HERE, "notion_tools.json")],
                     input=calls, capture_output=True, text=True, timeout=60, check=True).stdout.splitlines()
found = [[t["name"] for t in json.loads(json.loads(line)["result"]["content"][0]["text"])] for line in out]
for name in sets:
    rows = [(q, want, got) for (n, q, want), got in zip(cases, found) if n == name]
    top3 = sum(bool(set(w) & set(g)) for _, w, g in rows)
    top1 = sum(bool(g) and g[0] in w for _, w, g in rows)
    print(f"{name}: top 3 {top3}/{len(rows)}, first {top1}/{len(rows)}")
    for q, want, got in rows:
        if not set(want) & set(got):
            print(f"  miss {q!r}: got {got}")
