"""Checks of the frozen recipe on the open sets. From experiments/bench:
    NG_FROZEN=... mise x -- uv run --with numpy python ../051-agent-names/checks.py > ../051-agent-names/results/checks.txt
"""
import os
import re
import subprocess

import lab
from lab import BIG, EXP, HERE, answers, hits, interval, json, measure, np, rows_of, show, t3, table, tasks

FROZEN = os.environ.get("NG_FROZEN", str(EXP / "_cache/ng-frozen"))
_tasks = lab.tasks


def probe():
    """The probe is a set of its own, over four trees."""
    roots = {s: t3.scope_of(s)[0] for s in ("juju", "otp", "gravitino", "velox")}
    return [{"id": q["id"], "set": "probe", "repo": q["set"], "class": q["class"], "query": q["query"], "targets": q["relevant"], "root": roots[q["set"]]}
            for q in map(json.loads, (HERE / "probe.jsonl").read_text().splitlines())]


def words(root):
    """Every identifier of the tree."""
    out = subprocess.run(["rg", "-oIN", "--no-filename", "--hidden", "-g", "!.git", r"[A-Za-z_][A-Za-z0-9_]{3,}", "."], cwd=root, capture_output=True, text=True, errors="replace")
    return set(out.stdout.split("\n"))


def main():
    lab.tasks = globals()["tasks"] = lambda name: probe() if name == "probe" else _tasks(name)
    ts = probe()
    base, new = table("base", ("probe",), exe=FROZEN), table("list", ("probe",), exe=FROZEN)
    line, d = table("line", ("probe",)), new - base
    pools = [table("base", ("probe",))[:, 4], table("list", ("probe",), knobs=KNOBS)[:, 4]]
    age, repo = np.array([t["class"] for t in ts]), np.array([t["repo"] for t in ts])
    print("## Memory: definitions in files younger and older than the training data\n\n| files | n | file | difference | span | difference | candidates | one line instead: file |\n" + "| --- " * 8 + "|")
    for a in ("new", "old"):
        m = age == a
        print(f"| {a} | {m.sum()} | {base[m, 0].mean():.3f} -> {new[m, 0].mean():.3f} | {show(d[m, 0])} | {base[m, 1].mean():.3f} -> {new[m, 1].mean():.3f} | {show(d[m, 1])} | {pools[0][m].mean():.2f} -> {pools[1][m].mean():.2f} | {show((line - base)[m, 0])} |")
        for r in dict.fromkeys(repo):
            k = m & (repo == r)
            print(f"| {a}, {r} | {k.sum()} | {base[k, 0].mean():.3f} -> {new[k, 0].mean():.3f} | {show(d[k, 0])} | {base[k, 1].mean():.3f} -> {new[k, 1].mean():.3f} | {show(d[k, 1])} | | |")
    rng = np.random.default_rng(0)
    for level, i in (("file", 0), ("span", 1)):
        a, b = d[age == "old", i], d[age == "new", i]
        gaps = [rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(50_000)]
        print(f"\ngain on old minus gain on new, {level}: {a.mean() - b.mean():+.3f} [{np.percentile(gaps, 2.5):+.3f}, {np.percentile(gaps, 97.5):+.3f}]")

    r = rows_of(BIG)
    nl, fresh = r["class"] == "nl-code", json.loads((HERE / "results/fresh.json").read_text())
    base, new = table("base", BIG, exe=FROZEN), table("list", BIG, exe=FROZEN)
    d = new - base
    print("\n## The 119 `nl-code` queries by the age of their target\n")
    for a in ("file", "lines", "old"):
        m = nl & np.array([fresh[i] == a for i in r["id"]])
        print(f"- {a}: n {m.sum()}, file {base[m, 0].mean():.3f} -> {new[m, 0].mean():.3f} {show(d[m, 0])}, span {show(d[m, 1])}")

    known = {s: words(tasks(s)[0]["root"]) for s in BIG}
    guesses, share = {}, []
    for s in BIG:
        for t in tasks(s):
            ids = [w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", answers("names", s)[t["id"]]) if re.search(r"[a-z][A-Z]|_", w)]
            guesses[t["id"]] = np.mean([w in known[s] for w in ids]) if ids else np.nan
    share = np.array([guesses[i] for i in r["id"]])
    print(f"\n## Invented names\n\nShare of the guessed compound identifiers (`fooBar`, `foo_bar`) that stand in the tree: all {np.nanmean(share):.2f}, nl-code {np.nanmean(share[nl]):.2f}. `nl-code` by this share:\n")
    for low, high in ((0, 0.01), (0.01, 0.34), (0.34, 0.67), (0.67, 1.01)):
        m = nl & (share >= low) & (share < high)
        print(f"- {low:.0%} to {min(high, 1):.0%}: n {m.sum()}, file {show(d[m, 0])}, span {show(d[m, 1])}, worse {(d[m, 0] < -1e-9).sum()}")
    print("\n## Names of another query, frozen recipe\n")
    wrong = table("list-swap", BIG, exe=FROZEN) - base
    for c in dict.fromkeys(r["class"]):
        m = r["class"] == c
        print(f"- {c}: file {show(wrong[m, 0])}, span {show(wrong[m, 1])}, worse {(wrong[m, 0] < -1e-9).sum()} of {m.sum()}")

    print("\n## Spelling correction of names\n")
    fixed = table("list", BIG, knobs={**KNOBS, "NG_N_FIX": "1"}) - table("list", BIG, knobs=KNOBS)
    print(f"- on against off, all: file {show(fixed[:, 0])}, span {show(fixed[:, 1])}, better {(fixed[:, 0] > 1e-9).sum()}, worse {(fixed[:, 0] < -1e-9).sum()}\n- nl-code: file {show(fixed[nl, 0])}, span {show(fixed[nl, 1])}, better {(fixed[nl, 0] > 1e-9).sum()}, worse {(fixed[nl, 0] < -1e-9).sum()}")

    print("\n## Other callers, `nl-code`\n")
    ts = [t for s in BIG for t in tasks(s) if t["class"] == "nl-code"]
    for tag in ("opus", "opus2", "sonnet", "haiku"):
        whole = []
        for s in BIG:
            lab.tasks = globals()["tasks"] = lambda name: [t for t in _tasks(name) if t["class"] == "nl-code"]
            whole += [measure(t, h) for t, h in zip(lab.tasks(s), hits(f"list:{tag}", s, exe=FROZEN))]
        g = np.array(whole)[:, :2] - base[nl][:, :2]
        a = [json.loads(x) for s in BIG for x in (HERE / f"names/names-{tag}-{s}.jsonl").read_text().splitlines()]
        a = [x for x in a if "nl-code" in x["id"] or x["id"].startswith("nlc")]
        mid = lambda k: np.median([x[k] for x in a])  # noqa: E731
        print(f"- {tag}: file {show(g[:, 0])}, span {show(g[:, 1])}; median {mid('out'):.0f} tokens out, {mid('in'):.0f} in, {mid('ms') / 1000:.1f} s, 95% {np.percentile([x['ms'] for x in a], 95) / 1000:.1f} s, thinking in {np.mean([x['thinking'] > 0 for x in a]):.0%}")
    assert interval and len(ts) == 119


KNOBS = {"NG_N_BM": "0.5", "NG_N_SHIMMER": "0.5", "NG_N_DEF": "0", "NG_N_FUNC": "0", "NG_N_SUM": "1", "NG_N_VEC": "1", "NG_N_GUARD": "1"}
if __name__ == "__main__":
    main()
