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

## Cancel a call

Send a `notifications/cancelled` notification with the original request ID in `params.requestId`.
Keep the ID type. For a request with `"id": 7`, send this line without an ID of its own.

```json
{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":7}}
```

- With a usable semantic index, the server can answer `search` directly. It sends the result before reading
  the next message. A cancellation on the next line can arrive too late to stop a direct result.
- Without a usable index, `search` runs in a child process. These searches share four slots with `grep` and `ast`.
  Further child calls wait. If the server processes the cancellation while a child call waits or runs,
  it removes the call from the queue or stops the child. The server doesn’t reply to that call.

Keep reading replies for other calls. Match each by ID and discard any result you no longer need.
A child can also finish before the server processes the cancellation.

Each `search` checks for edits. The server keeps up to three search scopes open for reuse.
Changing the directory or the `hidden` setting selects a different scope.
Setting [NG_NO_INDEX](indexes.md#ng_no_index) to any value, even `0`, sends `search` to a child
that skips the stored index and prevents automatic builds.
