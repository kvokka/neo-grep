"""Probes `Type::member` whose body is in another file than the type: C++ of velox, Go of juju. The target is the first line of the body. From experiments/bench:
    $P/probes.py BEFORE AFTER
"""
import random

from compare import ask
from lab043 import *  # noqa: F403
from concurrent.futures import ThreadPoolExecutor

HEAD = {"velox": (re.compile(r"\b(\w+)(?:<[^<>]*>)?::(\w+)\s*\("), "::", (".cpp", ".cc", ".cu")), "juju": (re.compile(r"^func \(\w+ \*?(\w+)\) (\w+)\("), ".", (".go",))}


def draw(name, count=300):
    r, (head, sep, ends) = Repo(name), HEAD[name]
    types, found = defaultdict(set), defaultdict(list)
    for path, _, _, _, defs in r.files:
        for n, _, fn in defs:
            if not fn:
                types[n].add(path)
    for path, _, _, _, defs in r.files:
        if path.endswith(ends) and not re.search(r"(?i)test", path):
            text = (Path(r.root) / path).read_text(errors="replace").split("\n")
            for n, line, fn in defs:
                at = next((m for m in map(head.search, text[line - 1 : line + 2]) if m and m[2] == n), None) if fn else None
                if at and types[at[1]] and path not in types[at[1]]:
                    found[at[1], n].append((path, line))
    one = sorted(k for k, v in found.items() if len(v) == 1)
    for t, m in random.Random(43).sample(one, min(count, len(one))):
        path, line = found[t, m][0]
        yield r.root, f"{t}{sep}{m}", [{"path": path, "start_line": line, "end_line": line, "grade": 2}]


if __name__ == "__main__":
    for name in HEAD:
        probes, got = list(draw(name)), []
        for exe in sys.argv[1:3]:
            with ThreadPoolExecutor(4) as pool:
                found = list(pool.map(lambda p: ask(str(Path(exe).resolve()), p[0], p[1]), probes))  # noqa: B023
            got.append(np.array([measure(name, h, p[2]) for h, p in zip(found, probes)]))
        d = got[1] - got[0]
        print(f"{name}, {len(probes)} probes such as {probes[0][1]}: file {got[0][:, 0].mean():.3f} -> {got[1][:, 0].mean():.3f} {cell(d[:, 0])}, span {got[0][:, 1].mean():.3f} -> {got[1][:, 1].mean():.3f} {cell(d[:, 1])}, better {(d[:, 1] > 1e-9).sum()} worse {(d[:, 1] < -1e-9).sum()}")
