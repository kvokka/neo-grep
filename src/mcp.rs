//! `ng mcp`: the three searches as tools of a Model Context Protocol server, one JSON-RPC message per line on standard
//! input and output. `search` runs in here and keeps the opened index. `grep` and `ast` run as a child process, which
//! costs a few milliseconds: an answer can be large, and its memory goes with the process. Clients send calls without
//! waiting for the answers, so a slow child does not hold up the others.

use std::collections::{HashMap, VecDeque};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::process::{self, Command, Stdio};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};

use anyhow::{Context, Result, bail, ensure};
use clap::Parser;
use serde_json::{Value, json};

use crate::search::{self, Resident, SearchArgs};

/// The newest one has no handshake: every request says its version. In the others `initialize` comes first.
// Not 2025-03-26: it wants several messages in one array.
const VERSIONS: [&str; 4] = ["2026-07-28", "2025-11-25", "2025-06-18", "2024-11-05"];
const MODERN: usize = 1;

/// Lines of an answer, unless the call says otherwise.
const MAX_LINES: u64 = 1000;
/// Of an answer. No model reads that much, and one line can be a file of megabytes.
const MAX_BYTES: usize = 1 << 20;
/// Of the messages of a child: one per unreadable file adds up.
const MAX_MESSAGES: u64 = 16 << 10;

/// Child processes at once. Each can use all cores, and a search without an index hundreds of megabytes.
const MAX_CHILDREN: usize = 4;

struct Tool {
    name: &'static str,
    description: &'static str,
    /// The first one is required.
    params: &'static [Param],
}

struct Param {
    name: &'static str,
    kind: Kind,
    /// What comes right before the value on the command line. Nothing for a positional argument.
    flag: &'static str,
    description: &'static str,
}

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Text,
    Number,
    Switch,
}

const fn param(name: &'static str, kind: Kind, flag: &'static str, description: &'static str) -> Param {
    Param { name, kind, flag, description }
}

const PATH: &str = "Directory or file, relative to the working directory of the server. Default: all of it";
const HIDDEN: &str = "Also search hidden directories";
/// Not for the command line.
const LIMIT: &str = "max_results";

const TOOLS: [Tool; 3] = [
    Tool {
        name: "search",
        description: "Find code, comments and documentation by meaning. Use it first when you do not know the exact \
                      words: ask a question, or give keywords or a symbol name. With a question in plain words, always \
                      guess `names` too: they find code that uses other words than the question. Returns the best chunks, each as \
                      `path:start-end` (the path is relative to the searched directory) and its numbered lines.",
        params: &[
            param("query", Kind::Text, "", "A question, keywords or a symbol name"),
            param(
                "names",
                Kind::Text,
                "--names=",
                "5 to 10 strings, one per line, that probably stand in the code or text that answers the question: names \
                 of types, functions, fields and files, APIs of libraries, configuration keys, error or log messages, \
                 as this code base would write them. Guesses are fine and count half. Ignored if the query has an \
                 identifier",
            ),
            param("path", Kind::Text, "", "Directory to search. Default: the working directory of the server"),
            param("k", Kind::Number, "-k", "Number of chunks. Default: 5"),
            param("hidden", Kind::Switch, "--hidden", HIDDEN),
        ],
    },
    Tool {
        name: "grep",
        description: "Find every line that matches a regular expression, with the results of ripgrep. Use it when you \
                      know the text: all uses of a name, an error message, a setting. Returns `path:line:text`, or \
                      only paths or counts.",
        params: &[
            param("pattern", Kind::Text, "--regexp=", "Regular expression in the syntax of ripgrep"),
            param("path", Kind::Text, "", PATH),
            param("ignore_case", Kind::Switch, "--ignore-case", "Ignore upper and lower case"),
            param("fixed_strings", Kind::Switch, "--fixed-strings", "The pattern is plain text"),
            param("word", Kind::Switch, "--word-regexp", "Match whole words only"),
            param("context", Kind::Number, "--context=", "Lines to show before and after each match"),
            param("glob", Kind::Text, "--glob=", "Only files like this: `*.ts`, `src/**/*.{c,h}`, `!*.test.ts`"),
            param("type", Kind::Text, "--type=", "Only files of this type: `rust`, `py`, `ts`, `go`"),
            param("files_with_matches", Kind::Switch, "--files-with-matches", "Return only the paths"),
            param("count", Kind::Switch, "--count", "Return only the number of matching lines per file"),
            param("multiline", Kind::Switch, "--multiline", "A match can span lines"),
            param("hidden", Kind::Switch, "--hidden", "Also search hidden files and directories"),
            param(LIMIT, Kind::Number, "", "Lines to return at most. Default: 1000"),
        ],
    },
    Tool {
        name: "ast",
        description: "Find code by its syntax, with the results of ast-grep: the pattern is code in which `$A` stands \
                      for one node and `$$$` for any number of them, like `foo($A, $$$)`. Use it when line breaks, \
                      spaces or nesting make a regular expression wrong. Returns `path:line:column: code`.",
        params: &[
            param("pattern", Kind::Text, "--pattern=", "Code that parses on its own, with `$A` and `$$$` as wildcards"),
            param("lang", Kind::Text, "--lang=", "Language of the pattern: `rust`, `python`, `ts`, `tsx`, `go`"),
            param("path", Kind::Text, "", PATH),
        ],
    },
];

