"""Prepare an isolated CLI installation. The operator runs the printed steps."""

import errno
import fcntl
import os
from pathlib import Path
import re
import secrets
from shlex import quote
import shutil
import stat
import subprocess
import sys


FETCH_TOOLS = ("mise", "sh", "mkdir", "mktemp", "mv", "rm", "sha256sum")


def missing(message):
    print(message, file=sys.stderr)
    sys.exit(75)


def state_access():
    missing("Restore access to STAND_STATE or set it to an accessible private writable directory "
            f"with user extended attributes and retry mise run stand:{sys.argv[1]}.")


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
    if config.is_symlink():
        sys.exit(f"Refusing to follow {config}")
    if not config.exists():
        with config.open("x") as file:
            file.write("limit-rate = 256K\n")


SHARED_INDEX = r"""# Shared index
# In the same sh shell, still in neo-grep, paste through the line PY.
# Ctrl-C stops the check and its writers. On error, stop and exit the shell.
# The stand keeps each disposable repository under TMPDIR until stand:down.
"$python" -Iu - <<'PY'
import errno
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

# Treat closing the terminal or stopping this script like Ctrl-C.
signal.signal(signal.SIGHUP, signal.default_int_handler)
signal.signal(signal.SIGTERM, signal.default_int_handler)
home = Path(tempfile.mkdtemp(dir=os.environ["TMPDIR"]))
repo = home / "repo"
print("Shared index check in", repo)
os.environ.update(HOME=str(home), NG_INDEX_DIR="")
subprocess.run(["git", "init", "-q", repo], check=True, timeout=10)
source = repo / "shop.rs"
original = b"fn checkout() { charge(order); }\n"
source.write_bytes(original)
left, right = repo / "left", repo / "right"
left.mkdir()
right.mkdir()

# Each sibling needs its own launch lock. Leave both in place.
for directory in (left, right):
    subprocess.run(["ng", "index"], cwd=directory, check=True, timeout=10)
    assert source.read_bytes() == original
index, = repo.glob("*.idx")
for directory in (left, right):
    assert (directory / index.with_suffix(".lock").name).is_file()
# A new lock or recent Git ignore rule can force a walk. Leave the tree
# quiet for more than two seconds before rebuilding the root index.
time.sleep(3)

def snapshot():
    assert source.read_bytes() == original
    info = index.stat()
    return info.st_ino, info.st_ctime_ns, index.read_bytes()

before = snapshot()
print("Earlier index", before[0])
# The builder reads Git settings after locking. Hold that read open
# outside the repository until the other command has exited.
pipe = home / ".gitconfig"
os.mkfifo(pipe)
with subprocess.Popen(["ng", "index"], cwd=left) as first:
    try:
        deadline = time.monotonic() + 5
        while True:
            try:
                writer = os.open(pipe, os.O_WRONLY | os.O_NONBLOCK)
                break
            except OSError as error:
                if error.errno != errno.ENXIO or first.poll() is not None or time.monotonic() >= deadline:
                    raise
                time.sleep(0.01)
        with os.fdopen(writer, "w"):
            pipe.unlink()
            second = subprocess.run(["ng", "index"], cwd=right, capture_output=True, timeout=5)
            sys.stderr.buffer.write(second.stderr)
            second.check_returncode()
            assert not second.stdout and second.stderr == b"ng: another process is building the index\n"
            assert first.poll() is None and snapshot() == before
            print("right exited", second.returncode, "while left was running. Index", index.stat().st_ino)
        # Closing the pipe releases the first writer.
        first.wait(timeout=10)
        assert first.returncode == 0
    finally:
        if first.poll() is None:
            first.terminate()
            try:
                first.wait(timeout=2)
            except subprocess.TimeoutExpired:
                first.kill()

replacement = snapshot()
assert replacement[0] != before[0]
print("left exited", first.returncode, "and replaced the index with", replacement[0])
query = ["ng", "grep", "-t", "rust", "charge", "."]
indexed = subprocess.run(query, cwd=repo, env=dict(os.environ, NG_AUTO_INDEX="0", NG_TRACE="1"),
                         capture_output=True, check=True, timeout=10)
sys.stderr.buffer.write(indexed.stderr)
assert b"ng trace: candidates:" in indexed.stderr and snapshot() == replacement
walked = subprocess.run(query, cwd=repo, env=dict(os.environ, NG_NO_INDEX="1"),
                        stdout=subprocess.PIPE, check=True, timeout=10)
assert indexed.stdout == walked.stdout and walked.stdout and snapshot() == replacement
sys.stdout.buffer.write(indexed.stdout + walked.stdout)
print("Source unchanged")
PY
# Expect another builder on stderr, two zero exits, a new index number,
# a candidates trace, two identical matches and Source unchanged."""


