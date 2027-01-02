//! `ng search` from the index on disk must print what the in-memory pipeline prints, whatever happened to the files.

pub mod common;

use std::fs;
use std::os::unix::fs::symlink;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use common::{Fixture, Server, age};
use serde_json::json;

const QUERIES: [&str; 14] = [
    "SessionStore",
    "how are sessions loaded and saved",
    "http client retry with backoff",
    "parse_config",
    "invoice total with tax",
    "Invoice::total",
    "generated table of numbers",
    "the tool that is hidden",
    "who sends the welcome mail",
    "Überweisung prüfen",
    "class",
    "zzzz qqqq",
    "wellcome mial",
    "SesionStore",
];

struct Run {
    stdout: String,
    stderr: String,
    code: Option<i32>,
}

impl Run {
    fn is_from_index(&self) -> bool {
        self.stderr.contains("read the semantic index")
    }

    /// Whether the file list came from the text index.
    fn listed(&self) -> bool {
        self.is_from_index() && self.stderr.contains("stat dirs") && !self.stderr.contains("walk")
    }
}

fn search(f: &Fixture, cwd: &str, args: &[&str], env: &[(&str, &str)]) -> Run {
    let mut command = f.command(env!("CARGO_BIN_EXE_ng"), cwd);
    let out = command.envs(env.iter().copied()).args(["search"]).args(args).output().unwrap();
    let text = |bytes| String::from_utf8(bytes).unwrap();
    Run { stdout: text(out.stdout), stderr: text(out.stderr), code: out.status.code() }
}

/// Compares the index with the in-memory pipeline for every query: from the root, for a directory, and with all hidden
/// directories. Returns whether the text index gave all file lists. `server` was there before the files changed, and must
/// print the same.
#[track_caller]
fn check(f: &Fixture, server: &mut Server, what: &str) -> bool {
    let mut listed = true;
    for (cwd, dir, scope) in [("", ".", "-k10"), ("src", ".", "-k10"), ("", ".", "--hidden")] {
        for (i, query) in QUERIES.into_iter().enumerate() {
            let format = [if i % 3 == 0 { "-k9" } else { "--json" }, scope, query, dir];
            let format = &format[..];
            let stored = search(f, cwd, format, &[]);
            let memory = search(f, cwd, format, &[("NG_NO_INDEX", "1")]);
            assert!(stored.is_from_index(), "{what}: {format:?} in {cwd:?} did not use the index: {}", stored.stderr);
            assert!(!stored.stderr.contains("not used"), "{what}: {}", stored.stderr);
            assert!(!memory.is_from_index());
            assert_eq!((&stored.stdout, stored.code), (&memory.stdout, memory.code), "{what}: {format:?} in {cwd:?}");
            listed &= stored.listed();
            if i % 3 == 0 {
                let is_hidden = scope == "--hidden";
                let arguments =
                    json!({ "query": query, "path": cwd, "k": if is_hidden { 9 } else { 10 }, "hidden": is_hidden });
                // With `NG_TRACE`, the text of a child process would have more.
                let (text, _) = server.call("search", &arguments);
                let expected = if memory.stdout.is_empty() { "No matches" } else { &memory.stdout };
                assert_eq!(text, expected, "{what}: the server, {arguments}");
            }
        }
    }
    listed
}

/// Builds the text index and the semantic indexes of the searches that `check` makes. Returns what the builds printed.
fn build(f: &Fixture) -> String {
    let mut log = String::new();
    for (cwd, args) in [("", &["--hidden", "."][..]), ("", &["."]), ("src", &["."])] {
        let out = f.command(env!("CARGO_BIN_EXE_ng"), cwd).arg("index").args(args).output().unwrap();
        assert!(out.status.success());
        log.push_str(&String::from_utf8(out.stderr).unwrap());
    }
    log
}

/// `build`, with all files so old that the index can vouch for them.
fn index(f: &Fixture) {
    f.index();
    build(f);
}

fn functions(name: &str, count: usize) -> String {
    let body = "    total = total + compute_tax(total) * rate\n".repeat(8);
    let function = |i| format!("def {name}_{i}(total, rate):\n    \"\"\"{name} number {i}\"\"\"\n{body}\n");
    (0..count).map(function).collect::<Vec<_>>().concat()
}

