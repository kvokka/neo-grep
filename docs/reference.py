"""Generate the website reference from the development build of ng."""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
MARK = "<!-- Generated from the ng parser. Edit the Rust command declarations. -->"


def examples():
    # The Shop tests already run the complete tutorial, query and JSON examples.
    tested = set()
    calls = {}
    for path in [ROOT / "README.md", *DOCS.glob("*.md")]:
        page = path.read_text()
        if MARK in page:
            continue
        for line in re.findall(r"^ng .+$", page, re.M):
            if path.name in {"first-search.md", "queries.md", "indexes.md", "troubleshooting.md"}:
                tested.add(line)
            calls[line] = False
        for line in re.findall(r"`(ng [^`\n]+)`", page):
            if path.name == "commands.md" and "--json" in line:
                tested.add(line)
            calls.setdefault(line, True)
    for line, inline in calls.items():
        if line in tested:
            continue
        if inline:
            line = re.sub(r"\[([^\]]+)\]", r"\1", line)
            line = line.replace("-k K", "-k 1").replace("-l LANG", "-l rust").replace("text|semantic", "text")
        yield inline, shlex.split(line)


def run(*args, **kwargs):
    try:
        return subprocess.run(args, check=True, timeout=300, cwd=ROOT, text=True, **kwargs)
    except subprocess.CalledProcessError as error:
        print(error.stdout or error.stderr or "", file=sys.stderr)
        raise


def commands(cmd, path=()):
    for name, child in cmd["subcommands"].items():
        if not child["hide"]:
            yield (*path, name), child
            yield from commands(child, (*path, name))


def page(title, description, body):
    return f"---\ntitle: {json.dumps(title)}\ndescription: {json.dumps(description)}\n---\n{MARK}\n{body.strip()}\n"


def export(out):
    run("cargo", "test", "--locked", "--bin", "ng", "reference::command_reference", "--", "--exact",
        env={**os.environ, "NG_REFERENCE_DIR": str(out)})
    return out / "ng.kdl"


def validate(spec):
    result = run("usage", "lint", spec, "--warnings-as-errors", "--format", "json", stdout=subprocess.PIPE)
    missing = [item for item in json.loads(result.stdout) if item["code"].startswith("missing-")]
    if missing:
        raise ValueError(missing)


def example_first(body, cmd, title):
    # Clap puts examples after the flags. Show them above long flag lists on the site.
    help_text = cmd.get("after_help", "")
    if "\n    ng " not in help_text:
        if cmd["subcommands"]:
            return body
        raise ValueError(f"{title} needs an example")
    main, lead, example = body.rpartition("\n" + help_text.splitlines()[0] + "\n")
    if not lead or "\n```\nng " not in example:
        raise ValueError(f"{title} missing its generated example")
    intro, heading, options = main.partition("\n## ")
    return f"{intro.rstrip()}\n{lead}\n{example.strip()}\n{heading}{options}"


def generate(out):
    spec = export(out)
    run("usage", "generate", "markdown", "--multi", "--file", spec, "--out-dir", out / "cli",
        "--url-prefix", ".", "--indented-blocks-to-code-fences",
        "--template", "index=docs/.vitepress/cli-index.tera")
    data = run("usage", "generate", "json", "--file", spec, capture_output=True).stdout
    root = json.loads(data)["cmd"]
    if not root["subcommands"]:
        raise ValueError("No commands in the exported specification")
    files = {".vitepress/commands.json": json.dumps({"generated": MARK, "cmd": root}) + "\n"}
    overview = ["# Command reference", "", "| Command | Purpose |", "| --- | --- |"]
    for parts, cmd in commands(root):
        title = "ng " + " ".join(parts)
        name = "cli/" + "/".join(parts) + ".md"
        body = (out / name).read_text().split("\n", 1)[1]
        body = example_first(body, cmd, title)
        if name == "cli/index.md":
            name = "cli/build-index.md"
        if parts == ("mcp",):
            for tool in json.loads((out / "tools.json").read_text()):
                schema = json.dumps(tool["inputSchema"], indent=2)
                body += f"\n## {tool['name']}\n\n{tool['description']}\n\n```json\n{schema}\n```\n"
        description = cmd["help"].splitlines()[0]
        overview.append(f"| [`{title}`]({name}) | {description} |")
        for flag in cmd["flags"]:
            if flag.get("required"):
                label = f"**`{flag['usage']}`**"
                if label not in body:
                    raise ValueError(f"{title} missing {label}")
                body = body.replace(label, label + " (required)")
        files[name] = page(title, description, re.sub(r"^```\n(?=ng )", "```sh\n", body, flags=re.M))
    overview.extend(["", "## Global flags", ""])
    overview.extend(f"- `{flag['usage']}` — {flag['help']}" for flag in root["flags"])
    files["cli.md"] = page("Command reference", "Look up arguments, options and examples for each command.", "\n".join(overview))
    return files


def install(files):
    # Preflight all targets before replacing any file. Only retire pages we generated.
    previous = {p for p in (DOCS / "cli").rglob("*.md") if MARK in p.read_text()}
    for name in files:
        target = DOCS / name
        if target.resolve() != target or not target.resolve().is_relative_to(DOCS):
            raise ValueError(f"Invalid reference path {target}")
        previous.discard(target)
        if target.exists():
            content = target.read_text()
            if MARK not in content:
                raise ValueError(f"Refusing to overwrite {target}")
    for name, content in files.items():
        target = DOCS / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False) as tmp:
            tmp.write(content)
        os.replace(tmp.name, target)
    for path in previous:
        path.unlink()


if __name__ == "__main__":
    if sys.argv[1:] == ["examples"]:
        print(json.dumps(list(examples())))
    else:
        with tempfile.TemporaryDirectory() as folder:
            if sys.argv[1:] == ["validate"]:
                validate(export(Path(folder)))
            else:
                install(generate(Path(folder)))