pub(super) fn schemas() -> Vec<Value> {
    TOOLS.iter().map(Tool::schema).collect()
}

impl Tool {
    fn schema(&self) -> Value {
        let property = |param: &Param| {
            let kind = match param.kind {
                Kind::Text => json!({ "type": "string" }),
                Kind::Number => json!({ "type": "integer", "minimum": 0 }),
                Kind::Switch => json!({ "type": "boolean" }),
            };
            let mut property = kind;
            property["description"] = param.description.into();
            (param.name.to_owned(), property)
        };
        json!({
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": self.params.iter().map(property).collect::<serde_json::Map<_, _>>(),
                "required": [self.params[0].name],
                "additionalProperties": false,
            },
            "annotations": { "readOnlyHint": true, "openWorldHint": false },
        })
    }

    /// The call as a command line of `ng`.
    fn command(&self, arguments: &Value) -> Result<Vec<String>> {
        let none = serde_json::Map::new();
        let given =
            if arguments.is_null() { &none } else { arguments.as_object().context("arguments: not an object")? };
        if let Some(name) = given.keys().find(|name| self.params.iter().all(|param| param.name != *name)) {
            let names: Vec<&str> = self.params.iter().map(|param| param.name).collect();
            bail!("there is no argument `{name}`, only {}", names.join(", "));
        }
        let required = self.params[0].name;
        ensure!(given.get(required).is_some_and(|value| !value.is_null()), "the argument `{required}` is missing");
        let (mut command, mut positional) = (vec![self.name.to_owned()], vec!["--".to_owned()]);
        for Param { name, kind, flag, .. } in self.params {
            let value = match (kind, given.get(*name).unwrap_or(&Value::Null)) {
                // Models like to fill in what they leave out.
                (_, Value::Null) | (Kind::Switch, Value::Bool(false)) => continue,
                (Kind::Text, Value::String(text)) if text.is_empty() && *name != required => continue,
                (Kind::Switch, Value::Bool(true)) => String::new(),
                (Kind::Text, Value::String(text)) => text.clone(),
                (Kind::Number, value) if value.is_u64() => value.to_string(),
                (Kind::Text, _) => bail!("`{name}` must be a string"),
                (Kind::Number, _) => bail!("`{name}` must be a whole number"),
                (Kind::Switch, _) => bail!("`{name}` must be true or false"),
            };
            if !flag.is_empty() {
                command.push(format!("{flag}{value}"));
            } else if *name != LIMIT {
                positional.push(value);
            }
        }
        command.append(&mut positional);
        Ok(command)
    }

    /// The text of the answer to the request `id`, unless `start` got a child process that has it.
    fn call(
        &self,
        id: &Value,
        arguments: &Value,
        kept: &mut Resident,
        start: impl Fn(Child),
    ) -> Result<Option<String>> {
        let command = self.command(arguments)?;
        if self.name == "search"
            && let Ok(args) = SearchCommand::try_parse_from(&command)
            && let Some(answer) = search::resident(&args.search, kept)
        {
            return Ok(Some(answer));
        }
        // A search without an index answers with its `k` chunks whole, as the one above does.
        let limits = if self.name == "search" {
            (u64::MAX, usize::MAX)
        } else {
            (arguments[LIMIT].as_u64().unwrap_or(MAX_LINES), MAX_BYTES)
        };
        start(Child { id: id.clone(), command, limits });
        Ok(None)
    }
}

/// A tool call that a child process answers.
struct Child {
    /// The answer carries it, and a cancellation names it.
    id: Value,
    command: Vec<String>,
    /// Lines and bytes of the answer.
    limits: (u64, usize),
}

