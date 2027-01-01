---
type: How-to
tags: [installation, linux, build]
title: Installation
description: Build ng on Linux and put the binary on your shell’s search path.
---

# Installation

Verified `2026-12-31T13:43:18Z` on version `0.1.0`.

Build from source on Linux with Git, [mise](https://mise.jdx.dev/getting-started.html), a C compiler, and curl.
The build downloads Rust dependencies and two models from Hugging Face. Start in an empty directory. Review the repository before you trust it.

```sh
git clone https://github.com/kvokka/neo-grep.git
cd neo-grep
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

If the build reports a missing file under `models/`, check that the download finished for both models.
A network error leaves the files that already downloaded in place. Restore access and repeat
`mise run fetch-models` before building again.

## Try the binary

Leave the checkout and run the [first search](first-search.md) in a new directory.
The searches work offline. To uninstall the copy, remove the binary you installed.
The [index files](indexes.md#what-stays-on-disk) stay in your cache.
