---
type: Laws
title: Search implementation
description: Change the Rust binary, build, or search models.
groups: [code]
files: ["src/**", "tests/**", "build.rs", "Cargo.toml", ".cargo/**"]
---

Write the least code that solves the task. Add options, wrappers, and abstractions when a caller needs them.
Explain why in comments. Mark intentional limits with `shortcut: <limit>, <when to upgrade>`.

Keep `unsafe_code = "forbid"`. Dependencies can contain unsafe code.
Use `read_at` or bundle immutable data with `include_bytes!`. Avoid memory mapping in project code.

Keep models in the `tiny` size class. Reject a larger, slower model even if it improves accuracy.

Update [the architecture guide](../../ARCHITECTURE.md) when a search path changes.
List new `ng` variables in [the user guide](../../README.md#environment-variables).

## Checks

👑 Keep the 500-line source limit. Use 300 seconds per test and 600 seconds for the full check.
Use the defaults in [mise.toml](../../mise.toml) unless the caller supplies a budget.

👑 Run the checks of [kvokka/gh-workflows](https://github.com/kvokka/gh-workflows) on a commit and in CI.
Use public tools for Rust and documentation in [GitHub Actions](../../.github/workflows).
