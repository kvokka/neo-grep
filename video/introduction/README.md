# Film

A film about this project. It is made of HTML scenes that [HyperFrames](https://github.com/heygen-com/hyperframes)
renders. Never edit `film.mp4`: change its source here and render it again.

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

Ask Claude Code or Codex. The agent needs the plugin
[project-video](https://github.com/kvokka/kvokka-harness-plugins/tree/main/plugins/project-video#install) with the skills
of HyperFrames. An agent that does not have them stops here and gives the user that link.

## What is here

| Path | What it holds |
|---|---|
| `STORYBOARD.md` | each scene: what it shows, for how long, and the source of every value on screen |
| `DECISIONS.md` | who made the choices and when |
| `STORYLINES.md`, `SPEC.md`, `REVIEW.md` | the stories to choose from, the look in numbers, the notes of the last review |
| `boards/stills/` | the sketches the agent chose |
| `facts` | the script that prints the current values |
| `index.html` | the order and length of the scenes, the sound, and the values, which the update writes |
| `compositions/` | one file for each scene |
| `lib/`, `assets/` | what scenes share; pictures and sound |
| `package.json`, `bun.lock` | the release of HyperFrames and the commit of the update tool |

Commit all of it. The update also writes `film.mp4` and `film.lock.json`, which says what each part of the film was
rendered from. Git ignores both: the build of the documentation site makes them, and the site keeps them.
