"""Run with: python3 -m unittest"""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE = r'''
import json, sys
TOOLS = [{"name": n, "description": d, "inputSchema": {"type": "object"}} for n, d in
         [("list_issues", "List issues"), ("get_file", "Read a file"), ("create_issue", "Open an issue")]]
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "tools/list":
        first = not m["params"].get("cursor")
        r = {"tools": TOOLS[:2], "nextCursor": "2"} if first else {"tools": TOOLS[2:]}
    elif m["method"] == "tools/call": r = {"content": [{"type": "text", "text": json.dumps(m["params"])}]}
    else: r = {}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
'''

class ProxyTest(unittest.TestCase):
    def talk(self, *calls):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "fake_server.py")
            with open(fake, "w") as f:
                f.write(FAKE)
            lines = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n" for i, (m, p) in enumerate(calls))
            out = subprocess.run([sys.executable, os.path.join(HERE, "search_proxy.py"), sys.executable, fake],
                                 input=lines, capture_output=True, text=True, timeout=20)
        return [json.loads(l)["result"] for l in out.stdout.splitlines()]

    def call(self, name, args):
        return self.talk(("tools/call", {"name": name, "arguments": args}))[0]

    def test_lists_only_two_tools(self):
        tools = self.talk(("tools/list", {}))[0]["tools"]
        self.assertEqual([t["name"] for t in tools], ["search_tools", "call_tool"])

    def test_search_ranks_and_reads_every_page(self):
        text = self.call("search_tools", {"query": "create issue"})["content"][0]["text"]
        self.assertEqual([t["name"] for t in json.loads(text)], ["create_issue", "list_issues"])

    def test_call_is_passed_through(self):
        text = self.call("call_tool", {"name": "get_file", "arguments": {"path": "a"}})["content"][0]["text"]
        self.assertEqual(json.loads(text), {"name": "get_file", "arguments": {"path": "a"}})

    def test_unknown_tool_is_an_error(self):
        self.assertTrue(self.call("call_tool", {"name": "nope", "arguments": {}})["isError"])

if __name__ == "__main__":
    unittest.main()
