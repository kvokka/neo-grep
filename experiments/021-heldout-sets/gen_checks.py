"""Write <repo>/exact.jsonl (ripgrep 16) and <repo>/structural.jsonl (ast-grep 0.51): checks with expected counts.

    uv run python gen_checks.py juju|otp|iggy|galaxy
Both tools run from the repository root with their default filters. The checkout must be clean at the pinned commit.
"""

import json
import subprocess
import sys

from repos import HELDOUT, REPOS, set_dir

A, S = "application/src/main/java", "street/src/main/java"
# (pattern, flags, path)
EXACT = {
    "juju": [
        ("JUJU_AGENT_SOCKET_ADDRESS", ["-F"], "."),
        ("unexpected writer installed as buffered log writer", ["-F"], "."),
        ("saas-ingress-allow", ["-F"], "."),
        ("errors.Capture(err)", ["-F"], "domain"),
        ("tc.ErrorIsNil", ["-F"], "internal/worker"),
        ("//go:generate", ["-F"], "."),
        ("{ref}`", ["-F"], "docs/howto"),
        ("→", ["-F"], "docs"),
        ("==> TEST SKIPPED:", ["-F"], "tests"),
        ("JUJU_[A-Z0-9_]+", [], "."),
        (r"func \(s \*\w+Suite\) Test\w+Error\w*\(", [], "domain"),
        (r"^import \($", [], "core"),
        (r"\bTODO\(\w+\)", [], "."),
        (r"os\.Getenv\(\"[A-Z_]+\"\)", [], "."),
        (r"CREATE (UNIQUE )?INDEX \w+", [], "domain/schema"),
        (r"\d+\.\d+\.\d+-\w+", [], "docs"),
        ("^#{3} ", [], "docs/reference"),
        ("(?i)kubernetes", [], "apiserver"),
        (r"func \w+\[", [], "."),
        (r"^\s*return nil, errors\.(Trace|Capture)\(err\)$", [], "."),
        (r"sqlair\.(Prepare|M|TX)\b", [], "domain/relation"),
        ("charmhub", ["-i"], "cmd"),
        ("lxd", ["-i"], "docs"),
        ("model config", ["-i", "-F"], "."),
        ("juju status", ["-i", "-F"], "docs"),
        ("life", ["-w"], "domain/removal"),
        ("Wait", ["-w"], "internal/worker"),
        ("ModelUUID", ["-w"], "."),
        ("uuid", ["-w", "-i"], "core"),
        ("nil", ["-w", "-F"], "api/base"),
    ],
    "otp": [
        ("A read-only FeedPartitionedMap can not be modified", ["-F"], "."),
        ("discardMinTransferTimes", ["-F"], "."),
        ("no transfers are possible", ["-F"], "."),
        ("FeedScopedId.parse", ["-F"], A),
        ("@Nullable", ["-F"], S),
        ("∙", ["-F"], "doc/user"),
        ("<!-- INSERT:", ["-F"], "doc/templates"),
        ("assertThrows(", ["-F"], "application/src/test"),
        ("@deprecated(reason", ["-F"], "application/src/main/resources"),
        (r"Duration\.of(Seconds|Minutes)\(\d+\)", [], "."),
        (r"public (final )?record \w+", [], "."),
        (r"^import static ", [], "raptor"),
        (r"\bTODO\b", [], "."),
        (r"\.since\(V2_\d+\)", [], A),
        (r"throw new \w+Exception\(\"[^\"]+\"\)", [], "."),
        (r"#\d{4}\b", [], "doc/user/Changelog.md"),
        (r"^#{2,3} ", [], "doc"),
        (r"(?i)geofencing", [], "street"),
        (r"useState<[^>]+>\(", [], "client/src"),
        (r"\d+_\d{3}\b", [], "raptor"),
        (r"<artifactId>[\w-]+</artifactId>", [], "pom.xml"),
        ("raptor", ["-i"], "doc"),
        ("wheelchair", ["-i"], A),
        ("open street map", ["-i", "-F"], "."),
        ("graph build", ["-i", "-F"], "."),
        ("stop", ["-w"], "raptor/router/src/main"),
        ("Leg", ["-w"], A),
        ("RouteRequest", ["-w"], "."),
        ("id", ["-w", "-i"], "client/src"),
        ("null", ["-w", "-F"], "core"),
    ],
    "iggy": [
        ("IGGY_ROOT_PASSWORD", ["-F"], "."),
        ("did not read the positions of its partitions yet", ["-F"], "."),
        ("x-amz-security-token", ["-F"], "."),
        ("compio::time::sleep", ["-F"], "."),
        ("#[serde(default)]", ["-F"], "core"),
        ("Identifier::named(", ["-F"], "core/integration"),
        ("await?;", ["-F"], "examples/rust"),
        ("→", ["-F"], "."),
        ("@JsonProperty(", ["-F"], "foreign/java"),
        (r"IGGY_[A-Z0-9_]+", [], "."),
        (r"pub(\(crate\))? async fn \w+", [], "core/server"),
        (r"^use crate::", [], "core/sdk"),
        (r"\bTODO\(\w+\)", [], "."),
        (r"#\[error\(\"[^\"]+\"\)\]", [], "core/common"),
        (r"func \(\w+ \*\w+\) \w+\(", [], "foreign/go"),
        (r"\d+\.\d+\.\d+-\w+", [], "docs"),
        (r"^#{2,3} ", [], "docs"),
        (r"(?i)superblock", [], "core/consensus"),
        (r"Result<\w+, \w+Error>", [], "."),
        (r"^\s*return Err\(\w+::\w+\);$", [], "."),
        (r"0x[0-9a-fA-F]{4,}\b", [], "core"),
        ("kafka", ["-i"], "gateways"),
        ("websocket", ["-i"], "core/configs"),
        ("consumer group", ["-i", "-F"], "."),
        ("high watermark", ["-i", "-F"], "."),
        ("offset", ["-w"], "core/partitions"),
        ("Topic", ["-w"], "foreign/csharp"),
        ("IggyError", ["-w"], "."),
        ("uuid", ["-w", "-i"], "core"),
        ("null", ["-w", "-F"], "foreign/node/src"),
    ],
    "galaxy": [
        ("GALAXY_TEST_NO_CLEANUP", ["-F"], "."),
        ("MaveDB file sources are read-only", ["-F"], "."),
        ("enable_beacon_integration", ["-F"], "."),
        ("raise NotImplementedError()", ["-F"], "lib"),
        ("trans.sa_session.commit()", ["-F"], "lib/galaxy/managers"),
        ("@pytest.mark.parametrize(", ["-F"], "test/unit"),
        ("<![CDATA[", ["-F"], "tools"),
        ("→", ["-F"], "doc/source/admin"),
        ("<script setup lang=\"ts\">", ["-F"], "client/src"),
        (r"GALAXY_[A-Z0-9_]+", [], "."),
        (r"class \w+\(BaseModel\):", [], "."),
        (r"^from galaxy\.model import \($", [], "lib"),
        (r"\b(TODO|FIXME):", [], "."),
        (r"os\.environ\.get\(\"[A-Z_]+\"", [], "."),
        (r"def test_\w+_(fails|raises)\w*\(", [], "."),
        (r"Pull Request \d{5}\b", [], "doc/source/releases"),
        (r"^={3,}$", [], "doc/source/admin"),
        (r"(?i)singularity", [], "lib/galaxy/tool_util"),
        (r"defineStore\(\"\w+\"", [], "client/src"),
        (r"^\s*raise \w+Exception\(f?\"[^\"]+\"\)$", [], "."),
        (r"format=\"(bam|bed|fasta)\"", [], "test/functional/tools"),
        ("slurm", ["-i"], "lib"),
        ("kubernetes", ["-i"], "doc"),
        ("job destination", ["-i", "-F"], "."),
        ("tool shed", ["-i", "-F"], "doc/source/admin"),
        ("history", ["-w"], "lib/galaxy/managers"),
        ("HDA", ["-w"], "."),
        ("DatasetPopulator", ["-w"], "."),
        ("uuid", ["-w", "-i"], "client/src"),
        ("None", ["-w", "-F"], "lib/galaxy/workflow"),
    ],
}
# (lang, pattern, path)
STRUCTURAL = {
    "juju": [
        ("go", "errors.Annotatef($ERR, $$$ARGS)", "cmd"),
        ("go", "if $ERR != nil { return $ERR }", "internal/provider"),
        ("go", "defer $F()", "internal/worker"),
        ("go", "defer func() { $$$BODY }()", "."),
        ("go", "go func() { $$$BODY }()", "."),
        ("go", "make(chan $T)", "."),
        ("go", "make(map[$K]$V)", "domain"),
        ("go", "for $K, $V := range $M { $$$BODY }", "api"),
        ("go", "c.Assert($X, tc.ErrorIsNil)", "core"),
        ("go", "switch $X := $Y.(type) { $$$CASES }", "."),
        ("go", "$X = append($X, $Y...)", "apiserver"),
        ("go", "func ($R $T) Validate() error { $$$BODY }", "domain"),
        ("go", "type $N interface { $$$M }", "core"),
        ("python", "def $NAME($$$ARGS): $$$BODY", "."),
        ("bash", "juju deploy $$$ARGS", "tests/suites"),
    ],
    "otp": [
        ("java", "Objects.requireNonNull($A)", "raptor"),
        ("java", "throw new IllegalArgumentException($$$A)", "."),
        ("java", "throw new IllegalStateException($MSG)", "application/src/main"),
        ("java", "$X == null ? $A : $B", "."),
        ("java", "LOG.warn($$$ARGS)", "application/src/main"),
        ("java", "List.of()", "application/src/main"),
        ("java", "assertEquals($A, $B)", "core"),
        ("java", "new ArrayList<>()", "street"),
        ("java", "for ($T $V : $C) { $$$BODY }", "raptor/router/src/main"),
        ("java", "if ($X instanceof $T $V) { $$$B }", "."),
        ("java", "$S.stream().map($F).toList()", "application/src/main"),
        ("java", "try ($$$R) { $$$B }", "application/src/main"),
        ("tsx", "useState($INIT)", "client/src"),
        ("ts", "export function $N($$$A) { $$$B }", "client/src"),
        ("python", "print($A)", "script"),
    ],
    "iggy": [
        ("rust", "$X.unwrap()", "core/server"),
        ("rust", "$X.expect($MSG)", "core/common"),
        ("rust", "return Err($E)", "core"),
        ("rust", "if let Some($V) = $X { $$$BODY }", "core/partitions"),
        ("rust", "let $V = $X else { $$$BODY };", "core"),
        ("rust", "match $X { $$$ARMS }", "core/consensus"),
        ("rust", "impl $T for $U { $$$BODY }", "core/common"),
        ("rust", "assert_eq!($A, $B)", "core/binary_protocol"),
        ("rust", "tokio::spawn($$$A)", "."),
        ("rust", "Vec::with_capacity($N)", "core"),
        ("rust", "for $V in $X { $$$BODY }", "core/sdk"),
        ("java", "throw new $E($$$A)", "foreign/java"),
        ("go", "if $ERR != nil { return $ERR }", "foreign/go"),
        ("csharp", "await $X", "foreign/csharp"),
        ("ts", "export const $N = $V", "foreign/node/src"),
    ],
    "galaxy": [
        ("python", "log.debug($$$ARGS)", "lib/galaxy/jobs"),
        ("python", "raise NotImplementedError()", "lib"),
        ("python", "super().__init__($$$ARGS)", "lib/galaxy/tools"),
        ("python", "with open($F) as $H: $$$BODY", "."),
        ("python", "isinstance($X, str)", "lib/galaxy"),
        ("python", "$X is None", "lib/galaxy/managers"),
        ("python", "assert $A == $B", "test/unit/app"),
        ("python", "class $N(BaseModel): $$$BODY", "lib"),
        ("python", "for $K, $V in $X.items(): $$$BODY", "lib/galaxy/model"),
        ("python", "os.path.join($$$ARGS)", "scripts"),
        ("python", "return [$A for $B in $C]", "lib"),
        ("python", "select($A).where($$$B)", "lib/galaxy"),
        ("ts", "ref<$T>($V)", "client/src/stores"),
        ("ts", "export function $N($$$A) { $$$B }", "client/src"),
        ("js", "vi.fn()", "client/src"),
    ],
}


