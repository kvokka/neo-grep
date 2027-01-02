# Documentation site

These pages help people install and use `ng`. Start with [installation](install.md)
or try the [first search](first-search.md) with an existing binary.

| Task | Guide |
| --- | --- |
| Search by syntax or meaning | [Choose a search](queries.md) |
| Configure a Model Context Protocol client | [Connect an agent](agents.md) |
| Investigate missing matches | [Troubleshooting](troubleshooting.md) |
| Read output in a script | [Commands and exit codes](commands.md) |
| Choose what stays on disk | [Indexes and settings](indexes.md) |

On each push to `main`, the [publication workflow](../.github/workflows/docs-site.yml)
builds the site and its introduction and publishes them to GitHub Pages.
Read the [published site](https://kvokka.github.io/neo-grep/) or check the [site settings](site.toml).
Keep generated pages, dependencies, and rendered media out of Git.

## Build and preview

After downloading the models, run `mise run docs:build` from the project root.
On Linux Arm64 set `HYPERFRAMES_BROWSER_PATH` to Chromium or Chrome Headless Shell.
The build generates command pages from the Rust parser and renders the [introduction](../video/introduction/README.md).
Use `mise run docs:preview` to build and serve the site locally.
Run `mise run docs:check` to build the site and check HTML and Markdown links.
It also compares the build commands on the home page with the first shell block in [installation](install.md).
The build compares links in the Markdown copies with the combined text for agents.
Run `mise run docs` for the site, examples, prose and links, including the web.
Use `mise run docs --offline` to skip web link requests. The build can still download dependencies.
Keep exceptions for addresses without reader pages in [lychee.toml](../lychee.toml).
