use std::path::Path;
use std::process::Command;

/// Keep mise's reference tools, but no credentials, global ignore rules or search settings.
pub fn command(program: &str, home: &Path) -> Command {
    let mut command = Command::new(program);
    command
        .env_clear()
        .env("PATH", std::env::var_os("PATH_FOR_TESTS").or_else(|| std::env::var_os("PATH")).expect("mise sets PATH"))
        .env("HOME", home)
        .env("XDG_CONFIG_HOME", home.join(".config"));
    command
}
