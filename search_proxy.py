"""An MCP server that hides another server's tools behind search_tools and call_tool."""
import json, math, re, subprocess, sys
from collections import Counter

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

STOP = set("a an and as at by do for from i in into is it me my of on or s that the this to what who with".split())
SYNONYMS = {w: words.split() for w, words in {
    "add": "create append", "make": "create", "new": "create", "remove": "delete", "erase": "delete",
    "edit": "update patch", "change": "update patch", "rename": "update patch", "write": "update append",
    "find": "search", "look": "search", "locate": "search",
    "discussion": "comment", "column": "property", "table": "database data source", "paragraph": "block",
    "read": "retrieve get", "show": "retrieve get", "view": "retrieve get", "member": "user", "people": "user"}.items()}

def tokens(value):
    words = re.findall(r"[a-z0-9]+", value.lower().replace("_", " "))
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words if w not in STOP]

# One bag of words per tool. A word in the name counts three times.
docs = {n: Counter(tokens(n) * 3 + tokens(t.get("description", "") + " " + " ".join(t.get("inputSchema", {}).get("properties", {}))))
        for n, t in catalog.items()}
average = sum(sum(d.values()) for d in docs.values()) / max(len(docs), 1)
seen_in = Counter(w for d in docs.values() for w in d)

def search(query, limit=3):
    """Rank tools with BM25: rare words weigh more, and long descriptions do not win by length."""
    weights = {}
    for w in tokens(query):
        weights[w] = 1.0
        for other in SYNONYMS.get(w, []):
            weights.setdefault(other, 0.7)
    def score(name):
        d = docs[name]
        length = 1.2 * (0.25 + 0.75 * sum(d.values()) / average)
        return sum(k * math.log(1 + (len(docs) - seen_in[w] + 0.5) / (seen_in[w] + 0.5)) * d[w] * 2.2 / (d[w] + length)
                   for w, k in weights.items() if w in d)
    scores = {n: score(n) for n in catalog}
    hits = sorted((n for n in catalog if scores[n]), key=scores.get, reverse=True)[:limit]
    return [{k: catalog[n].get(k) for k in ("name", "description", "inputSchema")} for n in hits]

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
