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


def instructions(root, repo, head, fresh):
    path = f"{root}/bin:{root}/no-curl:{os.defpath}"
    env = f'env -i HOME={quote(str(root / "home"))} TMPDIR={quote(str(root / "tmp"))}'
    # mise stops before the ceiling directory. Include only the checkout below it.
    isolated = (f"MISE_CEILING_PATHS={quote(str(root))} MISE_OVERRIDE_CONFIG_FILENAMES=mise.toml "
                "MISE_SYSTEM_CONFIG_DIR=/dev/null MISE_CONFIG_DIR=/dev/null")
    release = root / "neo-grep/target/release"
    offline = f'{env} PATH={quote(f"{release}:{os.defpath}")} STAND_NONO=1'
    audit = f'XDG_STATE_HOME=${{XDG_STATE_HOME:-{quote(str(root))}}}'
    access = f'--allow {quote(str(root / "search"))} --allow {quote(str(root / "tmp"))}'
    binary = quote(str(release / "ng"))
    # Bind each set of files to the binary that produced them. SAVE recomputes
    # the complete lists so a truncated checksum file cannot omit an input.
    records = {
        "built": "identity tools downloads build",
        "compared": "identity checked collisions shared",
        "recovered": "identity checked failed interrupted",
        "completed": "identity recovered offline",
    }
    verify = {name: f'sums=$(sha256sum {parts})\ntest "$sums" = "$(cat {name})"'
              for name, parts in records.items()}
    verify_all = "\n".join(verify.values())
    results = "tools downloads build collisions shared failed interrupted offline"
    revision = f"""commit=$(git rev-parse HEAD)
printf 'Candidate %s\\n' "$commit"
test "$commit" = {head}"""
    inputs = "git diff --exit-code HEAD -- mise.toml mise.lock tasks.toml Cargo.lock"
    identify = f"""root={quote(str(root))}
expected={binary}
actual=$(command -v ng)
printf 'Expected %s\\nSelected %s\\n' "$expected" "$actual"
test "$actual" = "$expected"
test "$(readlink -f "$actual")" = "$expected"
version=$(ng --version)
printf '%s\\n' "$version"
digest=$(sha256sum < "$actual")
identity=$(printf '%s\\n' {head} "$actual" "$version" "$digest")
paths=$(printf 'Expected STAND%s\\nSelected STAND%s\\nPaths match\\n' "${{expected#"$root"}}" "${{actual#"$root"}}")"""
    print(f"""# Candidate {head}
# {"Fresh profile" if fresh else "Resumed profile. Use a fresh ID for installation verification."}
# Open the disposable shell. Stop on any error. Even on failure, type exit
# in each test shell and confirm all have closed before stand:down on the host.
(cd {quote(str(root))} && {env} {isolated} PATH={quote(path)} sh -i)

# Inside, verify the parent conflict. Expect OUTSIDE = "ancestor" and jobs = 47.
cat mise.toml""")
    if not fresh:
        print(f"""
# After a successful build, repeat the checks before using the release.
# For an unfinished clone, inspect the work here or start with a fresh ID.
cd neo-grep
sh -e <<'RESUME'
{revision}
{inputs}
mise x -- python -I scripts/verify_tools.py
export PATH="$PWD/target/release:$PATH"
{identify}
test "$identity" = "$(cat "$TMPDIR/run/identity")"
RESUME
# Only on success, restore the release in this shell.
export PATH="$PWD/target/release:$PATH"
python=$(mise which python)""")
        return
    print(f"""
# Paste through CLONE. Compare the printed commit before trust.
sh -e <<'CLONE'
git clone --no-local --no-checkout {quote(str(repo))} neo-grep
cd neo-grep
git fetch origin {head}
git checkout --detach {head}
{revision}
CLONE
cd neo-grep
# Inspect mise.toml, mise.lock, tasks.toml and scripts/. Paste through BUILD only if you trust the checkout.
# Expect one configuration, missing curl, an interrupted transfer, no partial files and four downloads on retry.
sh -eC <<'BUILD'
test ! -e "$TMPDIR/resumed" && test ! -L "$TMPDIR/resumed" || exit 1
{revision}
{inputs}
mkdir "$TMPDIR/run"
record="$TMPDIR/run"
mise trust
mise config ls --no-truncate
mise install --locked
{inputs}
python=$(mise which python)
"$python" -I scripts/verify_tools.py > "$record/tools"
cat "$record/tools"
command -v curl
"$python" -Iu scripts/check_downloads.py > "$record/downloads"
cat "$record/downloads"
{revision}
{inputs}
set -- mise x -- cargo build --locked --release
"$@"
export PATH="$PWD/target/release:$PATH"
{identify}
package=$("$python" -Ic 'import tomllib; print(tomllib.load(open("Cargo.toml", "rb"))["package"]["version"])')
test "$version" = "ng $package"
printf '%s\\n' "$identity" > "$record/identity"
printf 'Candidate %s\\n%s\\nBuild lookup\\n%s\\n%s\\n' "$commit" "$*" "$paths" "$version" > "$record/build"
printf 'Binary SHA-256 %s\\n' "${{digest%% *}}" >> "$record/build"
(cd "$record" && sha256sum {records["built"]} > built)
cat "$record/build"
BUILD

# After BUILD, test a directory and a symlink at models/shimmer/tokenizer.json in a separate copy.
sh -e <<'TOKENIZER'
test "$PWD" = {quote(str(root / "neo-grep"))}
{revision}
{inputs} scripts/fetch-models.sh
python=$(mise which python)
"$python" -Iu scripts/check_downloads.py tokenizer
TOKENIZER

# File and link collisions
# In neo-grep, paste through INDEXES. With NG_INDEX_DIR empty, ng index finds
# both outputs. Check two rebuilds with files at both .tmp names, then two with
# links. Each waits three seconds first. Require new 0600 indexes, unchanged
# fixtures and both indexed answers. Reject fallback anywhere in the diagnostics.
# Compare each answer with NG_NO_INDEX=1.
sh -eC <<'INDEXES'
export PATH="$PWD/target/release:$PATH"
python=$(mise which python)
{identify}
test "$identity" = "$(cat "$TMPDIR/run/identity")"
"$python" -Iu scripts/check_indexes.py collisions > "$TMPDIR/run/collisions"
cat "$TMPDIR/run/collisions"

# Shared index
# A separate Git tree tests sibling writers with automatic builds off.
# Expect a busy exit 0, two replacements and both root answers equal to their walks.
"$python" -Iu scripts/check_indexes.py shared > "$TMPDIR/run/shared"
cat "$TMPDIR/run/shared"
test "$digest" = "$(sha256sum < "$actual")"
printf '%s\\n' "$identity" > "$TMPDIR/run/checked"
(cd "$TMPDIR/run" && sha256sum {records["compared"]} > compared)
INDEXES

# In the same checkout, paste through RECOVERY. Stop on any error or interruption.
# Each command uses a new Git tree, NG_INDEX_DIR empty and NG_AUTO_INDEX=0.
# Only the child writer gets the limit. Compare indexed answers with NG_NO_INDEX=1
# before failure, after failure and after retry. Expect nonempty 0600 replacements.
sh -eC <<'RECOVERY'
test ! -e "$TMPDIR/resumed" && test ! -L "$TMPDIR/resumed" || exit 1
test "$TMPDIR" = {quote(str(root / "tmp"))}
{revision}
export PATH="$PWD/target/release:$PATH"
python=$(mise which python)
{identify}
record="$TMPDIR/run"
test "$identity" = "$(cat "$record/identity")"
test "$identity" = "$(cat "$record/checked")"

# Failed index writes
# ng index must exit 2 with a file size error for each index. Retry replaces both.
"$python" -Iu scripts/check_indexes.py failed > "$record/failed"
cat "$record/failed"
case "$(cat "$record/failed")" in *"Combined retry passed.") ;; *) exit 1 ;; esac
failed=$(sha256sum < "$record/failed")
test "$digest" = "$(sha256sum < "$actual")"

# Interrupted semantic write
# Expect SIGXFSZ during ng index --only semantic and a private 128-byte partial file.
# Retry replaces only the semantic index and leaves the partial file in place.
"$python" -Iu scripts/check_indexes.py interrupted > "$record/interrupted"
cat "$record/interrupted"
case "$(cat "$record/interrupted")" in *"Semantic retry passed.") ;; *) exit 1 ;; esac
test "$failed" = "$(sha256sum < "$record/failed")"
test "$digest" = "$(sha256sum < "$actual")"
(cd "$record" && sha256sum {records["recovered"]} > recovered)
RECOVERY

# Offline use
# After all index checks pass, start a shell in a new network namespace.
export PATH="$PWD/target/release:$PATH"
cd "$HOME/../search"
host_net=$(readlink /proc/self/ns/net)
printf '%s\\n' "$host_net"
export host_net
unshare --user --map-root-user --net sh -i
# In the new shell, compare IDs. If different, skip nono and go to OFFLINE.
readlink /proc/self/ns/net

# If unshare failed or the IDs matched, exit each test shell to the host.
# Run the next line there. Keep --profile default. If the audit log fails,
# export XDG_STATE_HOME to a private directory outside temporary directories
# and the profile, then retry from the host.
{audit} nono run --profile default --block-net {access} --read-file {binary} -- {offline} /bin/sh -ec 'cd "$HOME/../search" && exec /bin/sh -i'
# Only inside a working nono shell after seeing "net  outbound blocked", confirm:
export outbound_blocked=yes
# If neither method works, stop. Offline use is unverified.

# In the isolated shell in the empty search directory, paste through OFFLINE.
sh -eC <<'OFFLINE'
test ! -e "$TMPDIR/resumed" && test ! -L "$TMPDIR/resumed" || exit 1
test "$(pwd -P)" = {quote(str(root / "search"))}
for entry in * .[!.]* ..?*; do test ! -e "$entry" && test ! -L "$entry" || exit 1; done
if test "$STAND_NONO" = 1; then
    test "$outbound_blocked" = yes
    isolation='nono: net  outbound blocked (confirmed in shell)'
else
    net=$(readlink /proc/self/ns/net)
    for id in "$host_net" "$net"; do
        number=${{id#net:[[]}}
        number=${{number%]}}
        case "$number" in ''|*[!0-9]*) exit 1 ;; esac
        test "$id" = "net:[$number]"
    done
    test "$net" != "$host_net"
    isolation="Network namespaces $host_net $net"
fi
{identify}
test "$identity" = "$(cat "$TMPDIR/run/identity")"
test "$identity" = "$(cat "$TMPDIR/run/checked")"
(
cd "$TMPDIR/run"
{verify["recovered"]}
)
cat > shop.rs <<'RUST'
fn checkout() {{
    // charge(order) after validation
    charge(order);
}}
RUST
original=$(sha256sum shop.rs)
exact=$(ng grep -F 'charge(' shop.rs)
test "$exact" = '2:    // charge(order) after validation
3:    charge(order);'
structural=$(ng ast -l rust -p 'charge($A)' shop.rs)
test "$structural" = 'shop.rs:3:5: charge(order)'
semantic=$(ng search -k 1 'where do we charge an order' .)
test "$semantic" = 'shop.rs:1-4
1: fn checkout() {{
2:     // charge(order) after validation
3:     charge(order);
4: }}'
checksum=$(printf '%s\\n' "$original" | sha256sum -c -)
test "$checksum" = 'shop.rs: OK'
test "$digest" = "$(sha256sum < "$actual")"
stamp=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
printf '%s\\n' "$isolation" "Binary SHA-256 ${{digest%% *}}" 'Offline lookup' "$paths" "$exact" "$structural" "$semantic" "$checksum" 'Candidate {head}' "$version" "$stamp" > "$TMPDIR/run/offline"
(cd "$TMPDIR/run" && sha256sum {records["completed"]} > completed)
cat "$TMPDIR/run/offline"
OFFLINE
# Expect shop.rs: OK, candidate, version and UTC time. Never combine runs.
# Type exit in the isolated shell, then exit in any remaining disposable shell.
# Confirm all have closed. Only after success, save on the host before cleanup.
sh -eC <<'SAVE'
cd {quote(str(root / "tmp/run"))}
test ! -e ../resumed && test ! -L ../resumed || exit 1
for part in {results} identity checked {" ".join(records)}; do
    test -f "$part" && test -s "$part" && test ! -L "$part" || exit 1
done
test "$(cat identity)" = "$(cat checked)"
{{
    read -r candidate
    IFS= read -r release
}} < identity
test "$candidate" = {head}
test "$release" = {binary}
{verify_all}
saved=$(mktemp -d {quote(str(root.parent / 'evidence-XXXXXXXX'))})
cat {results} > "$saved/pending"
mv "$saved/pending" "$saved/run.txt"
printf 'Inspect %s/run.txt before sharing. Keep diagnostics private.\\n' "$saved"
printf '%s\\n' "LC_ALL=C sha256sum -c <<'VERIFY'"
sha256sum "$saved/run.txt"
echo VERIFY
SAVE
# Keep the sha256sum -c block printed by SAVE. It includes the checksum and absolute path.
# After CLEANUP, paste that block through VERIFY on the host. Expect OK for run.txt.""")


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
    for tool in (*FETCH_TOOLS, "git", "cc", "curl", "cat", "env", "date", "readlink"):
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

    fresh = owner is None
    if owner:
        prepare(root, tools)
        # A saved copy of the first instructions cannot certify a resumed profile.
        try:
            (root / "tmp/resumed").mkdir()
        except FileExistsError:
            pass
    else:
        # Reserve the empty slot before mkdir, then bind the reservation to
        # its inode before creating even the first byte of the marker.
        stage = reserve(root, key, root.name.encode())
        stage.mkdir(mode=0o700)
        owner = identity(stage, root)
        os.setxattr(state, key, stage.name.encode() + b" " + owner, os.XATTR_REPLACE)
        (stage / ".owner").write_bytes(owner)
        with (stage / "mise.toml").open("x") as parent:
            parent.write('[tools]\njq = "1.7"\n[env]\nOUTSIDE = "ancestor"\n[settings]\njobs = 47\n')
        prepare(stage, tools)
        require_absent(root)
        stage.rename(root)
        os.removexattr(state, key)
    instructions(root, repo, head, fresh)
    print(f"""
# Close all test shells. On the host, paste through CLEANUP to delete the profile and checkout.
sh -e <<'CLEANUP'
cd {quote(str(Path.cwd()))}
STAND_ID={name} STAND_STATE={quote(str(state))} mise run stand:down
CLEANUP""")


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
