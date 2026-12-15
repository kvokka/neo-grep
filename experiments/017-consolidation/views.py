"""Build the cached feature tables of one view for both benchmarks: views.py SCOPE CHUNKER lit,ms  (needs the heavy lock)"""
import sys

from lab import load

scope, ch = sys.argv[1:3]
ex = tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else ()
load(f"se-{scope}-{ch}", chunker=ch, scope=scope, extra=ex)
load(f"t3-{scope}-{ch}", chunker=ch, scope=scope, extra=ex, repos=["t3code"])
