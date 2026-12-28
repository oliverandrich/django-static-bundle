# Background

The package comes from Django projects that run on [Granian](https://github.com/emmett-framework/granian) alone,
without nginx or another file server behind the reverse proxy.

- [WhiteNoise](https://github.com/evansd/whitenoise) served their static files from Python threads under ASGI.
- Granian's own static file mount replaced it, but sent no `ETag` and no compressed files. Uploads were not served at all.
- servestatic, a fork of WhiteNoise with ASGI support, closed these gaps.
  It keeps the hashed names, the compression and the long cache lifetime.
  Granian sends whole files itself, through the ASGI extension `pathsend`.
- One of the projects then grew to about 25 native modules. Bundling them in `collectstatic` kept Node.js out.

The package fits a project that runs on an ASGI server, writes its own JavaScript as native modules
and wants neither a Node.js toolchain nor a separate file server.
`wrap()` and the hashed names also work without a bundle.

## Alternatives

- [django-manifeststaticfiles-enhanced](https://github.com/blighj/django-manifeststaticfiles-enhanced) improves the manifest storage and does not bundle.
- [django-esm](https://github.com/codingjoe/django-esm) serves native modules through an import map and takes packages from npm.
- [django-vite](https://github.com/MrBin99/django-vite) integrates the Vite toolchain.