/// The calls that are not answered yet.
#[derive(Default)]
struct Calls {
    /// By the id of the request as JSON, with the process once it runs. A cancelled call is not in here any more.
    running: HashMap<String, Option<Arc<Mutex<process::Child>>>>,
    /// More than run at once: no thread waits with them, or a client could have as many threads as it likes.
    waiting: VecDeque<Child>,
    threads: usize,
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

#[derive(Parser)]
struct SearchCommand {
    #[command(flatten)]
    search: SearchArgs,
}

/// What `ng` prints for this command line, but no more than `max_lines`. Then the first of its messages. And whether it is
/// an error.
fn run_child(Child { id, command, limits }: &Child, calls: &Mutex<Calls>) -> Result<(String, bool)> {
    let (max_lines, max_bytes) = *limits;
    let mut child = Command::new(std::env::current_exe()?)
        .args(command)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    let (messages, output) = (child.stderr.take().context("no stderr")?, child.stdout.take().context("no stdout")?);
    // Not locked while its output is read, so that a cancellation can end it.
    let child = Arc::new(Mutex::new(child));
    match lock(calls).running.get_mut(&id.to_string()) {
        Some(process) => *process = Some(Arc::clone(&child)),
        // Cancelled a moment ago.
        None => lock(&child).kill()?,
    }
    let mut messages = messages;
    let messages = std::thread::spawn(move || {
        let mut text = Vec::new();
        (&mut messages).take(MAX_MESSAGES).read_to_end(&mut text)?;
        // The child would wait for a reader of the rest.
        io::copy(&mut messages, &mut io::sink()).map(|_| text)
    });
    let mut output = BufReader::new(output);
    let (mut text, mut lines) = (Vec::new(), 0);
    while lines < max_lines && (&mut output).take((max_bytes - text.len()) as u64).read_until(b'\n', &mut text)? > 0 {
        lines += 1;
    }
    let is_cut = !output.fill_buf()?.is_empty();
    let mut child = lock(&child);
    if is_cut {
        child.kill()?;
    }
    let code = child.wait()?.code();
    // An invalid byte becomes three.
    let mut text = String::from_utf8_lossy(&text).into_owned();
    let is_cut = is_cut || text.len() > max_bytes;
    text.truncate(text.floor_char_boundary(max_bytes.min(text.len())));
    if is_cut {
        let note = format!("\n[cut after {lines} lines: there is more, narrow the search]\n");
        text.push_str(&note);
    } else if code.is_none() {
        text.push_str("ng: a signal ended the search before it was done\n");
    }
    text.push_str(&String::from_utf8_lossy(&messages.join().expect("the reader of stderr panicked")?));
    // Without a code a signal has ended it: ours, if the answer was cut.
    Ok((text, code.map_or(!is_cut, |code| code > 1)))
}

/// Answers every message until standard input ends.
pub fn run() -> Result<bool> {
    let mut kept = Resident::default();
    let calls = Mutex::new(Calls::default());
    std::thread::scope(|scope| {
        // One call after the other until none waits. A cancelled call gets no answer, and neither does a client that
        // does not read any more: it has closed standard input too.
        let work = |mut child: Child| loop {
            let result = tool_result(run_child(&child, &calls));
            if lock(&calls).running.remove(&child.id.to_string()).is_some() {
                let _ = print(json!({ "id": child.id, "result": result }));
            }
            let mut calls = lock(&calls);
            let Some(next) = calls.waiting.pop_front() else {
                calls.threads -= 1;
                return;
            };
            child = next;
        };
        // No thread waits for work: each one takes 2 MB where its heap gets a huge page.
        let start = |child: Child| {
            let mut calls = lock(&calls);
            calls.running.insert(child.id.to_string(), None);
            if calls.threads == MAX_CHILDREN {
                calls.waiting.push_back(child);
            } else {
                calls.threads += 1;
                scope.spawn(move || work(child));
            }
        };
        let end = |process: Option<Arc<Mutex<process::Child>>>| process.map(|process| lock(&process).kill());
        let cancel = |id: &Value| {
            let mut calls = lock(&calls);
            calls.waiting.retain(|child| child.id != *id);
            calls.running.remove(&id.to_string()).map(end)
        };
        // shortcut: one search in here after the other, at a few milliseconds each. Give them a thread when somebody has a
        // tree where the files that changed take long.
        let mut serve = || -> Result<bool> {
            for line in io::stdin().lock().split(b'\n') {
                if let Some(answer) = answer(&line?, &mut kept, start, cancel) {
                    print(answer)?;
                }
            }
            Ok(true)
        };
        let served = serve();
        // Nobody waits for their answers, and one of them can wait for ever: a pipe that nobody writes to. Also when the
        // client is gone and the last answer could not be written.
        let mut calls = lock(&calls);
        calls.waiting.clear();
        calls.running.drain().for_each(|(_, process)| drop(end(process)));
        served
    })
}

fn print(mut answer: Value) -> io::Result<()> {
    answer["jsonrpc"] = "2.0".into();
    let mut stdout = io::stdout().lock();
    stdout.write_all(format!("{answer}\n").as_bytes())?;
    stdout.flush()
}

/// The result of a tool call from its text and whether that is an error.
fn tool_result(answer: Result<(String, bool)>) -> Value {
    // An error is for the model, which can do better in the next call.
    let (mut text, failed) = answer.unwrap_or_else(|err| (format!("ng: {err:#}"), true));
    if text.is_empty() {
        "No matches".clone_into(&mut text);
    }
    json!({ "resultType": "complete", "content": [{ "type": "text", "text": text }], "isError": failed })
}

/// The answer to one message. A notification, which has no id, gets none, and neither does a call that went to `start`,
/// which prints it later.
fn answer(
    line: &[u8],
    kept: &mut Resident,
    start: impl Fn(Child),
    cancel: impl Fn(&Value) -> Option<Option<io::Result<()>>>,
) -> Option<Value> {
    if line.trim_ascii().is_empty() {
        return None;
    }
    let error =
        |id: &Value, code: i32, message: &str| json!({ "id": id, "error": { "code": code, "message": message } });
    let Ok(message) = serde_json::from_slice::<Value>(line) else {
        return Some(error(&Value::Null, -32700, "the line is not valid JSON"));
    };
    let (id, params) = (&message["id"], &message["params"]);
    let Some(method) = message["method"].as_str() else {
        return Some(error(id, -32600, "not a request: no method"));
    };
    if method == "notifications/cancelled" {
        cancel(&params["requestId"]);
    }
    let id = message.get("id")?;
    let is_id = id.is_string() || id.is_number();
    if message["jsonrpc"] != "2.0" || !is_id {
        let id = if is_id { id } else { &Value::Null };
        return Some(error(id, -32600, "not a request: `jsonrpc` must be \"2.0\" and `id` a string or a number"));
    }
    if !(params.is_object() || params.is_null()) {
        return Some(error(id, -32602, "`params` must be an object"));
    }
    let version = &params["_meta"]["io.modelcontextprotocol/protocolVersion"];
    if !version.is_null() && !VERSIONS.iter().any(|known| version == known) {
        let mut refusal = error(id, -32022, "Unsupported protocol version");
        refusal["error"]["data"] = json!({ "supported": VERSIONS, "requested": version });
        return Some(refusal);
    }
    let (capabilities, info) = (json!({ "tools": {} }), json!({ "name": "ng", "version": env!("CARGO_PKG_VERSION") }));
    let result = match method {
        "initialize" => {
            let asked = VERSIONS[MODERN..].iter().find(|known| params["protocolVersion"] == **known);
            let version = asked.unwrap_or(&VERSIONS[MODERN]);
            json!({ "protocolVersion": version, "capabilities": capabilities, "serverInfo": info })
        }
        "ping" => json!({}),
        "server/discover" => json!({
            "resultType": "complete",
            "supportedVersions": VERSIONS,
            "capabilities": capabilities,
            "ttlMs": 3_600_000,
            "cacheScope": "public",
            "_meta": { "io.modelcontextprotocol/serverInfo": info },
        }),
        "tools/list" => json!({
            "resultType": "complete",
            "tools": schemas(),
            "ttlMs": 3_600_000,
            "cacheScope": "public",
        }),
        "tools/call" => {
            let Some(tool) = TOOLS.iter().find(|tool| params["name"] == tool.name) else {
                return Some(error(id, -32602, &format!("Unknown tool: {}", params["name"])));
            };
            let text = tool.call(id, &params["arguments"], kept, start).transpose()?;
            tool_result(text.map(|text| (text, false)))
        }
        _ => return Some(error(id, -32601, &format!("Method not found: {method}"))),
    };
    Some(json!({ "id": id, "result": result }))
}
