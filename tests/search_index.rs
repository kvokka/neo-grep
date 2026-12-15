//! `ng search` from the index on disk must print what the in-memory pipeline prints, whatever happened to the files.

mod common;

use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use common::{Fixture, age};

const QUERIES: [&str; 12] = [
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
    let out = command.envs(env.iter().copied()).args(["search", "-k", "10"]).args(args).output().unwrap();
    let text = |bytes| String::from_utf8(bytes).unwrap();
    Run { stdout: text(out.stdout), stderr: text(out.stderr), code: out.status.code() }
}

/// Compares the index with the in-memory pipeline for every query, from the root and for a directory. Returns whether
/// the text index gave all file lists.
#[track_caller]
fn check(f: &Fixture, what: &str) -> bool {
    let mut listed = true;
    for (cwd, dir) in [("", "."), ("", "src"), ("src", ".")] {
        for (i, query) in QUERIES.into_iter().enumerate() {
            let format = if i % 3 == 0 { &[query, dir][..] } else { &["--json", query, dir] };
            let stored = search(f, cwd, format, &[]);
            let memory = search(f, cwd, format, &[("NG_NO_INDEX", "1")]);
            assert!(stored.is_from_index(), "{what}: {format:?} in {cwd:?} did not use the index: {}", stored.stderr);
            assert!(!stored.stderr.contains("not used"), "{what}: {}", stored.stderr);
            assert!(!memory.is_from_index());
            assert_eq!((&stored.stdout, stored.code), (&memory.stdout, memory.code), "{what}: {format:?} in {cwd:?}");
            listed &= stored.listed();
        }
    }
    listed
}

/// Builds the text index and the semantic indexes of the searches that `check` makes. Returns what the builds printed.
fn build(f: &Fixture) -> String {
    let mut log = String::new();
    for (cwd, dir) in [("", "."), ("", "src"), ("src", ".")] {
        let out = f.command(env!("CARGO_BIN_EXE_ng"), cwd).args(["index", dir]).output().unwrap();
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
        .write(".gitignore", "*.lua\nsecret/\n!*.foo\n")
        .write(".sembleignore", "private.py\n")
        // ripgrep's rules, which `ng search` does not have: it enters a directory that the text index leaves out.
        .write(".ignore", "/gen/\nonly_rg.py\n")
        .write("gen/table.py", functions("generated_table", 3))
        .write("only_rg.py", "def who_sends_the_welcome_mail():\n    return 'mailer'\n")
        .write("private.py", "class SessionStoreSecret:\n    pass\n")
        .write("secret/key.py", "class SessionStore:\n    secret = 1\n")
        .write("notes.md", "SessionStore notes\n")
        .write("data.foo", "SessionStore in a file that a rule asks for\n")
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
    assert!(check(&f, "after the build"), "a clean tree needs no walk");
    let clean = search(&f, "", &["class"], &[]);
    assert!(clean.stderr.contains("chunk 0 files"), "{}", clean.stderr);

    let at = |path: &str| f.root.join(path);
    f.write("src/session_store.py", functions("load_session", 3) + "\n\nclass SessionStore:\n    changed = 1\n");
    assert!(check(&f, "a file changed"), "an edit needs no walk");
    let edited = search(&f, "", &["class"], &[]);
    assert!(edited.stderr.contains("chunk 1 files"), "{}", edited.stderr);
    fs::remove_file(at("src/billing/tax.py")).unwrap();
    fs::remove_file(at(".tools/hidden_tool.py")).unwrap();
    assert!(check(&f, "files deleted"));
    f.write("src/aaa.py", "class Invoice:\n    total = 1\n")
        .write("src/secret/new.py", "class SessionStore: pass\n")
        .write("src/fresh/deep/mail.py", "def who_sends_the_welcome_mail(): pass\n")
        .write(".tools/deep/added.py", "class SessionStoreAdded: pass\n")
        .write(".fresh/tool.py", "def the_tool_that_is_hidden(): pass\n")
        .write("gen/more.py", "def generated_numbers(): pass\n")
        .write("new.foo", "SessionStore asked for\n")
        .write("new.md", "SessionStore not asked for\n");
    assert!(check(&f, "files added"));
    fs::rename(at("src/web"), at("src/net")).unwrap();
    fs::rename(at("src/a.py"), at("src/z.py")).unwrap();
    fs::rename(at(".tools/deep/kept.py"), at(".tools/kept.py")).unwrap();
    fs::rename(at("gen/table.py"), at("gen/fields.py")).unwrap();
    assert!(check(&f, "files renamed"));
    f.write("only_rg.py", "x".repeat(1_000_001));
    check(&f, "a file became too large");

    // These change the rules.
    f.write(".sembleignore", "invoice.rs\n");
    assert!(!check(&f, "another .sembleignore"));
    fs::remove_file(at(".sembleignore")).unwrap();
    check(&f, "no .sembleignore");
    f.write("src/.gitignore", "http_client.ts\n");
    check(&f, "another .gitignore");

    let log = build(&f);
    assert!(log.contains(" files reused") && !log.contains(" 0 files reused"), "a rebuild uses the old index: {log}");
    check(&f, "after a rebuild");
    index(&f);
    assert!(check(&f, "after a rebuild of everything"));
    fs::remove_file(at("src/z.py")).unwrap();
    f.write("src/b.py", "class b:\n    again = 1\n");
    assert!(check(&f, "changes after a rebuild"));
}

/// Without a text index, and where it does not know the searched directory, the walk gives the list.
#[test]
fn the_index_works_without_the_text_index() {
    let f = fixture("sem-walk");
    index(&f);
    for extension in ["idx", "hidden"] {
        fs::remove_file(f.index_file_named(extension)).unwrap();
    }
    f.write("src/aaa.py", "class Invoice:\n    total = 1\n");
    assert!(!check(&f, "no text index"));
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

/// With more chunks than get an exact dense score by default.
#[test]
fn exact_mode_scores_every_chunk() {
    let f = Fixture::new("sem-exact");
    let words = ["session", "invoice", "retry", "parser", "socket", "cache", "token", "mail", "index", "queue", "disk"];
    let word = |n: usize| words[n % words.len()];
    for file in 0..30 {
        let function = |i: usize| {
            let (a, b, c) = (word(file + i), word(i * 7 + file / 3), word(i / 5 + file * 3));
            let body = format!("    {a}_{b} = load_{c}({a}, {b}, {i})\n").repeat(12);
            format!("def {a}_{b}_{i}({c}):\n    \"\"\"Writes the {c} of the {a} to the {b}.\"\"\"\n{body}\n")
        };
        f.write(
            &format!("src/{}/{}_{file}.py", word(file), word(file * 5)),
            (0..45).map(function).collect::<Vec<_>>().concat(),
        );
    }
    f.index();
    for query in ["how is the mail queue written to disk", "session cache", "load_token"] {
        let stored = search(&f, "", &["--json", query], &[("NG_EXACT", "1")]);
        let memory = search(&f, "", &["--json", query], &[("NG_NO_INDEX", "1")]);
        assert!(stored.is_from_index());
        assert_eq!(stored.stdout, memory.stdout);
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