def instructions(root, repo, head):
    path = f"{root}/bin:{root}/no-curl:{os.defpath}"
    env = f'env -i HOME={quote(str(root / "home"))} TMPDIR={quote(str(root / "tmp"))}'
    # mise stops before the ceiling directory. Include only the checkout below it.
    isolated = (f"MISE_CEILING_PATHS={quote(str(root))} MISE_OVERRIDE_CONFIG_FILENAMES=mise.toml "
                "MISE_SYSTEM_CONFIG_DIR=/dev/null MISE_CONFIG_DIR=/dev/null")
    release = root / "neo-grep/target/release"
    offline = f'{env} PATH={quote(f"{release}:{os.defpath}")}'
    # Keep nono's audit log outside the paths the offline shell can write.
    audit = f'XDG_STATE_HOME=${{XDG_STATE_HOME:-{quote(str(root))}}}'
    access = f'--allow {quote(str(root / "search"))} --allow {quote(str(root / "tmp"))}'
    binary = quote(str(release / "ng"))
    identify = f"""expected={binary}
actual=$(command -v ng)
echo "Expected $expected"
echo "Selected $actual"
test "$actual" = "$expected"
test "$(readlink -f "$actual")" = "$expected"
ng --version"""
    print(f"""# Candidate {head}
# Open the disposable shell.
(cd {quote(str(root))} && {env} {isolated} PATH={quote(path)} sh -i)

# To resume after a successful build, run cd neo-grep and git rev-parse HEAD.
# Stop on error or if the hash differs from the candidate above.
# Repeat git diff and the tool check after mise install below, then skip to
# export PATH="$PWD/target/release:$PATH". A mismatch leaves verification open.
# Repeat through python=$(mise which python) before the shared index check.

# In a new stand, run one command at a time. Except for the two download
# tests below, stop on any error. A reused installation cannot verify a clean install.
git clone --no-local --no-checkout {quote(str(repo))} neo-grep
cd neo-grep
git fetch origin {head}
git checkout --detach {head}
git rev-parse HEAD
# Stop if the hash differs from the candidate above. Review the checkout before trust.
mise trust
mise config ls --no-truncate
# Stop unless only the candidate mise.toml appears.
mise install
git diff --exit-code HEAD -- mise.toml mise.lock tasks.toml Cargo.lock
mise x -- python -I scripts/verify_tools.py
# Keep the configuration path and every requested and locked version.
# Expect a missing curl error. This PATH applies to one command only.
PATH="$HOME/../no-curl" mise run fetch-models
command -v curl
# Press Ctrl-C during a transfer. Check models/ for partial files.
CURL_HOME="$HOME/../slow" mise run fetch-models
# Retry at normal speed. All four downloads must pass their checksum checks.
mise run fetch-models
mise x -- cargo build --locked --release
export PATH="$PWD/target/release:$PATH"
# Paste through RELEASE. Stop on failure. Save both paths and the version.
sh -e <<'RELEASE'
{identify}
RELEASE
python=$(mise which python)

{SHARED_INDEX}

# Offline use
# In the disposable shell, start a shell in a new network namespace.
cd "$HOME/../search"
readlink /proc/self/ns/net
unshare --user --map-root-user --net sh -i
# Inside the new shell, compare IDs. If they differ, skip nono. If equal, exit.
readlink /proc/self/ns/net

# If unshare failed or the IDs matched, exit to the host. Run nono there.
# Keep --profile default so nono does not inherit access to the audit directory.
# If nono cannot write its log or reports an overlap with protected state,
# export XDG_STATE_HOME in the host shell and retry. Use a private directory
# outside /tmp, the host's temporary directory and the stand profile.
{audit} nono run --profile default --block-net {access} --read-file {binary} -- {offline} /bin/sh -ec 'cd "$HOME/../search" && exec /bin/sh -i'
# For nono, require both "net  outbound blocked" and a working shell.
# If neither method works or you cannot confirm isolation, stop. Offline use is unverified.
# In the isolated shell in search, repeat the RELEASE block above.
# Save both comparisons. Replace the same private prefix with STAND in each.
# Stop on any path or version difference, even if another ng reports the same version.

# Only after a clean installation and confirmed isolation, paste through OFFLINE.
# Start with an empty search directory. The block checks all three results
# against docs/first-search.md and stops on any error or mismatch.
sh -eC <<'OFFLINE'
{identify}
cat > shop.rs <<'RUST'
fn checkout() {{
    // charge(order) after validation
    charge(order);
}}
RUST
original=$(sha256sum shop.rs)
result=$(ng grep -F 'charge(' shop.rs)
echo "$result"
test "$result" = '2:    // charge(order) after validation
3:    charge(order);'
result=$(ng ast -l rust -p 'charge($A)' shop.rs)
echo "$result"
test "$result" = 'shop.rs:3:5: charge(order)'
result=$(ng search -k 1 'where do we charge an order' .)
echo "$result"
test "$result" = 'shop.rs:1-4
1: fn checkout() {{
2:     // charge(order) after validation
3:     charge(order);
4: }}'
printf '%s\\n' "$original" | sha256sum -c -
printf 'Candidate %s\\n' {head}
ng --version
date -u '+%Y-%m-%dT%H:%M:%SZ'
OFFLINE
# Expect shop.rs: OK, the candidate, its ng version and the UTC completion time.
# Keep verification open if any step failed or is incomplete. Never combine runs.
# Type exit in each test shell. Confirm all have closed before cleanup.
# The workflow runs stand:down on the host.""")


