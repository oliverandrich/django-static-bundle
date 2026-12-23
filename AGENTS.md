# AGENTS.md

Guidance for coding agents and contributors. Development setup and commit conventions are in
[CONTRIBUTING.md](CONTRIBUTING.md). README.md documents the behavior for users.

## Package layout

```
src/django_static_bundle/
├── asgi.py     # wrap(): servestatic in front of Django for static files and media
└── storage.py  # HashedStaticFilesStorage: import rewriting and esbuild bundles
```

`tests/test_browser.py` runs the page in `tests/site/` in Chromium, under Daphne and under granian.

## Invariants

- Development runs the source files. The package adds no feature that needs a build step there.
- `storage.py` imports `esbuild_bin` only while it bundles, so production runs without it.
- The bundle never replaces the collected entry in `STATIC_ROOT`.
  Django would take it for an up-to-date copy after a failed run.
- `HashedStaticFilesStorage` relies on undocumented parts of Django's `HashedFilesMixin`:
  the shape of `patterns`, `url_converter()`, its groups `matched` and `url`,
  and the `RuntimeError` for modules that import each other.
  The tox matrix runs the storage tests on every supported Django version.
- `wrap()` refuses an empty `MEDIA_ROOT` or `MEDIA_URL`, Django's defaults.
  They would serve the working directory at `/`.
