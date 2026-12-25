---
type: Laws
title: Project documentation
description: Decide where to publish conclusions and which files Vale checks.
groups: [docs]
files: ["**/*.md", "**/*.markdown", ".vale.ini", "tasks.toml", "scripts/docs.py"]
---

👑 Apply Vale to project documentation. Include published conclusions even when the evidence comes from experiments.

- Explain commands in [the user guide](../../README.md).
- Describe search paths in [the architecture guide](../../ARCHITECTURE.md).
- Publish comparisons and their limits in [the benchmark report](../../BENCHMARKS.md).
- Check agent instructions, laws, and engineering guides too.

👑 Keep intermediate material out of Vale. This includes the experiment archive, journal, scripts, and raw results.
Treat test fixtures as input data. Preserve their exact text.

When adopting a result, update the relevant project page and link to the evidence.
Run `mise run docs` to check prose and links. Keep link checks independent of Vale's scope.
