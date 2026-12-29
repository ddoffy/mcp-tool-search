# mcp-tool-search

An experiment: put a search tool in front of an MCP server, so an agent does not have to read every tool
definition before it reads your request.

`search_proxy.py` starts another MCP server, reads its tool list, and shows the client only two tools:

- `search_tools(query, limit)` returns the matching tools with their descriptions and parameters.
- `call_tool(name, arguments)` runs one of them on the wrapped server.

It is the test code behind [Add a search tool to your MCP server](https://ddoffy.org/search-tools-before-loading-them/).

## Results

GitHub's official MCP server (48 tools), Claude Code, Claude Sonnet 5.6, December 2026, average of three runs:

| Setup | Extra tokens, no tool used | Input tokens, whole task | Requests |
|---|---|---|---|
| All tools listed | 21,266 | 44,727 | 2 |
| Search in the client | 1,866 | 10,807 | 3 |
| Search in the server | 227 | about 7,200 | 3 |

The task was simple, and the GitHub call failed on purpose: the server had no network and a dummy token.
Results can vary by a few tokens between runs, and will change as the server and the client change.

## Use

Python 3, no packages. Put the proxy in front of the command that starts your server:

```json
{
  "mcpServers": {
    "github": {
      "command": "python3",
      "args": ["/path/to/search_proxy.py", "your-mcp-server", "its", "arguments"]
    }
  }
}
```

The description of `search_tools` mentions GitHub. Change it to describe your own server, because it is all the
agent sees before it searches.

```sh
python3 -m unittest            # tests, no network needed
python3 eval/run.py            # how often search_tools finds the right Notion tool
python3 benchmark.py           # needs the claude CLI and podman or docker; makes paid model requests
```

## Limits

This is test code, not a finished product.

- **Permissions:** the client sees only `call_tool`. Allowing it allows every tool of the wrapped server, including
  the ones that write or delete. Use a read-only server or token.
- It supports tools over standard input and output only: no resources, prompts, notifications or HTTP.
- It handles one call at a time, and reads the tool list once at startup.
- The search ranks tools by words (BM25) with a short built-in list of English synonyms. A request worded another way can still miss.