def run(repo, cmd):
    p = subprocess.run(cmd, cwd=HELDOUT / REPOS[repo]["dir"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if p.returncode not in (0, 1):
        sys.exit(f"{cmd}: {p.stderr}")
    return p.stdout.splitlines()


def exact_counts(repo, pattern, flags, path):
    """(matching lines, files with a match)"""
    out = run(repo, ["rg", "--no-config", "--count", "--with-filename", *flags, "-e", pattern, "--", path])
    return sum(int(line.rsplit(":", 1)[1]) for line in out), len(out)


def structural_count(repo, lang, pattern, path):
    return len(run(repo, ["ast-grep", "run", "--lang", lang, "--pattern", pattern, "--json=stream", path]))


if __name__ == "__main__":
    repo = sys.argv[1]
    with open(set_dir(repo) / "exact.jsonl", "w") as f:
        for i, (pattern, flags, path) in enumerate(EXACT[repo], 1):
            n, files = exact_counts(repo, pattern, flags, path)
            print(n, files, pattern, flags, path)
            assert files, pattern
            f.write(json.dumps({"id": f"{repo}-ex-{i:02}", "pattern": pattern, "flags": flags, "path": path,
                                "expected_match_lines": n, "expected_files": files}, ensure_ascii=False) + "\n")
    with open(set_dir(repo) / "structural.jsonl", "w") as f:
        for i, (lang, pattern, path) in enumerate(STRUCTURAL[repo], 1):
            n = structural_count(repo, lang, pattern, path)
            print(n, lang, pattern, path)
            f.write(json.dumps({"id": f"{repo}-st-{i:02}", "lang": lang, "pattern": pattern, "path": path, "expected_matches": n}) + "\n")
