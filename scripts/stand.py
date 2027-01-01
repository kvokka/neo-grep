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
STATE_GUIDANCE = ("Set STAND_STATE to an accessible private writable directory with user extended attributes "
                  "and retry mise run stand:up.")


def missing(message):
    print(message, file=sys.stderr)
    sys.exit(75)


def state_access(error):
    if error.errno not in (errno.EACCES, errno.EPERM, errno.EROFS):
        raise error
    missing(STATE_GUIDANCE)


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


def instructions(root, repo, head):
    path = f"{root}/bin:{root}/no-curl:{os.defpath}"
    env = f'env -i HOME={quote(str(root / "home"))} TMPDIR={quote(str(root / "tmp"))}'
    release = root / "neo-grep/target/release"
    offline = f'{env} PATH={quote(f"{release}:{os.defpath}")}'
    # Keep nono's audit log outside the paths the offline shell can write.
    audit = f'XDG_STATE_HOME=${{XDG_STATE_HOME:-{quote(str(root))}}}'
    access = f'--allow {quote(str(root / "search"))} --allow {quote(str(root / "tmp"))}'
    binary = quote(str(release / "ng"))
    print(f"""# Candidate {head}
# Open the disposable shell. Resume here on a second start.
(cd {quote(str(root))} && {env} PATH={quote(path)} sh -i)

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
# For an offline check on a fresh stand, complete the build above first.
# Start a shell in a new network namespace.
cd "$HOME/../search"
# Compare readlink /proc/self/ns/net before and after unshare. The IDs must differ.
unshare --user --map-root-user --net sh -i

# If unshare is missing or denied, exit to the host and run the nono command there.
# Keep --profile default so nono does not inherit access to the audit directory.
# If nono cannot write its log or reports an overlap with protected state,
# export XDG_STATE_HOME in the host shell and retry. Use a private directory
# outside /tmp, the host's temporary directory and the stand profile.
{audit} nono run --profile default --block-net {access} --read-file {binary} -- {offline} /bin/sh -ec 'cd "$HOME/../search" && exec /bin/sh -i'
# Check that nono reports "net  outbound blocked" before you continue.
# If neither method works or the launcher fails, stop. Offline use is unverified.
# In the isolated shell, check command -v ng and ng --version.
# Follow docs/first-search.md here. Compare shop.rs byte for byte before and after.
# Exit all shells you opened and confirm they stopped before reporting results.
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
        try:
            stage = reserve(root, key, root.name.encode())
        except OSError as error:
            state_access(error)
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
        missing(STATE_GUIDANCE if up and folder else "Set STAND_STATE to an existing private directory.")
    state = Path(folder).resolve()
    if os.pathsep in str(state):
        missing("Choose a STAND_STATE directory without the PATH separator ':'.")
    # Serialize startup and shutdown without leaving a lock file in shared state.
    try:
        # Looking up "." requires search permission. Opening the directory alone only requires read access.
        fd = os.open(os.path.join(state, ".") if up else state, os.O_DIRECTORY)
    except OSError as error:
        if not up:
            raise
        state_access(error)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(state, name, up)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        if error.errno == errno.ENOTSUP:
            missing("Choose STAND_STATE on a filesystem with user extended attributes.")
        sys.exit(f"Cannot prepare or remove the stand: {error}")
