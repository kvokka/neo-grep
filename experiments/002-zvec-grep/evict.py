"""Drop the page cache for every file under the given paths (no root needed: posix_fadvise DONTNEED)."""
import os, sys

n = 0
for root in sys.argv[1:]:
    walk = [(root, [], [""])] if os.path.isfile(root) else os.walk(root)
    for d, _, files in walk:
        for f in files:
            p = os.path.join(d, f) if f else d
            try:
                fd = os.open(p, os.O_RDONLY)
            except OSError:
                continue
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            os.close(fd)
            n += 1
print(f"evicted {n} files", file=sys.stderr)
