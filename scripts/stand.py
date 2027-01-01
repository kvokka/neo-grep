"""Prepare an isolated CLI installation. The operator runs the printed steps."""

import fcntl
import os
from pathlib import Path
import re
from shlex import quote
import shutil
import subprocess
import sys


FETCH_TOOLS = ("mise", "sh", "mkdir", "mktemp", "mv", "rm")


def missing(message):
    print(message, file=sys.stderr)
    sys.exit(75)


def candidate():
    source = os.getenv("STAND_REPO_PLATFORM") or os.getenv("STAND_REPO_NEO_GREP")
    if not source:
        missing("Set STAND_REPO_PLATFORM to the candidate worktree.")
    repo = Path(source).resolve()
    try:
        top, head = subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "--show-toplevel", "--verify", "HEAD"],
            env={"PATH": os.environ["PATH"]}, text=True, timeout=10, stderr=subprocess.PIPE,
        ).splitlines()
    except (ValueError, subprocess.CalledProcessError):
        missing("Set STAND_REPO_PLATFORM to a Git worktree with a commit.")
    if Path(top) != repo:
        missing("Set STAND_REPO_PLATFORM to the root of the candidate worktree.")
    return repo, head


def prepare(root, tools):
    for name in ("home", "search", "no-curl", "slow", "bin", "tmp"):
        folder = root / name
        if folder.is_symlink():
            sys.exit(f"Refusing to follow {folder}")
        folder.mkdir(exist_ok=True)
    for name, path in tools.items():
        folder = "no-curl" if name in FETCH_TOOLS else "bin"
        link = root / folder / name
        if not link.is_symlink():
            link.symlink_to(path)
        elif link.readlink() != path:
            sys.exit(f"Tool changed at {link}. Run mise run stand:down first.")
    # Allow the 16 MB weights to finish within curl's 120 second limit.
    config = root / "slow/.curlrc"
    if not config.exists():
        with config.open("x") as file:
            file.write("limit-rate = 256K\n")


def instructions(root, repo, head):
    path = f"{root}/bin:{root}/no-curl:{os.defpath}"
    shell = f'env -i HOME={quote(str(root / "home"))} TMPDIR={quote(str(root / "tmp"))} PATH={quote(path)} sh -i'
    print(f"""# Candidate {head}
# Open the disposable shell. Resume here on a second start.
(cd {quote(str(root))} && {shell})

# In a new stand, clone the candidate and verify the commit before trust.
git clone --no-local --no-checkout {quote(str(repo))} neo-grep
cd neo-grep
git fetch origin {head}
git checkout --detach {head}
git rev-parse HEAD
# Compare with the candidate above and review the checkout before continuing.
mise trust
mise install
# Expect a missing curl error. This PATH applies to one command only.
PATH="$HOME/../no-curl" mise run fetch-models
command -v curl
# Press Ctrl-C during a transfer. Check models/ for partial files.
CURL_HOME="$HOME/../slow" mise run fetch-models
# Retry at normal speed.
mise run fetch-models
mise x -- cargo build --locked --release
export PATH="$PWD/target/release:$PATH"
ng --version
# Follow docs/first-search.md from the separate search directory.
cd "$HOME/../search"
# For an offline shell on hosts with user and network namespaces, run
# unshare --user --map-root-user --net sh -i
# If unshare is missing or denied, report offline use as unverified.
# Exit the disposable shells before running mise run stand:down on the host.""")


def identity(root):
    # A copied marker must never authorize removal of another directory.
    info = root.stat()
    return f"{root.name} {info.st_dev} {info.st_ino}\n"


def run(state, name, up):
    root = state / f"neo-grep-{name}"
    marker = root / ".owner"
    if root.is_symlink():
        sys.exit(f"Refusing to follow {root}")
    if root.exists():
        if marker.is_symlink() or not marker.is_file() or marker.read_text() != identity(root):
            sys.exit(f"Refusing to use unowned directory {root}")
        if not up:
            shutil.rmtree(root)
            print(f"Removed {root}", file=sys.stderr)
    if not up:
        return

    if sys.platform != "linux":
        missing("Run stand:up on Linux.")
    tools = {}
    for tool in (*FETCH_TOOLS, "git", "cc", "curl", "cat", "env"):
        path = shutil.which(tool)
        if not path:
            missing(f"Install {tool} on PATH and retry mise run stand:up.")
        tools[tool] = Path(path).absolute()
    repo, head = candidate()
    if state.is_relative_to(repo) or state.is_relative_to(Path.cwd()):
        sys.exit("Choose STAND_STATE outside both worktrees.")
    if not root.exists():
        root.mkdir(mode=0o700)
        with marker.open("x") as file:
            file.write(identity(root))
    prepare(root, tools)
    instructions(root, repo, head)


def main():
    name = os.getenv("STAND_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        missing("Set STAND_ID to a name using letters, digits, dots, underscores or hyphens.")
    folder = os.getenv("STAND_STATE")
    if not folder or not Path(folder).is_dir():
        missing("Set STAND_STATE to an existing private directory.")
    state = Path(folder).resolve()
    if os.pathsep in str(state):
        missing("Choose a STAND_STATE directory without the PATH separator ':'.")
    # Serialize startup and shutdown without leaving a lock file in shared state.
    fd = os.open(state, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(state, name, sys.argv[1] == "up")
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        sys.exit(f"Cannot prepare or remove the stand: {error}")
