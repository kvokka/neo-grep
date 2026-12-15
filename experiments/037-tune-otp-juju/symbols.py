"""Symbol queries: `Type.member` shows the member first, `name kind` is a symbol. $P/symbols.py"""
from last import *  # noqa: F403

if __name__ == "__main__":
    P, Q = prepared(), prepared("probe")
    probes = list(probe_tasks())
    base, pbase = run(P), run(Q, probes)
    if "check" in sys.argv:
        same = sum([[h["path"], h["start_line"], h["end_line"]] for h in results(P[r, i])] == json.loads((CACHE / "dump" / r / "queries.json").read_text())[i]["hits"] for r, i, *_ in TASKS if r in (*NEW, "t3code"))
        print("same as the binary", same, "of 407")
    for kw in (dict(member=True), dict(kind=True), dict(member=True, kind=True)):
        compare(str(kw), run(P, **kw), base, classes=True)
        compare("  probes", run(Q, probes, **kw), pbase, probes, classes=True)
