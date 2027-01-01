---
type: How-to
tags: [installation, linux, build]
title: Installation
description: Build ng on Linux and put the binary on your shell’s search path.
---

# Installation

Verified `2026-12-31T13:43:18Z` on version `0.1.0`.

On Linux, install Git, [mise](https://mise.jdx.dev/getting-started.html), a C compiler, curl, and the standard shell utilities.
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

If the build reports a missing file in `models/`, repeat the download.
After a network error or Ctrl-C, completed files stay in `models/`.
The task removes the partial file and leaves any previous copy in place.
Restore access and run `mise run fetch-models` again before you build. The task downloads each file again.

## Try the binary

Leave the checkout and run the [first search](first-search.md) in a new directory.
The searches work offline. To uninstall the copy, remove the binary you installed.
The [index files](indexes.md#what-stays-on-disk) stay in your cache.

## Check offline use

To test without network access, start a shell with `unshare --user --map-root-user --net sh -i`.
Run `readlink /proc/self/ns/net` before and after you start the shell. The namespace IDs must differ.

If the host lacks `unshare` or denies the request, you can use nono on the host without a new namespace.
Keep `--profile default` in each `nono run` command. An inherited profile can grant access to a parent of the audit
directory. To protect its log, nono then refuses to start.

For a disposable installation, build the release first. Exit the test shell.
Copy the whole line from `mise run stand:up` that starts with `XDG_STATE_HOME=` into the host shell.
It opens the search directory and gives nono read access to the release binary.
The stand keeps the audit log until cleanup unless you set `XDG_STATE_HOME` to a nonempty path.

For a copy on your host’s search path, run this command from a new, empty directory outside the checkout.

```sh
nono run --profile default --block-net --allow "$PWD" --read-file "$(command -v ng)" -- /bin/sh -i
```

If nono can’t write its log or reports an overlap with protected state, export `XDG_STATE_HOME` in the host shell.
Choose a private directory outside `/tmp`, the host’s `TMPDIR` and the directory you pass to `--allow`.
Retry the command.

Check for `net  outbound blocked` in the startup report.
Stop and report offline use as unverified if neither method works, the launcher fails, or you can’t confirm isolation.

In the isolated shell, check `command -v ng` and `ng --version` before you run the [first search](first-search.md).
Compare all three results with the guide. Check that `shop.rs` matches the file you created byte for byte.
