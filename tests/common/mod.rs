//! A source tree in a temp directory, and `ng` and `rg` run on it.

#![allow(dead_code)] // each test file uses its part

use std::fs::{self, File};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, UNIX_EPOCH};

pub struct Fixture {
    dir: PathBuf,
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
    pub fn new(name: &str) -> Self {
        let dir = std::env::temp_dir().join(format!("ng-test-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let root = dir.join("root");
        fs::create_dir_all(&root).unwrap();
        fs::create_dir_all(dir.join("home/.config/git")).unwrap();
        Self { dir, root }
    }

    /// Writes a file below the root; `../` reaches the directory around it, which has `home`, too.
    pub fn write(&self, path: &str, content: impl AsRef<[u8]>) -> &Self {
        let path = self.root.join(path);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, content).unwrap();
        self
    }

    /// Builds the index, after the files got an old modification time: a file written a moment ago counts as changed
    /// and is always searched, which would hide a candidate that the index lost.
    pub fn index(&self) -> &Self {
        self.index_with(&[])
    }

    /// `index` with what `ng grep --hidden` needs.
    pub fn index_hidden(&self) -> &Self {
        self.index_with(&["--only", "text", "--hidden"])
    }

    fn index_with(&self, args: &[&str]) -> &Self {
        age(&self.dir);
        // The kernel sets the change time, so that can only be outwaited.
        std::thread::sleep(Duration::from_millis(50));
        let run = self.command(env!("CARGO_BIN_EXE_ng"), "").arg("index").args(args).output().unwrap();
        assert!(run.status.success(), "{}", String::from_utf8_lossy(&run.stderr));
        self
    }

    pub fn command(&self, program: &str, cwd: &str) -> Command {
        let mut command = Command::new(program);
        for name in ["NG_NO_INDEX", "NG_NO_SPLIT", "RIPGREP_CONFIG_PATH", "GIT_CONFIG_GLOBAL", "XDG_CACHE_HOME"] {
            command.env_remove(name);
        }
        command
            .current_dir(self.root.join(cwd))
            .env("HOME", self.dir.join("home"))
            .env("XDG_CONFIG_HOME", self.dir.join("home/.config"))
            .env("NG_INDEX_DIR", self.dir.join("cache"))
            .env("NG_AUTO_INDEX", "0")
            .env("NG_TRACE", "1")
            .stdin(Stdio::null());
        command
    }

    pub fn index_dir(&self) -> PathBuf {
        self.dir.join("cache")
    }

    pub fn index_file(&self) -> PathBuf {
        self.index_file_named("idx")
    }

    pub fn index_file_named(&self, extension: &str) -> PathBuf {
        let mut files = fs::read_dir(self.index_dir()).unwrap().map(|entry| entry.unwrap().path());
        files.find(|path| path.extension().is_some_and(|ext| ext == extension)).unwrap()
    }

    /// `ng grep` with `args` in the directory `cwd` of the tree.
    pub fn ng_in(&self, cwd: &str, args: &[&str], env: &[(&str, &str)]) -> Run {
        let mut command = self.command(env!("CARGO_BIN_EXE_ng"), cwd);
        run(command.envs(env.iter().copied()).arg("grep").args(args))
    }

    pub fn ng(&self, args: &[&str]) -> Run {
        self.ng_in("", args, &[])
    }

    /// `rg -n` with the same arguments.
    pub fn rg_in(&self, cwd: &str, args: &[&str]) -> Output {
        run(self.command("rg", cwd).arg("-n").args(args)).output
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        if !std::thread::panicking() {
            let _ = fs::remove_dir_all(&self.dir);
        }
    }
}

fn run(command: &mut Command) -> Run {
    let out = command.output().unwrap();
    // A NUL byte ends a path then, and is content otherwise.
    let null = command.get_args().any(|arg| arg == "-0" || arg == "--null");
    let mut lines: Vec<String> = out
        .stdout
        .split_inclusive(|&b| b == b'\n' || b == 0 && null)
        .map(|line| line.escape_ascii().to_string())
        .filter(|line| !line.contains(r#"\"elapsed_total\":"#)) // the summary record, which `ng` does not print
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

pub fn has_rg() -> bool {
    let found = Command::new("rg").arg("--version").output().is_ok();
    if !found {
        eprintln!("rg is not on PATH: the comparison with ripgrep is skipped");
    }
    found
}

/// Sets an old modification time on everything below `dir`.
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

pub fn set_old(path: &Path) {
    // A file that its test made unreadable keeps its time.
    if let Ok(file) = File::open(path) {
        file.set_modified(UNIX_EPOCH + Duration::from_secs(1_000_000_000)).unwrap();
    }
}
