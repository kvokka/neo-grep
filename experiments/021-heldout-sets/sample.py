"""Seeded draw of target candidates. A file is drawn uniformly, then a place inside it: no choice by interest.

    uv run python sample.py juju nl-code 40 [offset]     # prints candidates with their text
Queries take the candidates of this list in order; a skipped one has nothing to ask about.
"""

import random
import re
import sys

from repos import REPOS, SKIP, files, is_generated, is_test, lines, rst_heads, units, block_end

SEED = 21
MSG = {"iggy": r'(\[error|(error|warn|info|debug|panic|bail|anyhow|unreachable|eyre)!|context)\(.*"[^"]*\w+ \w+ \w+[^"]*"',
       "galaxy": r'(Exception|Error|log\.\w+|Invalid|Failure|Forbidden|NotFound)\b.*"[^"]*\w+ \w+ \w+[^"]*"',
       "juju": r'(errors\.\w+|fmt\.Errorf|\.(Errorf|Warningf|Infof|Debugf|Annotatef?)|ConstError)\(.*"[^"]*\w+ \w+ \w+[^"]*"',
       "gravitino": r'(Exception|LOG\.\w+|Error|check(Argument|State)|format)\b.*"[^"]*\w+ \w+ \w+[^"]*"',
       "orchard": r'(Exception|\bLog\w+|\b[SHT]\[|Error|Fail).*"[^"]*\w+ \w+ \w+[^"]*"',
       "flow": r"""(Exception|Error|->(error|warning|info|debug)|because|sprintf)\b.*['"][^'"]*\w+ \w+ \w+[^'"]*['"]""",
       "velox": r'(VELOX_\w+|LOG|Status::\w+|Error)\(.*"[^"]*\w+ \w+ \w+[^"]*"',
       "otp": r'(Exception|LOG\.\w+|Error|FMT|MESSAGE|Failure)\b.*"[^"]*\w+ \w+ \w+[^"]*"'}
KEY = {"iggy": r'#\[(arg|clap)\(|"IGGY_[A-Z_]+"|^[a-z_]+ = ',
       "galaxy": r'add_argument\(|environ|^      [a-z_]+:$',
       "juju": r'\.(String|Bool|Int|Duration|Uint\w*)?Var2?\(|"JUJU_[A-Z_]+"|^\s*\w+ += "[a-z]+(-[a-z0-9]+)+"',
       "gravitino": r'new ConfigBuilder\(|"gravitino\.[\w.-]+"|^\s+"[a-z]+([.-][a-z]+)+"|Option\(',
       "orchard": r'^    public [\w<>\[\]?.]+ \w+ \{ get; (set|init); \}|^\s+(//\s*)?"\w+": ',
       "flow": r"""(scalar|boolean|integer|enum|array|float|string)Node\('|addOption\(|getenv\(|^    public function \w+\(.*\): (self|static)|^    case [A-Z]\w+;""",
       "velox": r'^DEFINE_(bool|string|double|u?int\d+)\(|^      "[a-z0-9]+([_.-][a-z0-9]+)+",$',  # gflags, VELOX_QUERY_CONFIG(...)
       "otp": r'\.of\("\w+"\)|@Parameter|^  \w+\((true|false)'}


DOCS = (".md", ".mdx", ".rst")
OPTIONS = re.compile(r"config/schemas/(config|job_config|reports)\w*\.yml$|^core/.*config\.toml$|^velox/(?!.*/tests/).*Config\.h$"
                     r"|^src/.*(Options|Settings|Configuration)\.cs$|^src/OrchardCore\.Cms\.Web/appsettings\.json$"  # orchard
                     r"|^src/(?!.*/tests/).*(Options?|Config(uration)?(Builder)?|Bundle|Command)\.php$")  # options that are defined outside of the code


def draw(repo, cls, n):
    rng = random.Random(f"{SEED}-{repo}-{cls}")
    ext = REPOS[repo]["ext"]
    code = [f for f in files(repo) if f.endswith(ext) and not SKIP.search(f)]
    other = [f for f in files(repo) if not f.endswith(ext) and not f.endswith(DOCS) and not SKIP.search(f)]
    if cls.endswith(":test"):
        pool = [f for f in code if is_test(f)]
    elif cls == "cross-lang-misc":
        pool = other
    elif cls == "docs":
        pool = [f for f in files(repo) if f.endswith(DOCS) and not SKIP.search(f)]
    else:
        pool = [f for f in code if not is_test(f)]
        if cls == "config-option":  # one file defines most options, so it is drawn once per candidate
            pool = [f for f in files(repo) if OPTIONS.search(f)] * n
        if cls == "config-key":
            pool += [f for f in files(repo) if OPTIONS.search(f)]
    rng.shuffle(pool)
    for f in pool:
        if n <= 0:
            return
        if f.endswith(ext) and is_generated(repo, f):
            continue
        ls, us = lines(repo, f), []
        if cls.startswith(("nl-", "symbol")):
            us = [u for u in units(repo, f) if cls.startswith("symbol") or (u[4] - u[3] >= 5 and not (u[1] == "type" and u[4] - u[3] > 150))]
            if cls.startswith("symbol") and rng.random() < 0.5:
                us = [u for u in us if u[1] == "type"] or us
            spans = [(u[2], u[4], u[0]) for u in us]
        elif cls == "comment":  # long explanation in a comment
            spans = [(m[0], m[1], "") for m in blocks(ls)]
        elif cls.startswith("config"):
            rx = (MSG if cls == "config-msg" else KEY)[repo]
            spans = [(i, i, "") for i, t in enumerate(ls, 1) if re.search(rx, t)]
        elif cls == "docs":
            heads = [i for i, t in enumerate(ls, 1) if re.match(r"#+ ", t)] if not f.endswith(".rst") else [i for i, _ in rst_heads(ls)]
            heads = heads or [1]
            spans = [(i, block_end(repo, f, i), "") for i in heads if block_end(repo, f, i) - i >= 3]
        else:
            spans = [(1, len(ls), "")] if len(ls) >= 3 else []
        if spans:
            n -= 1
            yield f, *rng.choice(spans)


def blocks(ls):
    i = 0
    while i < len(ls):
        j = i
        while j < len(ls) and re.match(r"\s*(//|\*|/\*|#(?!\[))", ls[j]):
            j += 1
        if j - i >= 9 and not re.search(r"Copyright|Licensed|Apache Software", "".join(ls[i:i + 3])):
            yield i + 1, j
        i = max(j, i + 1)


if __name__ == "__main__":
    repo, cls, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
    show = int(sys.argv[4]) if len(sys.argv) > 4 else 30
    first = int(sys.argv[5]) if len(sys.argv) > 5 else 0
    for k, (f, s, e, name) in enumerate(draw(repo, cls, n)):
        if k < first:
            continue
        print(f"\n[{k}] {f}:{s}-{e} {name}")
        a, b = (max(1, s - 3), s + 3) if cls.startswith("config") else (s, min(e, s + show - 1))
        for t in lines(repo, f)[a - 1:b]:
            if t.strip():
                print("  " + t[:170])
