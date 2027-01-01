---
type: How-to
tags: [installation, linux, build]
title: Installation
description: Build ng on Linux and put the binary on your shell’s search path.
---

# Installation

Verified `2026-12-31T13:43:18Z` on version `0.1.0`.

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

The task checks the SHA-256 checksum of each model and tokenizer before replacing the file.
If you see `Invalid download`, the named file was missing or its contents differed from the pinned revision.
The task stops there. As with a network error or Ctrl-C, it removes the temporary file,
keeps any previous copy and leaves completed downloads in `models/`.

Check your connection and run `mise run fetch-models` again before building.
Do the same if the build reports a missing file in `models/`.
The task downloads and checks all four files again.

## Try the binary

Leave the checkout and run the [first search](first-search.md) in a new directory.
The searches work offline. To uninstall the copy, remove the binary you installed.
The [index files](indexes.md#what-stays-on-disk) stay in your cache.

## Check offline use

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

For a disposable installation, build the release first. Exit the test shell.
Copy the whole line from `mise run stand:up` that starts with `XDG_STATE_HOME=` into the host shell.
It opens the search directory and gives nono read access to the release binary.
The stand keeps the audit log until cleanup unless you set `XDG_STATE_HOME` to a nonempty path.

For the host copy, stay in the empty search directory. Before you start nono, choose a parent directory
where you already have permission to create the audit directory. You don’t need write access to your home directory.
Keep the audit directory outside `/tmp`, `/var/tmp`, the host’s `TMPDIR`, the disposable profile and every directory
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
Stop and report offline use as unverified if neither method works, the launcher fails, or you can’t confirm isolation.

### Check the copy

In the isolated shell, check the binary before you create any files.

```sh
command -v ng
ng --version
```

For the host copy, compare both lines with the path and version you recorded in the host shell.
For a disposable installation, expect the release in the disposable checkout and the version from its build.
Stop if either differs.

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
