---
format: 1920x1080
duration: 24s
message: Search by text, syntax or meaning to find a payment call in context.
audience: Developers reading unfamiliar Rust
mode: autonomous
---

## Frame 1 — order

- scene: Which line charges the order?
- duration: 5s
- src: compositions/order.html
- reads: Read the question (0–2s), then compare the two lines (2–5s).
- sound: Two keys pick out two mentions.
- facts: Project name from Cargo.toml. Example. The file and both lines come from the Rust sample in docs/first-search.md.

## Frame 2 — text

- scene: Text finds both lines
- duration: 6s
- src: compositions/text.html
- reads: Read the literal search (0–3s), then the comment and call (3–6s).
- sound: A key for each line.
- facts: Project name from Cargo.toml. Example. The grep command and both result lines come from docs/first-search.md.

## Frame 3 — syntax

- scene: Syntax finds the call
- duration: 6s
- src: compositions/syntax.html
- reads: Match an argument with a Rust pattern (0–3s), then read the location and call (3–6s).
- sound: A single key as the result lands.
- facts: Project name from Cargo.toml. Example. The ast command and location come from docs/first-search.md.

## Frame 4 — context

- scene: Ask for the surrounding code
- duration: 7s
- src: compositions/context.html
- reads: Ask where payment happens (0–3s), then read the function around the call (3–7s).
- sound: A run of keys as the lines appear.
- facts: Project name from Cargo.toml. Example. The question, range and function come from the search command and output in docs/first-search.md.
