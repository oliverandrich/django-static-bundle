# Changelog

## Unreleased

### 🚀 Features
- **`HashedStaticFilesStorage` bundles entry scripts with esbuild during `collectstatic`.**
  It also rewrites imports in `*.js` and `*.mjs` files to hashed names.
- **`wrap()` serves static files in front of an ASGI application.**
  `media=True` also serves uploads, with headers that keep them from running script.
  `immutable` suits a `STATIC_URL` that changes with every release.
