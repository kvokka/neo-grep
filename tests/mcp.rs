//! `ng mcp`, driven as a client does. That it finds what `ng search` finds is tested in `search_index.rs`.

pub mod common;

use std::process::Command;
use std::time::Duration;

use common::{Fixture, Server, set_old};
use serde_json::{Value, json};

fn fixture(name: &str) -> Fixture {
    let f = Fixture::new(name);
    f.write(".git/HEAD", "ref: refs/heads/main\n")
        .write("src/shop.rs", "/// Adds the tax.\nfn total(price: u32) -> u32 {\n    round(price, 2)\n}\n")
        .write("src/shop.py", "def total(price):\n    return round(price, 2)\n")
        .write(".tools/total.py", "total = 1\n");
    f.index();
    f
}

/// Without the trace: the messages of a child process are in its answer.
fn command(f: &Fixture) -> Command {
    let mut command = f.command(env!("CARGO_BIN_EXE_ng"), "");
    command.env_remove("NG_TRACE");
    command
}

#[test]
fn a_client_gets_its_answers() {
    let f = fixture("mcp-protocol");
    let mut server = Server::start(command(&f));
    let initialize = |version: &str| json!({ "protocolVersion": version, "capabilities": {}, "clientInfo": {} });
    for (asked, given) in [("2025-06-18", "2025-06-18"), ("2025-11-25", "2025-11-25"), ("1900-01-01", "2025-11-25")] {
        let result = &server.ask("initialize", &initialize(asked))["result"];
        assert_eq!(result["protocolVersion"], given);
        assert_eq!((&result["capabilities"]["tools"], &result["serverInfo"]["name"]), (&json!({}), &json!("ng")));
    }
    // A notification has no answer: the next one is that of `ping`.
    server.send(r#"{"jsonrpc":"2.0","method":"notifications/initialized"}"#);
    assert_eq!(server.ask("ping", &Value::Null)["result"], json!({}));

    // The newer protocol has no handshake.
    let meta = |version: &str| json!({ "_meta": { "io.modelcontextprotocol/protocolVersion": version } });
    let found = server.ask("server/discover", &meta("2026-07-28"));
    assert_eq!(found["result"]["supportedVersions"][0], "2026-07-28");
    let refusal = server.ask("tools/list", &meta("1900-01-01"));
    assert_eq!(
        (&refusal["error"]["code"], &refusal["error"]["data"]["requested"]),
        (&json!(-32022), &json!("1900-01-01"))
    );

    let tools = server.ask("tools/list", &json!({}))["result"]["tools"].clone();
    let names: Vec<&str> = tools.as_array().unwrap().iter().map(|tool| tool["name"].as_str().unwrap()).collect();
    assert_eq!(names, ["search", "grep", "ast"]);
    assert_eq!(tools[0]["inputSchema"]["required"], json!(["query"]));
    assert_eq!(tools[1]["inputSchema"]["required"], json!(["pattern"]));
    assert_eq!(tools[1]["inputSchema"]["properties"]["context"]["type"], "integer");

    let code = |answer: Value| answer["error"]["code"].as_i64();
    assert_eq!(code(server.ask("resources/list", &json!({}))), Some(-32601));
    assert_eq!(code(server.ask("tools/call", &json!({ "name": "replace" }))), Some(-32602));
    for (line, expected) in [
        ("{\"id\": 1,", -32700),
        ("[]", -32600),
        ("{\"id\": 1}", -32600),
        ("\u{0}", -32700),
        (r#"{"jsonrpc":"1.0","id":1,"method":"ping"}"#, -32600),
        (r#"{"jsonrpc":"2.0","id":{},"method":"ping"}"#, -32600),
        (r#"{"jsonrpc":"2.0","id":null,"method":"ping"}"#, -32600),
        (r#"{"jsonrpc":"2.0","id":1,"method":"initialize","params":1}"#, -32602),
    ] {
        server.send(line);
        assert_eq!(code(server.read()), Some(expected), "{line}");
    }
    server.stop();
}

#[test]
fn every_tool_prints_what_its_command_prints() {
    let f = fixture("mcp-tools");
    f.index_all(); // the order of the files of a walk is not defined
    let mut server = Server::start(command(&f));
    let calls = [
        (json!({ "query": "tax of a price" }), vec!["search", "tax of a price"]),
        (json!({ "query": "--total", "k": 1, "hidden": true }), vec!["search", "-k1", "--hidden", "--", "--total"]),
        (
            json!({ "query": "what the state takes", "names": "tax\n--total" }),
            vec!["search", "--names", "tax\n--total", "what the state takes"],
        ),
        (json!({ "pattern": "total" }), vec!["grep", "total"]),
        (
            json!({ "pattern": "-> u32", "fixed_strings": true, "path": "src", "context": 1 }),
            vec!["grep", "-F", "-C1", "-e", "-> u32", "src"],
        ),
        (
            json!({ "pattern": "TOTAL", "ignore_case": true, "type": "py", "hidden": true }),
            vec!["grep", "-i", "-tpy", "--hidden", "TOTAL"],
        ),
        (json!({ "pattern": "pric", "word": true }), vec!["grep", "-w", "pric"]),
        (json!({ "pattern": "price", "glob": "*.rs", "count": true }), vec!["grep", "-c", "-g*.rs", "price"]),
        (
            json!({ "pattern": "tax.*\\nfn", "multiline": true, "files_with_matches": true }),
            vec!["grep", "-U", "-l", "tax.*\\nfn"],
        ),
        // What a model leaves out, it can fill in too.
        (json!({ "pattern": "total", "path": "", "glob": null, "count": false }), vec!["grep", "total"]),
        (json!({ "pattern": "round($A, $$$)" }), vec!["ast", "-p", "round($A, $$$)"]),
        (
            json!({ "pattern": "round($A, $$$)", "lang": "rust", "path": "src" }),
            vec!["ast", "-lrust", "-p", "round($A, $$$)", "src"],
        ),
    ];
    for (arguments, line) in calls {
        let printed = command(&f).args(&line).output().unwrap();
        let printed = String::from_utf8(printed.stdout).unwrap();
        let expected = if printed.is_empty() { "No matches".to_owned() } else { printed };
        assert_eq!(server.call(line[0], &arguments), (expected, false), "{line:?}");
    }

    let (text, failed) = server.call("grep", &json!({ "pattern": "^", "path": "src/shop.rs", "max_results": 2 }));
    assert!(
        !failed && text.starts_with("1:/// Adds the tax.\n2:fn total") && text.contains("cut after 2 lines"),
        "{text}"
    );
    assert!(
        !server.call("grep", &json!({ "pattern": "^", "path": "src/shop.rs", "max_results": 4 })).0.contains("cut")
    );
    // Three bytes for every invalid one, after the cut of what the child has printed.
    f.write("blob", [b"x".as_slice(), &vec![0xff; 600_000], b"\n"].concat());
    let (text, _) = server.call("grep", &json!({ "pattern": "x", "path": "blob", "glob": "blob" }));
    assert!(text.len() < (1 << 20) + 100 && text.contains("cut after 1 lines"), "{}", text.len());
    server.stop();
}

#[test]
fn an_error_tells_what_is_wrong() {
    let f = fixture("mcp-errors");
    let mut server = Server::start(command(&f));
    for (tool, arguments, expected) in [
        ("grep", json!({ "pattern": "(" }), "unclosed group"),
        ("grep", json!({ "pattern": "a", "type": "nonsense" }), "unknown file type"),
        ("grep", json!({ "pattern": "a", "path": "no/such/dir" }), "no/such/dir"),
        ("grep", json!({}), "`pattern` is missing"),
        ("grep", json!({ "pattern": "a", "regex": true }), "no argument `regex`, only pattern, path"),
        ("grep", json!({ "pattern": "a", "context": "two" }), "`context` must be a whole number"),
        ("search", json!({ "query": " " }), "the query is empty"),
        ("search", json!({ "query": "a", "path": "no/such/dir" }), "no/such/dir"),
        ("ast", json!({ "pattern": "a", "lang": "klingon" }), "klingon"),
    ] {
        let (text, failed) = server.call(tool, &arguments);
        assert!(failed && text.contains(expected), "{tool} {arguments}: {text}");
    }
    assert_eq!(server.call("search", &json!({ "query": "tax" })).0.lines().next(), Some("src/shop.rs:1-4"));
    server.stop();
}

/// A pipe without a writer holds up the first call until a thread writes to it.
#[test]
fn a_slow_call_does_not_hold_up_the_next_ones() {
    let f = fixture("mcp-slow");
    let pipe = f.root.join("pipe");
    assert!(f.command("mkfifo", "").arg(&pipe).status().unwrap().success());
    let mut server = Server::start(command(&f));
    let (answered, wait) = std::sync::mpsc::channel::<()>();
    let writer = std::thread::spawn(move || {
        let _ = wait.recv_timeout(Duration::from_secs(20));
        std::fs::write(pipe, "total\n").unwrap();
    });
    let call = |id: &str, tool: &str, arguments: Value| {
        let params = json!({ "name": tool, "arguments": arguments });
        json!({ "jsonrpc": "2.0", "id": id, "method": "tools/call", "params": params }).to_string()
    };
    server.send(&call("slow", "grep", json!({ "pattern": "total", "path": "pipe" })));
    server.send(&call("search", "search", json!({ "query": "tax" })));
    server.send(&call("grep", "grep", json!({ "pattern": "tax" })));
    let mut fast = [server.read()["id"].clone(), server.read()["id"].clone()];
    fast.sort_by_key(Value::to_string);
    assert_eq!(fast, ["grep", "search"]);
    drop(answered);
    assert_eq!(server.read()["id"], "slow");
    writer.join().unwrap();
    server.stop();
}

/// The pipe never gets a writer: only the cancellation, or the end of the input, ends that search.
#[test]
fn a_cancelled_call_ends_without_an_answer() {
    let f = fixture("mcp-cancel");
    assert!(f.command("mkfifo", "").arg(f.root.join("pipe")).status().unwrap().success());
    let mut server = Server::start(command(&f));
    let call = |id: u32| {
        let params = json!({ "name": "grep", "arguments": { "pattern": "total", "path": "pipe" } });
        json!({ "jsonrpc": "2.0", "id": id, "method": "tools/call", "params": params }).to_string()
    };
    // More than run at once, so the last ones are cancelled before they start.
    for id in 1..=6 {
        server.send(&call(id));
    }
    std::thread::sleep(Duration::from_millis(100));
    for id in 1..=6 {
        server.send(
            &json!({ "jsonrpc": "2.0", "method": "notifications/cancelled", "params": { "requestId": id } })
                .to_string(),
        );
    }
    // A place is free again, and the first answer is this one.
    assert_eq!(server.call("grep", &json!({ "pattern": "tax", "count": true })).0, "src/shop.rs:1\n");
    server.send(&call(7));
    server.stop();
}

/// The client is gone while a call runs that nothing else can end: the answer to the ping cannot be written.
#[test]
fn a_client_that_is_gone_leaves_no_server() {
    use std::io::Write;
    use std::process::Stdio;
    let f = fixture("mcp-gone");
    assert!(f.command("mkfifo", "").arg(f.root.join("pipe")).status().unwrap().success());
    let mut command = command(&f);
    let server = command.arg("mcp").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().unwrap();
    let mut process = common::ServerProcess(server);
    let server = &mut process.0;
    let mut input = server.stdin.take().unwrap();
    let params = json!({ "name": "grep", "arguments": { "pattern": "total", "path": "pipe" } });
    writeln!(input, "{}", json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params })).unwrap();
    std::thread::sleep(Duration::from_millis(100));
    drop(server.stdout.take());
    writeln!(input, r#"{{"jsonrpc":"2.0","id":2,"method":"ping"}}"#).unwrap();
    drop(input);
    for _ in 0..100 {
        if server.try_wait().unwrap().is_some() {
            return;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    panic!("the server waits for a search that nobody ends");
}

/// Nothing is built between the calls.
#[test]
fn a_call_sees_the_edit_before_it() {
    let f = fixture("mcp-edit");
    let mut server = Server::start(command(&f));
    let mut first = |query: &str| server.call("search", &json!({ "query": query, "k": 1 })).0;
    assert!(first("walrus").starts_with("No matches"));
    for (i, word) in ["walrus", "badger", "weasel"].into_iter().enumerate() {
        f.write("src/shop.py", format!("def {word}():\n    return {i}\n"));
        // The same size and modification time as the one before. And later than the kernel's clock can tell apart: then the
        // server keeps the file as it has read it, and the next edit must still show.
        set_old(&f.root.join("src/shop.py"));
        std::thread::sleep(Duration::from_millis(50));
        for _ in 0..2 {
            assert_eq!(first(word), format!("src/shop.py:1-2\n1: def {word}():\n2:     return {i}\n"));
        }
    }
    f.write("src/new.py", "def ocelot():\n    pass\n");
    assert!(first("ocelot").starts_with("src/new.py:1-2\n"));
    std::fs::remove_file(f.root.join("src/new.py")).unwrap();
    assert!(!first("ocelot").contains("ocelot"));
    server.stop();
}

/// The first search has no index. It starts the build of one, which the server then picks up.
#[test]
fn a_new_index_is_picked_up() {
    let f = fixture("mcp-build");
    std::fs::remove_dir_all(f.index_dir()).unwrap();
    let mut server = Server::start({
        // With the trace, only the answer of a child process has more than the results.
        let mut command = f.command(env!("CARGO_BIN_EXE_ng"), "");
        command.env("NG_AUTO_INDEX", "1");
        command
    });
    let mut is_child = || server.call("search", &json!({ "query": "tax" })).0.contains("ng trace");
    assert!(is_child());
    let mut calls = 0;
    while is_child() {
        calls += 1;
        assert!(calls < 600, "no index after a minute");
        std::thread::sleep(Duration::from_millis(100));
    }
    server.stop();
}
