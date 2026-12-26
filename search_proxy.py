"""An MCP server that hides another server's tools behind search_tools and call_tool."""
import json, re, subprocess, sys

child = subprocess.Popen(sys.argv[1:], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
next_id = 0

def ask(method, params):
    global next_id
    next_id += 1
    child.stdin.write(json.dumps({"jsonrpc": "2.0", "id": next_id, "method": method, "params": params}) + "\n")
    child.stdin.flush()
    for line in child.stdout:
        reply = json.loads(line)
        if reply.get("id") == next_id and "method" not in reply:
            return reply
    raise RuntimeError("the wrapped server stopped")

ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "search-proxy", "version": "0.1"}})
child.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
child.stdin.flush()
catalog, cursor = {}, None
while True:
    page = ask("tools/list", {"cursor": cursor} if cursor else {})["result"]
    catalog.update({t["name"]: t for t in page["tools"]})
    cursor = page.get("nextCursor")
    if not cursor:
        break

TOOLS = [
    {"name": "search_tools",
     "description": "Find GitHub tools (issues, pull requests, repositories, files, releases). Returns names, descriptions and parameters.",
     "inputSchema": {"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 3}}}},
    {"name": "call_tool",
     "description": "Call a tool found with search_tools.",
     "inputSchema": {"type": "object", "required": ["name", "arguments"], "properties": {"name": {"type": "string"}, "arguments": {"type": "object"}}}},
]

def search(query, limit=3):
    words = re.findall(r"[a-z0-9]+", query.lower())
    def score(t):
        name, text = t["name"].lower(), t.get("description", "").lower()
        return sum(3 * (w in name) + (w in text) for w in words)
    hits = sorted((t for t in catalog.values() if score(t)), key=score, reverse=True)[:limit]
    return [{k: t.get(k) for k in ("name", "description", "inputSchema")} for t in hits]

def text(value, error=False):
    return {"content": [{"type": "text", "text": value}], "isError": error}

for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg or "method" not in msg:
        continue
    out = {"jsonrpc": "2.0", "id": msg["id"]}
    method, params = msg["method"], msg.get("params", {})
    if method == "initialize":
        out["result"] = {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "search-proxy", "version": "0.1"}}
    elif method == "tools/list":
        out["result"] = {"tools": TOOLS}
    elif method == "ping":
        out["result"] = {}
    elif method == "tools/call":
        name, args = params["name"], params.get("arguments", {})
        if name == "search_tools":
            out["result"] = text(json.dumps(search(args["query"], args.get("limit", 3)), separators=(",", ":")))
        elif name == "call_tool" and args.get("name") in catalog:
            reply = ask("tools/call", {"name": args["name"], "arguments": args.get("arguments", {})})
            out["result"] = reply.get("result") or text(json.dumps(reply.get("error")), True)
        else:
            out["result"] = text("Unknown tool. Use search_tools first.", True)
    else:
        out["error"] = {"code": -32601, "message": "Method not found"}
    print(json.dumps(out), flush=True)