fn fixture(name: &str) -> Fixture {
    let f = Fixture::new(name);
    f.write(".git/HEAD", "ref: refs/heads/main\n")
        .write(".git/config", "")
        .write(".gitignore", "*.lua\nsecret/\n")
        .write(".ignore", "private.py\n")
        .write("gen/table.py", functions("generated_table", 3))
        .write("private.py", "class SessionStoreSecret:\n    pass\n")
        .write("Cargo.lock", "name = \"SessionStore\"\n")
        .write("binary.dat", b"SessionStore\0\n")
        .write(".env.example", "SESSION_STORE=redis\n")
        .write(".github/workflows/mail.yml", "# who sends the welcome mail\nname: mail\n")
        .write(".github/.cache/old.yml", "name: welcome mail\n")
        .write(".claude/skills/mail.md", "# Mail\n\nHow to send the welcome mail.\n")
        .write(".claude/worktrees/copy/mail.py", "def who_sends_the_welcome_mail(): pass\n")
        .write("secret/key.py", "class SessionStore:\n    secret = 1\n")
        .write("notes.md", "SessionStore notes\n")
        .write("mixed.txt", b"one\rtwo\r\n\xff session\n\nstore\n")
        .write("empty.py", "")
        .write("crlf.py", "class Windows:\r\n    def lines(self):\r\n        return 'session'\r\n")
        .write("latin.py", b"# \xdcberweisung pr\xfcfen\nclass Transfer:\n    pass\n")
        .write("umlaut.py", "# Überweisung prüfen\nclass Überweisung:\n    pass\n")
        .write(".tools/hidden_tool.py", "def hidden_tool():\n    '''the tool that is hidden'''\n")
        .write(".tools/deep/.gitignore", "skipped.py\n")
        .write(".tools/deep/skipped.py", "class SessionStore: pass\n")
        .write(".tools/deep/kept.py", "class SessionStore:\n    kept = True\n")
        .write("src/.gitignore", "!keep.lua\n")
        .write("src/keep.lua", "function parse_config(path) return path end\n")
        .write("src/drop.lua", "function parse_config(path) return nil end\n")
        .write("src/session_store.py", functions("load_session", 12) + "class SessionStore:\n    pass\n")
        .write(
            "src/billing/invoice.rs",
            "pub struct Invoice;\nimpl Invoice {\n    pub fn total(&self) -> u32 { 1 }\n}\n",
        )
        .write("src/billing/tax.py", functions("invoice_total", 40))
        .write("src/web/http_client.ts", "export class HttpClient {\n  retryWithBackoff() { return 1; }\n}\n")
        .write("src/web/copy.ts", "export class HttpClient {\n  retryWithBackoff() { return 1; }\n}\n")
        .write("src/a.py", "class a: pass\n")
        .write("src/a/b.py", "class b: pass\n");
    f
}

#[test]
fn the_index_gives_the_same_results_as_memory() {
    let f = fixture("sem-parity");
    index(&f);
    let mut server = Server::start(f.command(env!("CARGO_BIN_EXE_ng"), ""));
    assert!(check(&f, &mut server, "after the build"), "a clean tree needs no walk");
    let clean = search(&f, "", &["class"], &[]);
    assert!(!clean.stderr.contains("trace: chunk"), "{}", clean.stderr);

    let mail = |scope: &str| search(&f, "", &["-k20", scope, "who sends the welcome mail"], &[]).stdout;
    assert!(mail("--json").contains(".claude/skills/mail.md") && !mail("--json").contains("worktrees"));
    assert!(mail("--hidden").contains("worktrees"), "{}", mail("--hidden"));

    let at = |path: &str| f.root.join(path);
    f.write("src/session_store.py", functions("load_session", 3) + "\n\nclass SessionStore:\n    changed = 1\n");
    assert!(check(&f, &mut server, "a file changed"), "an edit needs no walk");
    let edited = search(&f, "", &["class"], &[]);
    assert!(edited.stderr.contains("chunk 1 files"), "{}", edited.stderr);
    fs::remove_file(at("src/billing/tax.py")).unwrap();
    fs::remove_file(at(".tools/hidden_tool.py")).unwrap();
    assert!(check(&f, &mut server, "files deleted"));
    f.write("src/aaa.py", "class Invoice:\n    total = 1\n")
        .write("src/secret/new.py", "class SessionStore: pass\n")
        .write("src/fresh/deep/mail.py", "def who_sends_the_welcome_mail(): pass\n")
        .write(".tools/deep/added.py", "class SessionStoreAdded: pass\n")
        .write(".fresh/tool.py", "def the_tool_that_is_hidden(): pass\n")
        .write("gen/more.py", "def generated_numbers(): pass\n")
        .write(".vscode/new/session.json", "{\"session\": \"store\"}\n")
        .write("new.md", "# SessionStore\n\nHow sessions are saved.\n");
    assert!(check(&f, &mut server, "files added"));
    fs::rename(at("src/web"), at("src/net")).unwrap();
    fs::rename(at("src/a.py"), at("src/z.py")).unwrap();
    fs::rename(at(".tools/deep/kept.py"), at(".tools/kept.py")).unwrap();
    fs::rename(at("gen/table.py"), at("gen/fields.py")).unwrap();
    assert!(check(&f, &mut server, "files renamed"));
    f.write("notes.md", "x".repeat(1_000_001));
    check(&f, &mut server, "a file became too large");

    // These change the rules.
    f.write(".ignore", "invoice.rs\n");
    assert!(!check(&f, &mut server, "another .ignore"));
    fs::remove_file(at(".ignore")).unwrap();
    check(&f, &mut server, "no .ignore");
    f.write("src/.gitignore", "http_client.ts\n");
    check(&f, &mut server, "another .gitignore");

    let log = build(&f);
    assert!(log.contains(" files reused") && !log.contains(" 0 files reused"), "a rebuild uses the old index: {log}");
    check(&f, &mut server, "after a rebuild");
    index(&f);
    assert!(check(&f, &mut server, "after a rebuild of everything"));
    fs::remove_file(at("src/z.py")).unwrap();
    f.write("src/b.py", "class b:\n    again = 1\n");
    assert!(check(&f, &mut server, "changes after a rebuild"));

    // The index of the hidden directories does not know that the ignore file above them has changed. A build makes a new
    // one, so this is the case where that failed.
    let old = fs::read(f.index_file_named("hidden")).unwrap();
    f.write(".gitignore", "*.lua\nsecret/\nkept.py\n");
    f.index();
    assert!(check(&f, &mut server, "a new index of both"));
    fs::write(f.index_file_named("hidden"), old).unwrap();
    assert!(!check(&f, &mut server, "a newer text index than that of the hidden directories"));
}

