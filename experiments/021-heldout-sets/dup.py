"""Other definitions of the same names: python dup.py juju [names...]; used for the second-relevant search."""
import sys
from collections import defaultdict
from repos import REPOS, files, units
repo = sys.argv[1]
d = defaultdict(list)
for f in files(repo):
    if f.endswith(REPOS[repo]["ext"]):
        for n, k, s, l, e in units(repo, f):
            d[n].append(f"{f}:{s}-{e}")
for n in sys.argv[2:]:
    print(n, len(d[n]), *d[n][:9], sep="\n   ")
