"""Names (or the control paraphrase) for every query of a set, by a model that sees the question and the language only.

    cd experiments/bench
    mise x -- uv run python ../051-agent-names/names.py SET... [--kind names|para] [--model claude-opus-5-6] [--tag TAG] [--class nl-code]

SET: semble, t3code, juju, otp, gravitino, velox, iggy, galaxy, orchard, flow. Appends to ../051-agent-names/names/KIND-TAG-SET.jsonl and goes on where
it stopped. Prints counts and costs, never a question or an answer: some of the sets are held out.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

LANGUAGE = {"t3code": "TypeScript", "juju": "Go", "otp": "Java", "gravitino": "Java", "velox": "C++",
            "iggy": "Rust", "galaxy": "Python", "orchard": "C#", "flow": "PHP"}
PROMPTS = {
    "names": """You are about to search a code base that you have not seen, written mainly in {language}. The search engine matches words, so it misses code that uses other words than the question.
List 5 to 10 strings that probably stand in the code or text that answers the question: names of types, functions, fields and files, APIs of libraries, configuration keys, error or log messages. Write each as the code base would write it, the most likely first. Do not explain and do not refuse: a guess is fine.
Answer with the strings only, one per line, without numbers, bullets or quotes.""",
    "para": """You are about to search a code base that you have not seen, written mainly in {language}.
Say the question again in other plain words, in 15 to 30 words. Do not use names of types, functions, files, libraries, products or configuration keys, and no error messages, except those that stand in the question.
Answer with the new wording only, on one line.""",
}


def queries(name):
    """(id, class, question, language)"""
    if name == "semble":
        split, n = json.loads((bench.HERE / "splits.json").read_text())["dev"], {}
        for t in bench.load_tasks(bench.load_specs()):
            i = n[t["repo"]] = n.get(t["repo"], -1) + 1
            if t["repo"] in split:
                yield f"{t['repo']}-{i}", t["category"], t["query"], t["language"]
        return
    dev = json.loads((bench.HERE / "t3-splits.json").read_text())["dev"]
    for q in t3.load_queries(t3.scope_of("fair" if name == "t3code" else name)[2]):
        if name != "t3code" or q["id"] in dev:
            yield q["id"], q["class"], q["query"], LANGUAGE[name]


def ask(system, question, model, cwd):
    """The answer with what it cost. Raises on a refusal of the service and on a call that is not covered by the plan."""
    cmd = ["claude", "-p", "--model", model, "--effort", "low", "--tools", "", "--system-prompt", system, "--setting-sources", "",
           "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC", "AI_AGENT"))}
    out = subprocess.run(cmd, input=question, cwd=cwd, env=env, capture_output=True, text=True, timeout=300).stdout
    events = [json.loads(line) for line in out.splitlines() if line.startswith("{")]
    if any(e.get("rate_limit_info", {}).get("isUsingOverage") for e in events):
        sys.exit("the plan is used up and calls would be billed as extra usage: stopped")
    end = events[-1]
    if end.get("type") != "result" or end["is_error"]:
        raise RuntimeError(end.get("subtype", "no result"))
    use = end["usage"]
    return {"answer": end["result"].strip(), "ms": end["duration_ms"], "ttft_ms": end.get("ttft_ms"),
            "in": use["input_tokens"] + use["cache_creation_input_tokens"] + use["cache_read_input_tokens"], "out": use["output_tokens"],
            "thinking": use.get("output_tokens_details", {}).get("thinking_tokens", 0)}


def run(asked, path, kind, model, jobs=6):
    """asked: (id, class, question, language). Appends the missing answers to `path`."""
    path.parent.mkdir(exist_ok=True)
    done = {json.loads(x)["id"] for x in path.read_text().splitlines()} if path.exists() else set()
    todo, failed = [q for q in asked if q[0] not in done], 0
    with tempfile.TemporaryDirectory() as cwd, ThreadPoolExecutor(jobs) as pool, path.open("a") as out:
        def one(q):
            for attempt in range(3):
                try:
                    return q[0], ask(PROMPTS[kind].format(language=q[3]), q[2], model, cwd)
                except (RuntimeError, subprocess.TimeoutExpired, IndexError, KeyError, ValueError):
                    if attempt == 2:
                        return q[0], None
        for i, answer in pool.map(one, todo):
            if answer:
                out.write(json.dumps({"id": i, "model": model, **answer}, ensure_ascii=False) + "\n")
                out.flush()
            failed += not answer
    print(f"{path.name}: {len(todo) - failed} new, {len(done)} before, {failed} failed", flush=True)
    return failed


def main():
    p = argparse.ArgumentParser()
    p.add_argument("sets", nargs="+")
    p.add_argument("--kind", default="names", choices=PROMPTS)
    p.add_argument("--model", default="claude-opus-5-6")
    p.add_argument("--tag", default="opus")
    p.add_argument("--class", dest="cls")
    a = p.parse_args()
    failed = [run([q for q in queries(s) if a.cls in (None, q[1])], HERE / f"names/{a.kind}-{a.tag}-{s}.jsonl", a.kind, a.model) for s in a.sets]
    sys.exit(any(failed))


if __name__ == "__main__":
    main()
