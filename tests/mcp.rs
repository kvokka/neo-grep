//! `ng mcp`, driven as a client does. That it finds what `ng search` finds is tested in `search_index.rs`.

pub mod common;

use std::fs;
use std::io::Write;
use std::os::unix::fs::OpenOptionsExt;
use std::process::Command;
use std::time::{Duration, Instant};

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
    let versions = ["2026-07-28", "2025-11-25", "2025-06-18", "2024-11-05"];
    for asked in versions[1..].iter().copied().chain(["1900-01-01"]) {
        let mut server = Server::start(command(&f));
        let initialize = json!({ "protocolVersion": asked, "capabilities": {}, "clientInfo": {} });
        let result = &server.ask("initialize", &initialize)["result"];
        let expected = if asked == "1900-01-01" { "2025-11-25" } else { asked };
        assert_eq!(result["protocolVersion"], expected);
        assert_eq!((&result["capabilities"]["tools"], &result["serverInfo"]["name"]), (&json!({}), &json!("ng")));
        // A notification has no answer: the next one is that of ping.
        server.send(r#"{"jsonrpc":"2.0","method":"notifications/initialized"}"#);
        assert_eq!(server.ask("ping", &Value::Null)["result"], json!({}));
        server.stop();
    }

    // A new server must handle the per-request protocol without a handshake.
    let mut server = Server::start(command(&f));
    let meta = |version: &str| json!({ "_meta": { "io.modelcontextprotocol/protocolVersion": version } });
    let found = server.ask("server/discover", &meta(versions[0]));
    assert_eq!(found["result"]["supportedVersions"], json!(versions));
    let refusal = server.ask("tools/list", &meta("1900-01-01"));
    assert_eq!(refusal["error"]["code"], -32022);
    assert_eq!(refusal["error"]["data"], json!({ "supported": versions, "requested": "1900-01-01" }));

    let tools = server.ask("tools/list", &meta(versions[0]))["result"]["tools"].clone();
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

#[test]
fn a_slow_call_does_not_hold_up_the_next_ones() {
    let f = fixture("mcp-slow");
    let mut server = Server::start(command(&f));
    let mut writer = block_grep(&f, &mut server, 1);
    server.send(&request("search", "search", &json!({ "query": "tax" })));
    server.send(&request("grep", "grep", &json!({ "pattern": "tax" })));
    let mut fast = [server.read()["id"].clone(), server.read()["id"].clone()];
    fast.sort_by_key(Value::to_string);
    assert_eq!(fast, ["grep", "search"]);
    writeln!(writer, "total").unwrap();
    drop(writer);
    assert_eq!(server.read()["id"], 1);
    server.stop();
}

fn request(id: impl Into<Value>, tool: &str, arguments: &Value) -> String {
    let id = id.into();
    let params = json!({ "name": tool, "arguments": arguments });
    json!({ "jsonrpc": "2.0", "id": id, "method": "tools/call", "params": params }).to_string()
}

fn cancel(id: u32) -> String {
    json!({ "jsonrpc": "2.0", "method": "notifications/cancelled", "params": { "requestId": id } }).to_string()
}

/// A nonblocking writer opens only once the child is reading. Keep it open without sending any data.
fn block_grep(f: &Fixture, server: &mut Server, id: u32) -> fs::File {
    let pipe = format!("pipe{id}");
    assert!(f.command("mkfifo", "").arg(&pipe).status().unwrap().success());
    server.send(&request(id, "grep", &json!({ "pattern": "total", "path": pipe })));
    wait_for_reader(f, &pipe)
}

fn wait_for_reader(f: &Fixture, pipe: &str) -> fs::File {
    let start = Instant::now();
    loop {
        match fs::File::options().write(true).custom_flags(libc::O_NONBLOCK).open(f.root.join(pipe)) {
            Ok(writer) => return writer,
            Err(err) if err.raw_os_error() == Some(libc::ENXIO) => {
                assert!(start.elapsed() < Duration::from_secs(10), "no reader for {pipe}");
                std::thread::sleep(Duration::from_millis(5));
            }
            Err(err) => panic!("{pipe}: {err}"),
        }
    }
}

#[test]
fn a_cancelled_call_ends_without_an_answer() {
    let f = fixture("mcp-cancel");
    let mut cmd = command(&f);
    // Skip the server's own freshness check so that only the child reads the pipe.
    cmd.env("NG_NO_INDEX", "0");
    let mut server = Server::start(cmd);
    // Hold a fallback search inside the walk, while it reads the directory's ignore rules.
    f.write("slow/other.rs", "fn other() {}\n");
    assert!(f.command("mkfifo", "").arg("slow/.ignore").status().unwrap().success());
    server.send(&request(1, "search", &json!({ "query": "other", "path": "slow" })));
    let _rules = wait_for_reader(&f, "slow/.ignore");
    let _writers = [2, 3, 4].map(|id| block_grep(&f, &mut server, id));

    // Both calls must wait for a child slot.
    server.send(&request(5, "search", &json!({ "query": "tax", "path": "src" })));
    server.send(&request(6, "grep", &json!({ "pattern": "total", "path": "pipe2" })));
    assert_eq!(server.ask("ping", &Value::Null)["result"], json!({}));
    for id in [5, 6, 1] {
        server.send(&cancel(id));
    }
    // Only cancelling the running call can free this slot.
    assert_eq!(
        server.call("grep", &json!({ "pattern": "tax", "path": "src", "count": true })),
        ("src/shop.rs:1\n".into(), false)
    );
    for id in 2..=4 {
        server.send(&cancel(id));
    }
    // All four slots are available again. Closing the input must stop all four children.
    let _last = [7, 8, 9, 10].map(|id| block_grep(&f, &mut server, id));
    server.stop();
}

#[test]
fn an_indexed_search_replies_before_the_next_cancellation() {
    let f = fixture("mcp-direct");
    let expected = command(&f).args(["search", "tax"]).output().unwrap();
    assert!(expected.status.success());
    let mut server = Server::start(f.command(env!("CARGO_BIN_EXE_ng"), ""));
    // Even with no free child slot, the input loop answers before it reads the next message.
    let _writers = [1, 2, 3, 4].map(|id| block_grep(&f, &mut server, id));
    let query = request(5, "search", &json!({ "query": "tax" }));
    server.send(&format!("{query}\n{}", cancel(5)));
    server.send(r#"{"jsonrpc":"2.0","id":6,"method":"ping"}"#);
    let answer = server.read();
    assert_eq!(answer["id"], 5);
    assert_eq!(answer["result"]["isError"], false);
    assert_eq!(answer["result"]["content"][0]["text"], String::from_utf8(expected.stdout).unwrap());
    assert_eq!(server.read(), json!({ "jsonrpc": "2.0", "id": 6, "result": {} }));
    assert_eq!(server.call("search", &json!({ "query": "tax" })).0, answer["result"]["content"][0]["text"]);
    server.stop();
}

/// The client is gone while a call runs that nothing else can end: the answer to the ping cannot be written.
#[test]
fn a_client_that_is_gone_leaves_no_server() {
    use std::process::Stdio;
    let f = fixture("mcp-gone");
    assert!(f.command("mkfifo", "").arg(f.root.join("pipe")).status().unwrap().success());
    let mut command = command(&f);
    let server = command.arg("mcp").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().unwrap();
    let mut process = common::ServerProcess(server);
    let server = &mut process.0;
    let mut input = server.stdin.take().unwrap();
    writeln!(input, "{}", request(1, "grep", &json!({ "pattern": "total", "path": "pipe" }))).unwrap();
    let _writer = wait_for_reader(&f, "pipe");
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
    let mut is_child = || {
        let (text, failed) = server.call("search", &json!({ "query": "tax" }));
        assert!(!failed && text.contains("Adds the tax"), "{text}");
        text.contains("ng trace")
    };
    assert!(is_child());
    let mut calls = 0;
    while is_child() {
        calls += 1;
        assert!(calls < 600, "no index after a minute");
        std::thread::sleep(Duration::from_millis(100));
    }
    server.stop();
}

/// The server appends a child's stderr to its stdout. Its own trace never enters the reply.
fn check_child(f: &Fixture, server: &mut Server, path: &str, bypass: Option<&str>, marker: &str) {
    let mut cli = command(f);
    if let Some(value) = bypass {
        cli.env("NG_NO_INDEX", value);
    }
    let output = cli.args(["search", "tax", path]).output().unwrap();
    assert!(output.status.success());
    let expected = String::from_utf8(output.stdout).unwrap();
    assert!(expected.contains(marker), "{expected}");
    let (text, failed) = server.call("search", &json!({ "query": "tax", "path": path }));
    assert!(!failed, "{text}");
    let (result, trace) = text.split_once("ng trace: start:").expect("expected a child search");
    assert_eq!(result, expected);
    assert!(trace.contains("ng trace: rank:") && !trace.contains("semantic index"), "{trace}");
}

#[test]
fn a_missing_index_delegates_each_search_and_sees_edits() {
    let f = fixture("mcp-missing");
    let mut server = Server::start(f.command(env!("CARGO_BIN_EXE_ng"), ""));
    check_child(&f, &mut server, "src", None, "Adds the tax");
    f.write("src/shop.rs", "fn tax() -> u32 { 42 }\n");
    check_child(&f, &mut server, "src", None, "42");
    server.stop();
}

#[cfg(target_os = "linux")]
#[test]
fn no_index_bypasses_the_store_and_prevents_automatic_builds() {
    use std::collections::BTreeMap;
    use std::os::unix::fs::MetadataExt;
    use std::os::unix::process::CommandExt;

    use nix::errno::Errno;
    use nix::sys::{prctl, wait::waitpid};
    use nix::unistd::Pid;

    let f = fixture("mcp-bypass");
    let cache = || {
        fs::read_dir(f.index_dir())
            .unwrap()
            .map(|entry| {
                let path = entry.unwrap().path();
                let meta = path.metadata().unwrap();
                let bytes = fs::read(&path).unwrap();
                (path, (meta.ino(), meta.modified().unwrap(), bytes))
            })
            .collect::<BTreeMap<_, _>>()
    };
    let before = cache();
    // A build can outlive both the search child and the server. Adopt those processes and
    // wait for this server's group alone before inspecting the cache, even for the control.
    let previous = prctl::get_child_subreaper().unwrap();
    prctl::set_child_subreaper(true).unwrap();
    let run = |bypass: Option<&str>| {
        let mut cmd = f.command(env!("CARGO_BIN_EXE_ng"), "");
        cmd.process_group(0).env("NG_AUTO_INDEX", "1");
        if let Some(value) = bypass {
            cmd.env("NG_NO_INDEX", value);
        }
        let mut server = Server::start(cmd);
        let group = Pid::from_raw(-i32::try_from(server.id()).unwrap());
        if bypass.is_some() {
            check_child(&f, &mut server, ".", bypass, "Adds the tax");
            f.write("src/shop.rs", "fn tax() -> u32 { 42 }\n");
            check_child(&f, &mut server, ".", bypass, "42");
        } else {
            let expected = command(&f).args(["search", "tax"]).output().unwrap();
            assert!(expected.status.success());
            assert_eq!(
                server.call("search", &json!({ "query": "tax" })),
                (String::from_utf8(expected.stdout).unwrap(), false)
            );
        }
        check_child(&f, &mut server, "src", bypass, "42");
        server.stop();
        let mut builds = 0;
        loop {
            match waitpid(group, None) {
                Ok(_) => builds += 1,
                Err(Errno::ECHILD) => break,
                Err(err) => panic!("waiting for the index build: {err}"),
            }
        }
        builds
    };
    for value in ["0", "", "1"] {
        f.write("src/shop.rs", "/// Adds the tax.\nfn total() {}\n");
        assert_eq!(run(Some(value)), 0);
        assert!(cache() == before, "NG_NO_INDEX={value:?} changed the cache");
    }
    run(None);
    prctl::set_child_subreaper(previous).unwrap();
    let control = f.command(env!("CARGO_BIN_EXE_ng"), "").args(["search", "tax", "src"]).output().unwrap();
    assert!(control.status.success());
    assert!(String::from_utf8(control.stderr).unwrap().contains("read the semantic index"));
}