/// A directory that the index remembers can be a link out of the tree by now, and a file a pipe that nobody writes to.
#[test]
fn what_became_something_else_is_gone() {
    let f = fixture("sem-replaced");
    f.write(".config/mail.toml", "# who sends the welcome mail\n").write("src/.vscode/mail.json", "\"welcome mail\"\n");
    let outside = "../outside/workflows/mail.yml";
    f.write(outside, "# who sends the welcome mail\nname: outside\n");
    index(&f);
    let mut server = Server::start(f.command(env!("CARGO_BIN_EXE_ng"), ""));
    assert!(check(&f, &mut server, "after the build"));

    let at = |path: &str| f.root.join(path);
    let mail = || search(&f, "", &["-k20", "who sends the welcome mail"], &[]).stdout;
    assert!(mail().contains(".github/workflows/mail.yml") && mail().contains("src/.vscode/mail.json"));
    for (i, dir) in [".github", "src/.vscode"].into_iter().enumerate() {
        fs::rename(at(dir), at(&format!("../old{i}"))).unwrap();
        symlink(at("../outside"), at(dir)).unwrap();
        check(&f, &mut server, &format!("a link in place of {dir}"));
        assert!(!mail().contains(dir), "{}", mail());
    }
    fs::remove_dir_all(at(".config")).unwrap();
    f.write(".config", "who sends the welcome mail\n");
    check(&f, &mut server, "a file in place of a directory");
    // The link is now further up than the directory that the index remembers.
    f.write("../away/.vscode/mail.json", "\"who sends the welcome mail\"\n");
    fs::rename(at("src/billing"), at("../billing")).unwrap();
    symlink(at("../away"), at("src/billing")).unwrap();
    check(&f, &mut server, "a link in place of a directory that is not hidden");

    for path in ["src/session_store.py", "notes.md"] {
        fs::remove_file(at(path)).unwrap();
        assert!(f.command("mkfifo", "").arg(at(path)).status().unwrap().success());
        check(&f, &mut server, &format!("a pipe in place of {path}"));
    }
    server.stop();
}

