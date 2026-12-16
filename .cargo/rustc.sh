#!/bin/sh
# Cargo runs this in place of rustc for our own crate. It links `ng` with a static glibc, still at a random address: without a
# dynamic loader every run is 0.2 ms faster and takes 1.3 MB less (experiments/048-named-paths). As a flag for all crates
# it would also hit the procedural macros, which cannot be static. Without `libc.a` (Fedora: glibc-static) `ng` is linked as usual.
case " $* " in
  *" --crate-name ng "*)
    # The linker warns that a lookup in the user database, which happens when HOME is not set, can need shared libraries.
    [ -e "$(cc -print-file-name=libc.a)" ] && set -- "$@" -C target-feature=+crt-static -A linker_messages ;;
esac
exec "$@"
