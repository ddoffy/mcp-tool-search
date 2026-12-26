"""Compare input tokens for three ways of giving Claude Code the tools of GitHub's MCP server.

Needs the claude CLI (signed in) and podman or docker. It makes paid model requests.
Usage: python3 benchmark.py [model] [runs]
"""
import concurrent.futures, json, os, shutil, subprocess, sys, tempfile

MODEL = sys.argv[1] if len(sys.argv) > 1 else "claude-sonnet-5-6"
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = shutil.which("podman") or shutil.which("docker") or sys.exit("podman or docker is needed")
# No network and a dummy token: the GitHub call always fails, so nothing real is touched.
SERVER = [ENGINE, "run", "-i", "--rm", "--network", "none", "-e", "GITHUB_PERSONAL_ACCESS_TOKEN=ghp_dummy",
          "ghcr.io/github/github-mcp-server:latest", "stdio"]
PROXY = [sys.executable, os.path.join(HERE, "search_proxy.py"), *SERVER]
IDLE = "Reply with OK."
TASK = "Use the GitHub tools to list the open issues of octo/demo. Try once. If it fails, reply FAILED and stop."
SETUPS = {"no server": (None, "false"), "all tools listed": (SERVER, "false"),
          "search in the client": (SERVER, "true"), "search in the server": (PROXY, "false")}

def run(job):
    setup, prompt, _ = job
    command, client_search = SETUPS[setup]
    servers = {"github": {"command": command[0], "args": command[1:]}} if command else {}
    with tempfile.TemporaryDirectory() as folder:
        config = os.path.join(folder, "mcp.json")
        with open(config, "w") as f:
            json.dump({"mcpServers": servers}, f)
        p = subprocess.run(
            ["claude", "-p", prompt, "--tools", "Bash,ToolSearch" if prompt == IDLE else "ToolSearch",
             "--allowedTools", "mcp__github", "--strict-mcp-config", "--mcp-config", config, "--system-prompt", "Be brief.",
             "--setting-sources", "", "--no-session-persistence", "--model", MODEL, "--output-format", "stream-json", "--verbose"],
            cwd=folder, env={**os.environ, "ENABLE_TOOL_SEARCH": client_search},
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    requests, seconds = {}, 0
    for event in map(json.loads, p.stdout.splitlines()):
        if event["type"] == "assistant":
            u = event["message"]["usage"]
            requests[event["message"]["id"]] = u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"]
        elif event["type"] == "result":
            seconds = event["duration_ms"] / 1000
    return sum(requests.values()), len(requests), seconds

jobs = [(s, p, k) for s in SETUPS for p in (IDLE, TASK) if SETUPS[s][0] or p == IDLE for k in range(RUNS)]
with concurrent.futures.ThreadPoolExecutor(6) as pool:
    results = dict(zip(jobs, pool.map(run, jobs)))
mean = lambda s, p, i: sum(results[s, p, k][i] for k in range(RUNS)) / RUNS
base = mean("no server", IDLE, 0)
print(f"{MODEL}, average of {RUNS} runs\n{'setup':22}{'extra, idle':>12}{'task total':>12}{'requests':>10}{'seconds':>9}")
for s in list(SETUPS)[1:]:
    print(f"{s:22}{mean(s, IDLE, 0) - base:12.0f}{mean(s, TASK, 0):12.0f}{mean(s, TASK, 1):10.1f}{mean(s, TASK, 2):9.1f}")
