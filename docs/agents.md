---
type: Guide
title: Connect an agent
description: Give a Model Context Protocol client access to text, syntax, and semantic search over standard input and output.
tags: [mcp, agents, tools]
---

# Connect an agent

Choose a [private cache](indexes.md#choose-a-private-cache) in the environment that starts the server.
A search can build indexes with data from ignored files. Restart the server to apply changed settings.
To skip disk indexes during searches, set [NG_NO_INDEX](indexes.md#ng_no_index).

Start `ng mcp` in the directory the agent should search. A client that reads an
`mcpServers` object can start it with this configuration if `ng` appears on the client’s search path.

```json
{
  "mcpServers": {
    "ng": { "command": "ng", "args": ["mcp"] }
  }
}
```

The client sends one `JSON-RPC` message per line. It should see `search`, `grep`, and `ast` in
`tools/list`. That response supplies the input schema of each tool.
If the client reports a missing executable, check the path in the environment that starts the client.

## Choose a tool

| Tool | Required string | Use it for |
| --- | --- | --- |
| `search` | `query` | Passages that answer a question. Supply candidate names in `names`, one per line. |
| `grep` | `pattern` | A regular expression or, with `fixed_strings` set to true, literal text |
| `ast` | `pattern` | A code pattern, with an optional language in `lang` |

With the server in the [tutorial directory](first-search.md), these parameters for
`tools/call` find the Rust call on line 3.

```json
{
  "name": "ast",
  "arguments": { "pattern": "charge($A)", "lang": "rust", "path": "shop.rs" }
}
```

A relative `path` starts at the server’s working directory. The directory sets the default search scope.
For `search`, supply a directory.
The process can read other paths its user can read. Limit filesystem access before connecting an untrusted client.
A client can send matching source text to a remote model.

## Check for truncation

The server limits output from `grep` and `ast` to 1,000 lines or 1 MiB and reports truncation.
Use `max_results` for a different line limit on `grep`. Up to 16 KiB of warnings follow the results.
Narrow the path or pattern before treating a list as complete.

The server can run four child processes at a time. It keeps up to three semantic indexes open
and checks for edits on each call. Send `notifications/cancelled` with the request ID to cancel a call.