/// An ignore rule can show the text index the hidden directories that it skips otherwise. What is searched stays the same.
#[test]
fn the_default_rules_hold_for_what_the_index_lists() {
    let f = fixture("sem-shown");
    f.write(".gitignore", "*.lua\nsecret/\n!.claude/\n!.tools/\n!.github/\n!.hg/\n")
        .write(".claude/worktrees/copy/.github/mail.yml", "# who sends the welcome mail\n")
        .write(".claude/skills/package-lock.json", "\"welcome mail\"\n")
        .write(".claude/skills/large.md", "welcome mail\n".repeat(100_000))
        .write("src/.claude/worktrees/copy/mail.py", "def who_sends_the_welcome_mail(): pass\n")
        .write(".hg/mail.py", "def who_sends_the_welcome_mail(): pass\n");
    index(&f);
    let mut server = Server::start(f.command(env!("CARGO_BIN_EXE_ng"), ""));
    assert!(check(&f, &mut server, "after the build"), "the index lists the files");
    f.write(".claude/worktrees/copy/new.py", "def who_sends_the_welcome_mail(): pass\n")
        .write(".claude/worktrees/more/mail.py", "def who_sends_the_welcome_mail(): pass\n")
        .write(".claude/skills/new.md", "# who sends the welcome mail\n");
    check(&f, &mut server, "files added");

    // The rules are about what is below the searched directory.
    for (dir, expected) in
        [(".claude", "skills/mail.md"), (".claude/worktrees", "copy/mail.py"), (".tools", "hidden_tool.py")]
    {
        assert!(f.command(env!("CARGO_BIN_EXE_ng"), dir).args(["index", "."]).status().unwrap().success());
        for scope in ["-k20", "--hidden"] {
            let args = ["--json", scope, "who sends the welcome mail, the tool that is hidden"];
            let stored = search(&f, dir, &args, &[]);
            assert!(
                scope == "--hidden" || stored.is_from_index() && stored.stdout.contains(expected),
                "{}",
                stored.stdout
            );
            assert_eq!(stored.stdout, search(&f, dir, &args, &[("NG_NO_INDEX", "1")]).stdout, "{scope} in {dir}");
        }
    }
    server.stop();
}

/// Count the semantic files the server still has open after each reply.
#[cfg(target_os = "linux")]
#[test]
fn the_server_keeps_three_scopes_including_the_hidden_setting() {
    let f = fixture("sem-scopes");
    index(&f);
    let build = f.command(env!("CARGO_BIN_EXE_ng"), "").args(["index", "gen"]).output().unwrap();
    assert!(build.status.success());
    let stores = semantic_indexes(&f);
    assert_eq!(stores.len(), 4);
    let mut server = Server::start(f.command(env!("CARGO_BIN_EXE_ng"), ""));
    let descriptors = format!("/proc/{}/fd", server.id());
    for (path, hidden, count) in [(".", false, 1), (".", true, 2), ("src", false, 3), ("gen", false, 3)] {
        let args = json!({ "query": "class", "path": path, "hidden": hidden });
        let (text, failed) = server.call("search", &args);
        assert!(!failed && !text.contains("ng trace"), "{args}: {text}");
        let kept = fs::read_dir(&descriptors)
            .unwrap()
            .map(|fd| fs::read_link(fd.unwrap().path()).unwrap())
            .filter(|target| stores.contains(target))
            .count();
        assert_eq!(kept, count, "{args}");
    }
    server.stop();
}

