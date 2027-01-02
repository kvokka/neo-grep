//! A source tree in a temp directory, and `ng` and `rg` run on it.

mod environment;

use std::fs::{self, File};
use std::io::{BufRead, BufReader, Lines, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdout, Command, Stdio};
use std::time::{Duration, UNIX_EPOCH};

use serde_json::{Value, json};

/// # Panics
/// Fails the prerequisite unless the operating system refused access.
#[track_caller]
pub fn denied<T>(result: std::io::Result<T>) {
    assert_eq!(
        result.err().map(|e| e.kind()),
        Some(std::io::ErrorKind::PermissionDenied),
        "Run as an unprivileged user on a filesystem that enforces mode 000"
    );
}

pub struct Fixture {
    dir: tempfile::TempDir,
    pub root: PathBuf,
}

/// What a run printed. The lines are sorted unless `--sort path` is in the arguments: the order of files is not defined.
#[derive(Debug, PartialEq)]
pub struct Output {
    pub lines: Vec<String>,
    pub code: Option<i32>,
}

pub struct Run {
    pub output: Output,
    pub stderr: String,
    /// Whether the index answered. Without this a test of the index could pass on the walk.
    pub indexed: bool,
}

impl Fixture {
    /// # Panics
    /// Fails the test if the temporary tree cannot be created.
    #[must_use]
    pub fn new(name: &str) -> Self {
        let dir = tempfile::Builder::new().prefix(&format!("ng-test-{name}-")).tempdir().unwrap();
        let root = dir.path().join("root");
        fs::create_dir_all(&root).unwrap();
        fs::create_dir_all(dir.path().join("home/.config/git")).unwrap();
        Self { dir, root }
    }

    /// Writes a file below the root; `../` reaches the directory around it, which has `home`, too.
    ///
    /// # Panics
    /// Fails the test if the test data cannot be written.
    pub fn write(&self, path: &str, content: impl AsRef<[u8]>) -> &Self {
        let path = self.root.join(path);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, content).unwrap();
        self
    }

    /// Builds the index, after the files got an old modification time: a file written a moment ago counts as changed
    /// and is always searched, which would hide a candidate that the index lost.
    pub fn index(&self) {
        self.index_with(&[]);
    }

    /// `index` with what `ng grep --hidden` and `ng grep -u` need.
    pub fn index_all(&self) {
        self.index_with(&["--only", "text", "--hidden", "--no-ignore"]);
    }

    fn index_with(&self, args: &[&str]) {
        age(self.dir.path());
        // The kernel sets the change time, so that can only be outwaited.
        std::thread::sleep(Duration::from_millis(50));
        let run = self.command(env!("CARGO_BIN_EXE_ng"), "").arg("index").args(args).output().unwrap();
        assert!(run.status.success(), "{}", String::from_utf8_lossy(&run.stderr));
    }

    #[must_use]
    pub fn command(&self, program: &str, cwd: &str) -> Command {
        let mut command = environment::command(program, &self.dir.path().join("home"));
        command
            .current_dir(self.root.join(cwd))
            .env("NG_INDEX_DIR", self.index_dir())
            .env("NG_AUTO_INDEX", "0")
            .env("NG_TRACE", "1")
            .stdin(Stdio::null());
        command
    }

    #[must_use]
    pub fn index_dir(&self) -> PathBuf {
        self.dir.path().join("cache")
    }

    #[must_use]
    pub fn index_file(&self) -> PathBuf {
        self.index_file_named("idx")
    }

    /// # Panics
    /// Fails the test if the cache lacks a matching file.
    #[must_use]
    pub fn index_file_named(&self, extension: &str) -> PathBuf {
        let mut files = fs::read_dir(self.index_dir()).unwrap().map(|entry| entry.unwrap().path());
        files.find(|path| path.extension().is_some_and(|ext| ext == extension)).unwrap()
    }

    /// `ng grep` with `args` in the directory `cwd` of the tree.
    #[must_use]
    pub fn ng_in(&self, cwd: &str, args: &[&str], env: &[(&str, &str)]) -> Run {
        let mut command = self.command(env!("CARGO_BIN_EXE_ng"), cwd);
        run(command.envs(env.iter().copied()).arg("grep").args(args))
    }

    #[must_use]
    pub fn ng(&self, args: &[&str]) -> Run {
        self.ng_in("", args, &[])
    }

    /// `rg -n` with the same arguments.
    #[must_use]
    pub fn rg_in(&self, cwd: &str, args: &[&str]) -> Output {
        run(self.command("rg", cwd).arg("-n").args(args)).output
    }
}