def identity(folder, root):
    # A copied marker must never authorize removal of another directory.
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode):
        sys.exit(f"Refusing to use {folder} as a directory")
    return f"{root.name} {info.st_dev} {info.st_ino}\n".encode()


def ownership(root):
    try:
        expected = identity(root, root)
    except FileNotFoundError:
        return None
    marker = root / ".owner"
    if marker.is_symlink() or not marker.is_file() or marker.read_bytes() != expected:
        sys.exit(f"Refusing to use unowned directory {root}")
    return expected


def require_absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return
    sys.exit(f"Refusing to replace {path}")


def reserve(root, key, owner):
    stage = root.parent / f".ng-{secrets.token_hex(16)}"
    require_absent(stage)
    os.setxattr(root.parent, key, stage.name.encode() + b" " + owner, os.XATTR_CREATE)
    return stage


def recover(root, key):
    # The state directory outlives rmtree. Its attribute is updated atomically
    # and only names a private staging slot, never a published stand.
    try:
        record = os.getxattr(root.parent, key)
    except OSError as error:
        if error.errno == errno.ENODATA:
            return False
        raise
    token, _, owner = record.partition(b" ")
    if not re.fullmatch(rb"\.ng-[0-9a-f]{32}", token) or owner.split(b" ")[0] != root.name.encode():
        sys.exit(f"Refusing invalid reservation for {root}")
    stage = root.parent / token.decode()
    try:
        expected = identity(stage, root)
    except FileNotFoundError:
        # Interrupted before mkdir, after publication or after the final rmdir.
        pass
    else:
        if owner == root.name.encode():
            # Only mkdir can precede the inode record. Never recurse here.
            stage.rmdir()
        elif owner == expected:
            shutil.rmtree(stage)
        else:
            sys.exit(f"Refusing to remove unowned directory {stage}")
    os.removexattr(root.parent, key)
    return True


def prerequisites(state):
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
    return tools, repo, head


def run(state, name, up):
    root = state / f"neo-grep-{name}"
    if up:
        tools, repo, head = prerequisites(state)
    owner = ownership(root)
    key = f"user.ng.{name}"
    if recover(root, key):
        print(f"Cleared interrupted setup or removal for {root}", file=sys.stderr)

    if not up:
        if owner:
            stage = reserve(root, key, owner)
            root.rename(stage)
            recover(root, key)
            print(f"Removed {root}", file=sys.stderr)
        return

    if owner:
        prepare(root, tools)
    else:
        # Reserve the empty slot before mkdir, then bind the reservation to
        # its inode before creating even the first byte of the marker.
        stage = reserve(root, key, root.name.encode())
        stage.mkdir(mode=0o700)
        owner = identity(stage, root)
        os.setxattr(state, key, stage.name.encode() + b" " + owner, os.XATTR_REPLACE)
        (stage / ".owner").write_bytes(owner)
        prepare(stage, tools)
        require_absent(root)
        stage.rename(root)
        os.removexattr(state, key)
    instructions(root, repo, head)


def main():
    name = os.getenv("STAND_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        missing("Set STAND_ID to a name using letters, digits, dots, underscores or hyphens.")
    up = sys.argv[1] == "up"
    folder = os.getenv("STAND_STATE")
    if not folder or not Path(folder).is_dir():
        state_access()
    state = Path(folder).resolve()
    if os.pathsep in str(state):
        missing("Choose a STAND_STATE directory without the PATH separator ':'.")
    # Serialize startup and shutdown without leaving a lock file in shared state.
    fd = os.open(state, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # rmtree could empty a reservation before its final rmdir fails.
        if not os.access(state, os.W_OK | os.X_OK):
            state_access()
        run(state, name, up)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            state_access()
        if error.errno == errno.ENOTSUP:
            missing("Choose STAND_STATE on a filesystem with user extended attributes.")
        sys.exit(f"Cannot prepare or remove the stand: {error}")
