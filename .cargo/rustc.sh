#!/bin/sh
set -eu
# Only ng can use a static C runtime. Setting this for all crates would break
# procedural macros. See experiments/048-named-paths for the startup costs.
case " $* " in
  *" --crate-name ng "*)
    libc=$(cc -print-file-name=libc.a)
    if [ -f "$libc" ]; then
      # Use the same LLD shipped with Rust on Arm64 and x86-64. GNU ld
      # diagnoses references in libstd even in discarded sections.
      libdir=$("$1" --print target-libdir)
      set -- "$@" -C target-feature=+crt-static \
        -C "link-arg=-B$libdir/../bin/gcc-ld" -C link-arg=-fuse-ld=lld
    fi ;;
esac
exec "$@"
