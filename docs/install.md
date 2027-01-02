---
type: How-to
tags: [installation, linux, build]
title: Installation
description: Build ng on Linux and put the binary on your shell’s search path.
---

# Installation

Verified `2027-01-02T01:00:46Z` on version `0.1.0`.

On Linux, install Git, [mise](https://mise.jdx.dev/getting-started.html), a C compiler, curl, and standard shell utilities including `sha256sum`.
After you trust the checkout, `mise install` supplies Rust, Cargo, and the other tools in `mise.toml`.
The build needs network access for Rust dependencies and two models from Hugging Face.
Start in an empty directory. Review the checkout before you run `mise trust`.

```sh
git clone https://github.com/kvokka/neo-grep.git
cd neo-grep
# Review the checkout before continuing.
mise trust
mise install
mise run fetch-models
mise x -- cargo build --locked --release
export PATH="$PWD/target/release:$PATH"
ng --version
```

The last command prints the version of the new binary.
The path change lasts for this shell. To use the binary elsewhere, copy `target/release/ng` to a directory
on your search path. It contains both models and the language parsers.

## Build requirements

The project supplies the C flags for the parsers. If you set `CFLAGS`, include
`-fno-strict-aliasing -D__clang__`. To link glibc statically, install `libc6-dev` on Debian or Ubuntu
or `glibc-static` on Fedora. If the binary loads glibc 2.36 or later at runtime, the target machine needs a compatible version.

Static builds use the linker that comes with Rust. Set `HOME` to your home directory
so `ng` can find your global Git ignore rules. Without it, a user lookup can still need
shared libraries from the glibc version that built the binary.

## Retry a download

If the download reports a missing tool, install it and check that your shell can find it.
For curl, run `command -v curl` to see its path.

The task checks the `SHA-256` checksum of each model and tokenizer before replacing the file.
`Invalid download` means the task couldn’t find the file or its contents differed from the pinned revision.
The task stops there. As with a network error or Ctrl-C, it removes the temporary file,
keeps any previous copy and leaves completed downloads in `models/`.

If you see `Cannot install`, inspect the printed path with `ls -ld` and check write access to its parent.
Each of the four paths must hold a readable file. A directory or a link to a directory blocks installation.
Choose an unused backup name beside the conflict. Move the directory or the link itself there.
Leave the link target and its contents in place. Keep previous files until you confirm the build.

For a network error, check your connection. After fixing the problem, run `mise run fetch-models` again before building.
Do the same if the build reports a missing file in `models/`.
The task downloads and checks each file again.

To test a blocked download, use the `TOKENIZER` block in a [disposable installation](#verify-a-disposable-installation).
It creates both conflicts in a separate copy of the download task. Leave your own files in place.

## Try the binary

Leave the checkout and run the [first search](first-search.md) in a new directory.
The searches work offline. To uninstall the copy, remove the binary you installed.
The [index files](indexes.md#what-stays-on-disk) stay in your cache.

## Verify a disposable installation

Start in the candidate checkout. Keep this host shell open. In Bash or sh, run
`export STAND_STATE="$(mktemp -d)"` to create a private directory.
Check that `$STAND_STATE` points outside both worktrees on a Linux filesystem
that supports user extended attributes.
Set `export STAND_REPO_PLATFORM="$PWD"` and `export STAND_ID=trial-1`.
Use a different ID for each fresh run. Use characters from `A-Z`, `a-z`, `0-9`, `.`, `_`, and `-`.

Run `mise run stand:up`. Follow the printed blocks in order. Stop on any error.
The first command opens a disposable shell with its own home and tool directories.
Check the parent’s `mise.toml` for `OUTSIDE = "ancestor"` and `jobs = 47`.
The shell limits mise to the checkout. It excludes parent, user, and system settings.

1. Run the `CLONE` block. Compare the result of `git rev-parse HEAD` with the printed candidate.
   Enter the checkout and inspect it before you trust it.
2. Run the `BUILD` block. It checks the commit again before `mise trust`.
   It compares the inputs with Git before and after `mise install --locked`.
   Expect one line that reads `Configuration STAND/neo-grep/mise.toml`.
   Each tool must have the requested, locked, and active versions from this checkout.
3. In the same block, the download check hides curl for one attempt. Expect `Missing curl`.
   The check interrupts the first slow transfer after data arrives. It checks for partial files and
   replacements, then runs `mise run fetch-models` again. Look for four checksums before
   `mise x -- cargo build --locked --release`. Compare the absolute paths and version under the build result.

   To check the retry instructions, paste the `TOKENIZER` block in the same shell after `BUILD`.
   It copies the task and its mise settings into a fresh directory under `$TMPDIR` and runs `mise trust` there.
   At `models/shimmer/tokenizer.json`, it first creates a nonempty directory, then a link to another one.
   Expect exit 1 and retry advice for each attempt. The block checks the contents and the completed download,
   moves each conflict aside and runs `mise run fetch-models` again. Look for the same four checksums
   and `Tokenizer retry passed.` Keep this output separate from `run.txt`. Cleanup removes the copy.
4. Run the `INDEXES` block. In a new Git tree with an empty [`NG_INDEX_DIR`](indexes.md#ng_index_dir),
   `ng index` identifies the text and semantic files. The check rebuilds twice with distinct files
   at both former `.tmp` paths, then twice with links to disposable data. Each new index must have
   mode `0600`. The source, other files, links, and targets must remain intact.
5. Look for `candidates` and `read the semantic index` with automatic builds off.
   Each query must show index use and match an independent walk with `NG_NO_INDEX=1`.
   The check reads all diagnostics. It rejects `walk and search`, `walk: the text index has no list`
   and `the semantic index is not used` even after a read.
   A read error can send the search back to memory without a walk trace.
   In the earlier run, all four semantic answers matched the walks.
   That check could miss a late error, so the record can’t establish which index answered.
   The check waits three seconds **before** each rebuild, including between builds.
   Creating files, Git rules, locks, or indexes can change directory timestamps.
   Waiting after the build can’t change what the index recorded.
6. In a separate tree, the second writer must exit 0 without publishing while the first holds the lock.
   The first must then replace both indexes. The same comparisons must pass for the exact and semantic
   queries at the root. Compare the source bytes before and after the builds.

### Check index recovery

In the same shell and checkout, paste the whole `RECOVERY` block from `mise run stand:up`.
It compares the candidate and release with those from the locked build.
Each command builds both indexes in a separate Git tree with an empty `NG_INDEX_DIR` and `NG_AUTO_INDEX=0`.
The file size limit applies to the child writer. Your shell keeps its original limit.

1. **Failed index writes.** The `check_indexes.py failed` command runs `ng index` without a path.
   The child shell ignores `SIGXFSZ` and sets the limit to zero.
   Expect exit 2 and a separate `File too large` error for each index.
   The retry runs without that limit and must replace both indexes.
2. **Interrupted semantic write.** The `check_indexes.py interrupted` command runs `ng index --only semantic`.
   Expect `SIGXFSZ` after 128 bytes and a partial file with mode `0600`.
   Leave it in place. The retry must replace the semantic index and preserve the text index and partial file.

Both failures must leave the previous indexes, source, and unrelated files intact.
Look for a new inode and mode `0600` for each nonempty replacement.
Before failure, after failure and after retry, check the exact and semantic answers for the first case
and the semantic answer for the second. Each must show the same index evidence and match the same walk as before.

The block must succeed despite both child failures.
Look for `Combined retry passed.` and `Semantic retry passed.` before [offline use](#check-offline-use).
Stop if you lack a prerequisite or any result differs.
After any failure or interruption of the block, keep the profile for inspection and start fresh with a new ID.

### Recover a run

If the final download times out or you interrupt it, the Linux check stops the download job
and waits for its workers. Completed files stay in place. [Retry the downloads](#retry-a-download)
to finish a build. Start a fresh verification with a new ID to record a complete run.

Exit 75 names a missing prerequisite. After an interruption, restore read, write, and search access
to the same `STAND_STATE`. Check support for user extended attributes before you retry with the same ID.
A second start preserves the profile. After a successful build, the `RESUME` block checks the commit,
inputs, tools, and release again. A resumed installation can’t verify a fresh build.
To repeat verification after a failure, keep the old run for inspection and start with a new ID.

### Save the results

Even after failure, type `exit` in the isolated shell and again in any remaining disposable shell.
Confirm that all test shells have closed. After a successful offline check, run the printed `SAVE` block
on the host before cleanup. It creates a private directory under `STAND_STATE` beside the profile.
Keep the `sha256sum -c` block that `SAVE` prints with the checksum and full path of `run.txt`.
Inspect the file before sharing.
Keep each run separate. Never fill gaps from another run.

In `run.txt`, `STAND` replaces the private prefix in all four paths.
Check both `Build lookup` and `Offline lookup`. Each pair must show `STAND/neo-grep/target/release/ng`.
Compare the candidate and binary `SHA-256` at the locked build and offline search.
For each file and link rebuild and the separate competing writers, look for both query commands,
their index evidence, the result of checking all diagnostics and agreement with the walk.
Check both [recovery results](#check-index-recovery) for the expected errors, surviving files,
replacements, and comparisons. The file keeps answers as JSON strings to preserve spaces.
The save step compares each file’s checksum with the value from its stage.
If a check fails, keep the profile for inspection and start a fresh run.
Keep the line feeds and leave out terminal prompts, controls, credentials, and private diagnostics.

#### Workflow cleanup

The QA operator stops after `SAVE` and keeps the block with the original checksum and path for the supervisor.
After the workflow removes the profile, the supervisor must run that block through `VERIFY` on the host.
The installation remains unverified until `sha256sum -c` reports `OK` for `run.txt`.

#### Manual cleanup

Cleanup deletes the selected profile, clone, models, and test trees. The saved directory and other
profiles remain. On the host, paste the `CLEANUP` block from the same run of `mise run stand:up`.
It runs `mise run stand:down` in the original checkout with that profile’s `STAND_ID` and `STAND_STATE`.
After an interruption, repeat the block.

After cleanup, paste the `sha256sum -c` block from `SAVE` through `VERIFY` in any host shell.
Expect `OK` for `run.txt`. If the check fails, start fresh with a new ID.

## Check offline use

For a disposable installation, follow `mise run stand:up` through the index checks.
Use its empty search directory. Run the printed `OFFLINE` block inside the isolated shell. Never run it in the host shell.

For a copy on your host’s search path, start in a new, empty directory outside any Git repository.
Put the directory that contains the release first on `PATH`. Use its absolute path.
In the host shell, record the path and version.

```sh
command -v ng
ng --version
```

Check that the first line shows the installed binary's absolute path.
Stop if the path or version differs from the one you expect.

### Isolate the shell

To test without network access, start a shell with `unshare --user --map-root-user --net sh -i`.
Run `readlink /proc/self/ns/net` before and after you start the shell.
If the namespace IDs differ, [check the copy](#check-the-copy). If they match, exit that shell.

If you can’t create a network namespace, you can use nono on the host.
Keep `--profile default` in each `nono run` command. An inherited profile can grant access to a parent of the audit
directory. To protect its log, nono then refuses to start.

For a disposable installation, exit each test shell before starting nono.
Copy the whole line from `mise run stand:up` that starts with `XDG_STATE_HOME=` into the host shell.
It opens the search directory and gives nono read access to the release binary.
The stand keeps the audit log until cleanup unless you set `XDG_STATE_HOME` to a nonempty path.

For the host copy, stay in the empty search directory. Before you start nono, choose a parent directory
where you already have permission to create the audit directory. You don’t need write access to your home directory.
Keep the audit directory outside `/tmp`, `/var/tmp`, the host’s `TMPDIR`, the disposable profile, and every directory
the isolated shell can write to, including the search directory you pass to `--allow`.
Don’t grant the shell access to the log directory or other protected data.

Replace `/path/to/parent` with the parent’s absolute path. Keep the quotes so paths with spaces work.
Run the whole block in the host shell.

```sh
audit_dir='/path/to/parent/ng-audit'
mkdir -m 700 "$audit_dir" &&
  XDG_STATE_HOME="$audit_dir" nono run --profile default --block-net \
    --allow "$PWD" --read-file "$(command -v ng)" -- /bin/sh -i
```

If `mkdir` fails, stop. Leave any existing directory alone and choose a fresh path before you retry the block.
The command sets `XDG_STATE_HOME` for nono and its children.
Your host shell keeps its previous value or leaves it unset, even if the launch fails.

Check for `net  outbound blocked` in the nono startup report. The message alone can’t confirm isolation.
Wait for the shell to open before you continue.
Then run the printed `export outbound_blocked=yes` in the disposable nono shell.
Stop and report offline use as unverified if neither method works, the launcher fails, or you can’t confirm isolation.

### Check the copy

In the isolated shell, check the binary before you create any files.

```sh
command -v ng
ng --version
```

For the host copy, compare both lines with the path and version you recorded in the host shell.
For a disposable installation, the `OFFLINE` block verifies isolation. Before creating the example,
it compares both paths, the version, and the binary’s checksum with the earlier observations.
Require the same absolute path to the candidate’s release and the same version.
Stop if either differs. A second binary can print the same version.

A mismatch, an incomplete run, or uncertain isolation leaves verification open.
Update the verification record after one run on a fresh installation confirms the build, isolation, search results, and checksum.

For the stand, expect all three answers, `shop.rs: OK`, the candidate, the version, and the
completion time in Coordinated Universal Time.
Then [save the results](#save-the-results). For the host copy, follow the steps below.

Create `shop.rs` as shown in the [first search](first-search.md).
Before you search, save its checksum in the shell. This keeps extra files out of the search directory.

```sh
original=$(sha256sum shop.rs)
```

Run the three searches in that shell and compare each result with the guide.
Then check that the file still matches the original byte for byte.

```sh
printf '%s\n' "$original" | sha256sum -c -
```

Expect `shop.rs: OK`. Record the version and the completion time in Coordinated Universal Time (UTC).
Type `exit` in each test shell and confirm that all have closed before cleanup.
For the host copy, a successful `mkdir` leaves a new `ng-audit` directory even if nono fails.
Keep the log or remove the directory you created for this run.
Leave the directory in place if it contains unrelated data, you didn’t create it for this run, or you have doubts.