/// Without a text index, and where it does not know the searched directory, the walk gives the list.
#[test]
fn the_index_works_without_the_text_index() {
    let f = fixture("sem-walk");
    index(&f);
    let mut server = Server::start(f.command(env!("CARGO_BIN_EXE_ng"), ""));
    for extension in ["idx", "hidden"] {
        fs::remove_file(f.index_file_named(extension)).unwrap();
    }
    f.write("src/aaa.py", "class Invoice:\n    total = 1\n");
    assert!(!check(&f, &mut server, "no text index"));
    f.index();
    assert!(f.ng(&["-l", "SessionStore"]).indexed);

    let run = search(&f, "gen", &["--json", "generated table"], &[]);
    assert!(!run.is_from_index(), "an index of another directory is not used");
    assert!(run.stdout.contains(r#""path":"table.py""#));
}

fn semantic_indexes(f: &Fixture) -> Vec<PathBuf> {
    // The directory appears with the first index: a background build may not have made it yet.
    let files = fs::read_dir(f.index_dir()).into_iter().flatten().map(|entry| entry.unwrap().path());
    files.filter(|path| path.extension().is_some_and(|extension| extension == "sem")).collect()
}

/// A damaged index gives the right answer, or says that it is not used and gives the right answer.
#[test]
fn damage_never_changes_a_result() {
    let f = fixture("sem-damage");
    f.index();
    let [path] = &semantic_indexes(&f)[..] else { panic!("one index") };
    let sound = fs::read(path).unwrap();
    let queries = ["SessionStore", "invoice total with tax"];
    let expected = queries.map(|query| search(&f, "", &["--json", query], &[("NG_NO_INDEX", "1")]).stdout);
    let mut noticed = 0;
    let mut check = |bytes: &[u8], what: &str| {
        fs::write(path, bytes).unwrap();
        for (query, expected) in queries.iter().zip(&expected) {
            let run = search(&f, "", &["--json", query], &[]);
            assert_eq!(&run.stdout, expected, "{what}: {}", run.stderr);
            noticed += usize::from(run.stderr.contains("the semantic index is not used"));
        }
    };
    // Every byte of the header, and some of everything else.
    let places = (0..230).chain((230..sound.len()).step_by(sound.len() / 200));
    for at in places {
        let mut bytes = sound.clone();
        bytes[at] ^= 1 << (at % 8);
        check(&bytes, &format!("bit flip in byte {at}"));
    }
    for len in (0..sound.len()).step_by(sound.len() / 40) {
        check(&sound[..len], &format!("cut to {len} bytes"));
    }
    assert!(noticed > 300, "{noticed}");

    // A rebuild does not copy the damage.
    let mut bytes = sound.clone();
    bytes.iter_mut().skip(300).step_by(997).for_each(|byte| *byte = !*byte);
    fs::write(path, bytes).unwrap();
    f.index();
    for (query, expected) in queries.iter().zip(&expected) {
        let run = search(&f, "", &["--json", query], &[]);
        assert!(run.is_from_index() && !run.stderr.contains("not used"), "{}", run.stderr);
        assert_eq!(&run.stdout, expected);
    }
}

#[test]
fn the_first_search_starts_the_build() {
    let f = fixture("sem-auto");
    age(Path::new(&f.root));
    let run = search(&f, "", &["--json", "SessionStore"], &[("NG_AUTO_INDEX", "1")]);
    assert!(run.code == Some(0) && !run.is_from_index());
    let started = Instant::now();
    while semantic_indexes(&f).is_empty() {
        assert!(started.elapsed() < Duration::from_secs(60), "no index after a minute");
        std::thread::sleep(Duration::from_millis(20));
    }
    let again = search(&f, "", &["--json", "SessionStore"], &[]);
    assert!(again.is_from_index());
    assert_eq!(again.stdout, run.stdout);
}

#[test]
fn only_builds_one_index() {
    let f = fixture("sem-only");
    let build = |args: &[&str]| {
        let status = f.command(env!("CARGO_BIN_EXE_ng"), "").arg("index").args(args).status().unwrap();
        assert!(status.success());
    };
    build(&["--only", "text"]);
    assert_eq!(semantic_indexes(&f).len(), 0);
    assert!(f.index_file_named("idx").exists());
    fs::remove_file(f.index_file_named("idx")).unwrap();
    build(&["--only", "semantic"]);
    assert_eq!(semantic_indexes(&f).len(), 1);
    assert!(search(&f, "", &["SessionStore"], &[]).is_from_index());
}

#[test]
fn accuracy_requires_a_real_index_read() {
    let f = Fixture::new("accuracy");
    f.write("code.rs", "fn invoice() {}");
    age(&f.root);
    std::thread::sleep(Duration::from_millis(50));
    std::fs::create_dir(f.index_dir()).unwrap();
    let wrapper = Path::new(env!("CARGO_MANIFEST_DIR")).join("experiments/047-final-measurement/indexed.py");
    let run = |args: &[&str]| {
        f.command("python", "")
            .arg(&wrapper)
            .arg(env!("CARGO_BIN_EXE_ng"))
            .args(args)
            .env("NG_NO_INDEX", "0")
            .output()
            .unwrap()
    };
    let build = run(&["index", "."]);
    assert!(build.status.success(), "{}", String::from_utf8_lossy(&build.stderr));
    let query = || run(&["search", "--json", "--", "invoice"]);
    let answer = query();
    assert!(answer.status.success(), "{}", String::from_utf8_lossy(&answer.stderr));
    assert!(String::from_utf8_lossy(&answer.stdout).contains("code.rs"));
    let cache = fs::read_dir(f.index_dir()).unwrap().next().unwrap().unwrap().path();
    let index =
        fs::read_dir(cache).unwrap().map(|p| p.unwrap().path()).find(|p| p.extension().unwrap() == "sem").unwrap();
    fs::write(index, "damaged").unwrap();
    let failed = query();
    assert!(!failed.status.success());
    assert!(String::from_utf8_lossy(&failed.stderr).contains("Unverified semantic index read"));
    assert_eq!(failed.stdout, b"");
}
