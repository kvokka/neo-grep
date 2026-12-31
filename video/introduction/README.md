# Introduction film

[HyperFrames](https://github.com/heygen-com/hyperframes) renders the introduction to neo-grep from HTML scenes.
To change the film, edit the source here and render it again. Never edit `film.mp4` directly.

## Bring it up to date

This needs [Bun](https://bun.sh) 1.5, [uv](https://docs.astral.sh/uv/) and FFmpeg, and no plugin. On Linux arm64, also set
`HYPERFRAMES_BROWSER_PATH` to a `chrome-headless-shell` or Chromium.

```sh
bun ci
bun run update
```

It collects the current values, renders the scenes that changed and takes the others from `film.mp4`. If anything fails,
the last film stays.

## Change what it shows

Ask Claude Code or Codex to edit the scenes with the
[project-video plugin](https://github.com/kvokka/kvokka-harness-plugins/tree/main/plugins/project-video#install)
and the HyperFrames skills. If the agent lacks either dependency, the agent must stop and share the installation link above.

## Film files

| Path | Contents |
|---|---|
| `STORYBOARD.md` | Scene descriptions and durations, with sources for each value on screen |
| `DECISIONS.md` | Who made each choice and when |
| `STORYLINES.md`, `SPEC.md`, `REVIEW.md` | Story options, design measurements, and notes from the last review |
| `boards/stills/` | Sketches the agent chose |
| `facts` | Script that prints the current values |
| `index.html` | Scene order and duration, sound, and values from the update |
| `compositions/` | One file per scene |
| `lib/`, `assets/` | Shared code, pictures, and sound |
| `package.json`, `bun.lock` | HyperFrames release and update tool commit |

Commit the files in the table. The update also writes `film.mp4` and `film.lock.json`.
The lock file records the inputs for each part of the film. Git ignores both files.
The documentation site build creates both files and the site stores them.