fn run(command: &mut Command) -> Run {
    let out = command.output().unwrap();
    // Only ripgrep prints a summary. Keep any unexpected one from ng visible to the comparison.
    let ripgrep_json = command.get_program() == "rg" && command.get_args().any(|arg| arg == "--json");
    // A NUL byte ends a path then, and is content otherwise.
    let null = command.get_args().any(|arg| arg == "-0" || arg == "--null");
    let mut lines: Vec<String> = out
        .stdout
        .split_inclusive(|&b| b == b'\n' || b == 0 && null)
        .filter(|line| {
            !ripgrep_json || !serde_json::from_slice::<Value>(line).is_ok_and(|row| row["type"] == "summary")
        })
        .map(|line| line.escape_ascii().to_string())
        .map(|line| without_elapsed(&line))
        .collect();
    if !command.get_args().any(|arg| arg == "path") {
        lines.sort_unstable();
    }
    let stderr = String::from_utf8_lossy(&out.stderr).into_owned();
    let indexed = stderr.contains("ng trace: candidates");
    Run { output: Output { lines, code: out.status.code() }, stderr, indexed }
}

/// A JSON record without its run time.
fn without_elapsed(line: &str) -> String {
    let Some((before, rest)) = line.split_once(r#"\"elapsed\":{"#) else { return line.to_owned() };
    let (_, after) = rest.split_once('}').unwrap();
    format!("{before}{after}")
}

/// Sets an old modification time on everything below `dir`.
///
/// # Panics
/// Fails the test if the directory cannot be read.
pub fn age(dir: &Path) {
    for entry in fs::read_dir(dir).unwrap() {
        let entry = entry.unwrap();
        if entry.file_type().unwrap().is_dir() {
            age(&entry.path());
        } else if entry.file_type().unwrap().is_file() {
            set_old(&entry.path());
        }
    }
    set_old(dir);
}

/// # Panics
/// Fails the test if an open file rejects the timestamp.
pub fn set_old(path: &Path) {
    // A file that its test made unreadable keeps its time.
    if let Ok(file) = File::open(path) {
        file.set_modified(UNIX_EPOCH + Duration::from_secs(1_000_000_000)).unwrap();
    }
}

/// Close the client on assertion failure so the server can cancel its own children.
pub struct ServerProcess(pub Child);

impl Drop for ServerProcess {
    fn drop(&mut self) {
        drop(self.0.stdin.take());
        for _ in 0..100 {
            if let Ok(Some(_)) = self.0.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(10));
        }
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

/// A running `ng mcp`.
pub struct Server {
    process: ServerProcess,
    answers: Lines<BufReader<ChildStdout>>,
}

impl Server {
    /// # Panics
    /// Fails the test if the server fails to start.
    #[must_use]
    pub fn start(mut command: Command) -> Self {
        let command = command.arg("mcp").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
        let mut process = command.spawn().unwrap();
        let answers = BufReader::new(process.stdout.take().unwrap()).lines();
        Self { process: ServerProcess(process), answers }
    }

    /// # Panics
    /// Fails the test if the server closes its input.
    pub fn send(&mut self, line: &str) {
        writeln!(self.process.0.stdin.as_mut().unwrap(), "{line}").unwrap();
    }

    /// # Panics
    /// Fails the test if the server closes its output or writes invalid JSON.
    pub fn read(&mut self) -> Value {
        serde_json::from_str(&self.answers.next().expect("the server has ended").unwrap()).unwrap()
    }

    /// # Panics
    /// Fails the test if the reply has the wrong ID or protocol version.
    pub fn ask(&mut self, method: &str, params: &Value) -> Value {
        self.send(&json!({ "jsonrpc": "2.0", "id": "a", "method": method, "params": params }).to_string());
        let answer = self.read();
        assert_eq!((&answer["jsonrpc"], &answer["id"]), (&json!("2.0"), &json!("a")), "{answer}");
        answer
    }

    /// The text that a tool returns, and whether it is an error.
    ///
    /// # Panics
    /// Fails the test if the reply lacks a text result or error flag.
    pub fn call(&mut self, tool: &str, arguments: &Value) -> (String, bool) {
        let answer = self.ask("tools/call", &json!({ "name": tool, "arguments": arguments }));
        let result = &answer["result"];
        assert_eq!(result["content"][0]["type"], "text", "{answer}");
        (result["content"][0]["text"].as_str().unwrap().to_owned(), result["isError"].as_bool().unwrap())
    }

    #[must_use]
    pub fn id(&self) -> u32 {
        self.process.0.id()
    }

    /// Ends it as a client does.
    ///
    /// # Panics
    /// Fails the test if the server fails or sends another answer.
    pub fn stop(mut self) {
        drop(self.process.0.stdin.take());
        assert!(self.process.0.wait().unwrap().success());
        assert!(self.answers.next().is_none());
    }
}
