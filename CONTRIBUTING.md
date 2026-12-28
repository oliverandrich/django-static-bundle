# Contributing

Bug reports and pull requests are welcome. Keep each submission to one topic, and describe what
you did, what you expected and what happened instead.

## Development setup

The project uses [mise](https://mise.jdx.dev) for the toolchain and [uv](https://docs.astral.sh/uv/)
for dependencies.

```shell
mise trust
mise run bootstrap   # install dependencies into .venv
mise run test        # pytest with coverage
mise run test-all    # the Python and Django matrix via tox
mise run lint        # pre-commit, including ty and Ruff
mise run check       # ruff and ty alone, on tracked and untracked files
mise run build-docs  # the docs, failing on any warning
mise run serve-docs  # the docs on a local server, rebuilt on change
```

`mise run test-browser` runs the browser tests. They need `uv run playwright install chromium` once.

## Changes

- Write a failing test first, then the change.
- Use [Conventional Commits](https://www.conventionalcommits.org/) for commit messages.
- Add a line to the `## Unreleased` section of `CHANGELOG.md` for every user-visible change.

## Releases

Rename `## Unreleased` in `CHANGELOG.md` to the version and date, commit, and push a tag such as
`v0.1.0`. The release workflow publishes to TestPyPI, then PyPI, and creates a signed GitHub
release with that changelog section.
