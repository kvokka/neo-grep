---
format: 1920x1080
duration: 24s
message: Search by text, syntax or meaning to find a payment call in context.
audience: Developers reading unfamiliar Rust
mode: autonomous
---

<!-- The project-video frame delimiter requires a spaced em dash. -->
<!-- vale Microsoft.Dashes = NO -->
<!-- vale ai-tells.EmDashUsage = NO -->
## Frame 1 — order
<!-- vale ai-tells.EmDashUsage = YES -->
<!-- vale Microsoft.Dashes = YES -->

<!-- The project-video format requires lowercase field names. -->
<!-- vale Microsoft.SentenceCase = NO -->
- scene: `Which line charges the order?`
- duration: 5s
- src: compositions/order.html
- reads: read the question (0 to 2s), then compare the two lines (2 to 5s).
- sound: one key sound per mention.
- facts: project name from Cargo.toml. Example. The file and both lines come from the Rust example in docs/first-search.md.
<!-- vale Microsoft.SentenceCase = YES -->

<!-- The project-video frame delimiter requires a spaced em dash. -->
<!-- vale Microsoft.Dashes = NO -->
<!-- vale ai-tells.EmDashUsage = NO -->
## Frame 2 — text
<!-- vale ai-tells.EmDashUsage = YES -->
<!-- vale Microsoft.Dashes = YES -->

<!-- The project-video format requires lowercase field names. -->
<!-- vale Microsoft.SentenceCase = NO -->
- scene: `Text finds both lines`
- duration: 6s
- src: compositions/text.html
- reads: read the literal search (0 to 3s), then the comment and call (3 to 6s).
- sound: a key for each line.
- facts: project name from Cargo.toml. Example. The grep command and both result lines come from docs/first-search.md.
<!-- vale Microsoft.SentenceCase = YES -->

<!-- The project-video frame delimiter requires a spaced em dash. -->
<!-- vale Microsoft.Dashes = NO -->
<!-- vale ai-tells.EmDashUsage = NO -->
## Frame 3 — syntax
<!-- vale ai-tells.EmDashUsage = YES -->
<!-- vale Microsoft.Dashes = YES -->

<!-- The project-video format requires lowercase field names. -->
<!-- vale Microsoft.SentenceCase = NO -->
- scene: `Syntax finds the call`
- duration: 6s
- src: compositions/syntax.html
- reads: match an argument with a Rust pattern (0 to 3s), then read the location and call (3 to 6s).
- sound: one key sound when the result appears.
- facts: project name from Cargo.toml. Example. The ast command and location come from docs/first-search.md.
<!-- vale Microsoft.SentenceCase = YES -->

<!-- The project-video frame delimiter requires a spaced em dash. -->
<!-- vale Microsoft.Dashes = NO -->
<!-- vale ai-tells.EmDashUsage = NO -->
## Frame 4 — context
<!-- vale ai-tells.EmDashUsage = YES -->
<!-- vale Microsoft.Dashes = YES -->

<!-- The project-video format requires lowercase field names. -->
<!-- vale Microsoft.SentenceCase = NO -->
- scene: `Ask for the surrounding code`
- duration: 7s
- src: compositions/context.html
- reads: ask where payment happens (0 to 3s), then read the function around the call (3 to 7s).
- sound: a run of keys as the lines appear.
- facts: project name from Cargo.toml. Example. The question, range, and function come from the search command and output in docs/first-search.md.
<!-- vale Microsoft.SentenceCase = YES -->
