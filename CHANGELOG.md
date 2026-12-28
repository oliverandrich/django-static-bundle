# Changelog

## Unreleased

### 📚 Documentation
- **The documentation moved from the README to [Read the Docs](https://django-static-bundle.readthedocs.io/).**

## 0.1.1 (2026-12-27)

### 🐛 Bug Fixes
- **`wrap(media=True)` works with servestatic 4.5.2.**
  Every media request raised a `TypeError` there.

## 0.1.0 (2026-12-23)

### 🚀 Features
- **`HashedStaticFilesStorage` bundles entry scripts with esbuild during `collectstatic`.**
  It also rewrites imports in `*.js` and `*.mjs` files to hashed names.
- **`wrap()` serves static files in front of an ASGI application.**
  `media=True` also serves uploads, with headers that keep them from running script.
  `media_max_age` sets how long browsers reuse an upload without asking.
  `immutable` suits a `STATIC_URL` that changes with every release.
