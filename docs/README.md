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

The [site settings](site.toml) give the GitHub Pages address for links.
The [build command](site.sh) uses the project-site tool.
Keep generated pages, dependencies, and rendered media out of Git.

## Build and preview

After downloading the models, run `mise run docs:build` from the project root.
On Linux Arm64 set `HYPERFRAMES_BROWSER_PATH` to Chromium or Chrome Headless Shell.
The build generates command pages from the Rust parser and renders the [introduction](../video/introduction/README.md).
Use `mise run docs:preview` to build and serve the site locally.
Run `mise run docs:check` to build and check both HTML and Markdown links.
