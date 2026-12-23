# django-static-bundle

[![Tests](https://img.shields.io/github/actions/workflow/status/oliverandrich/django-static-bundle/test.yml?branch=main)](https://github.com/oliverandrich/django-static-bundle/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/django-static-bundle.svg)](https://pypi.org/project/django-static-bundle/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![License](https://img.shields.io/pypi/l/django-static-bundle)](https://github.com/oliverandrich/django-static-bundle/blob/main/LICENSE)
[![Django versions](https://img.shields.io/pypi/frameworkversions/django/django-static-bundle)](https://pypi.org/project/django-static-bundle/)
[![Python versions](https://img.shields.io/pypi/pyversions/django-static-bundle)](https://pypi.org/project/django-static-bundle/)
[![Downloads](https://static.pepy.tech/badge/django-static-bundle)](https://pepy.tech/project/django-static-bundle)
[![Downloads/month](https://static.pepy.tech/badge/django-static-bundle/month)](https://pepy.tech/project/django-static-bundle)

Write native ES modules and run them unbundled in development.
`collectstatic` bundles them for production.
There is no Node.js, no watcher and no new template tag.

- A static files storage bundles your entry scripts with [esbuild](https://esbuild.github.io/).
  It also rewrites imports in `*.js` and `*.mjs` files to hashed names.
- An ASGI wrapper serves static files, and on request media, without a separate file server.

Both build on [servestatic](https://github.com/Archmonger/ServeStatic), which compresses and serves the files.

## Quickstart

It needs Python 3.12+, Django 5.2+ and an ASGI server.

```shell
uv add django-static-bundle
uv add --group build "django-static-bundle[esbuild]"
```

Only `collectstatic` needs the `build` group. Production runs without esbuild.

Write the JavaScript as native modules in a static files directory. `app.js` is the entry, which imports the others:

```js
// static/js/app.js
import { startClock } from "./clock.mjs";

startClock(document.querySelector("#clock"));
```

```js
// static/js/clock.mjs
import { formatTime } from "./format.mjs";

export function startClock(element) {
  const tick = () => (element.textContent = formatTime(new Date()));
  tick();
  setInterval(tick, 1000);
}
```

```js
// static/js/format.mjs
export const formatTime = (date) => date.toLocaleTimeString();
```

Configure the storage in `settings.py`. `bundle` names the entry, not the modules it imports:

```python
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django_static_bundle.storage.HashedStaticFilesStorage",
        "OPTIONS": {"bundle": ["js/app.js"]},
    },
}
# Recommended: collectstatic deletes the unhashed copies.
SERVESTATIC_KEEP_ONLY_HASHED_FILES = True
```

`INSTALLED_APPS` stays as it is. Wrap the application in `asgi.py`:

```python
from django.core.asgi import get_asgi_application

from django_static_bundle.asgi import wrap

application = wrap(get_asgi_application())
```

Load only the entry in the template:

```html+django
{% load static %}
<p id="clock"></p>
<script type="module" src="{% static 'js/app.js' %}"></script>
```

The template stays the same, but the browser loads different files:

| | Requests |
|---|---|
| Development | `js/app.js`, `js/clock.mjs` and `js/format.mjs`, as you wrote them |
| Production, after `collectstatic` | one minified file with all three, such as `js/app.c723b71c677a.js` |

## Background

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

## When it acts

| Phase | `wrap()` | Storage |
|---|---|---|
| Development, `DEBUG=True` | returns the application unchanged | `{% static %}` returns unhashed names; the browser loads each module |
| `collectstatic` | not involved | bundles, hashes and compresses |
| Production, `DEBUG=False` | serves `STATIC_ROOT` and, on request, `MEDIA_ROOT` | reads the manifest; esbuild is not needed |

## Storage options

Set them in `settings.py`, under `OPTIONS` of the `staticfiles` storage:

| Option | Default | Meaning |
|---|---|---|
| `bundle` | `[]` | The entry scripts, by their names below `STATIC_URL`. Without entries, esbuild never runs. |
| `banner` | `""` | A comment that starts every bundle, such as a license line. Minifying drops all others except legal comments. |
| `esbuild` | `None` | The path of an esbuild binary. By default, the package `esbuild-bin` provides it. |

`collectstatic` stops with an error if an entry does not exist, esbuild is missing or a build fails.

[esbuild-bin](https://pypi.org/project/esbuild-bin/) repackages the official binary and is not part of the esbuild project.
Set `esbuild` to use a binary from another source.

## Arguments of `wrap()`

Pass them in `asgi.py`:

```python
application = wrap(get_asgi_application(), media=True, media_max_age=3600)
```

| Argument | Default | Meaning |
|---|---|---|
| `media` | `False` | Also serves `MEDIA_ROOT` at `MEDIA_URL`. See [Media](#media). |
| `media_max_age` | `0` | The seconds a browser reuses a media file without asking. With `0`, it asks before each reuse. |
| `immutable` | `None` | Whether browsers keep every static file for good. With `None`, the content hash in the name decides. See [Caching](#caching). |

## Caching

- A name with a content hash, as `collectstatic` writes it, is `immutable`: browsers never ask for it again.
- Any other static file is sent with `max-age=0`, so browsers revalidate it.
- If `STATIC_URL` changes with every release, such as `/static/1.4/`, pass `wrap(application, immutable=True)`.
  This keeps every static file for good, hashed or not. `immutable=False` revalidates every file.

Below a path prefix, set `FORCE_SCRIPT_NAME` or start `STATIC_URL` and `MEDIA_URL` with the prefix.
The server must pass on the full path.

## Writing the JavaScript

Development has no build step, so the browser must understand the source files:

- Import by relative path with the file extension: `import { part } from "./part.mjs"`.
- Bare names such as `import "htmx.org"` do not work. Neither do TypeScript and JSX.
- Every entry becomes a bundle of its own. Two entries that import one module each hold a copy, with its own state.
- `import.meta.url` names the bundle in production, not the module. Pass the URL of an asset from the template instead.
- Modules in a bundle may import each other in a circle. `collectstatic` rejects a circle outside a bundle.

If you need npm packages, TypeScript or code splitting, use [django-vite](https://github.com/MrBin99/django-vite).

Development never runs the bundle. Test the output of `collectstatic` in a browser before a release.

## Media

`wrap(application, media=True)` also serves `MEDIA_ROOT` at `MEDIA_URL`.
In development, add Django's [`static()` helper](https://docs.djangoproject.com/en/stable/howto/static-files/#serving-files-uploaded-by-a-user-during-development) to the URLconf instead.

- A new upload is available at once.
- Responses carry an `ETag` and `no-cache`. Browsers store the file and ask before each reuse.
  An unchanged file costs a `304` response without a body.
- With `wrap(application, media=True, media_max_age=3600)`, browsers reuse a file for an hour without asking.
  A file replaced under the same name then shows up to an hour late.
- Responses carry `nosniff` and the policy `default-src 'none'; sandbox`, so an uploaded SVG or HTML file runs no script.
- Responses carry no `Access-Control-Allow-Origin`.
- Text files declare no charset, since uploads arrive in any encoding.

Know the limits before you turn it on:

- Every file is public to anyone who knows its URL. There is no permission check.
- Uploads share the origin of your site. A separate domain isolates them better.
- The files lie on a local disk, so several machines need shared storage.

A `STATIC_URL` or `MEDIA_URL` with a host, such as an S3 bucket, turns that part off.

## Docker

The final image needs the collected files, not esbuild:

```dockerfile
RUN uv sync --frozen --no-dev --group build
RUN python manage.py collectstatic --no-input
RUN uv pip uninstall esbuild-bin
```

Run this in a build stage and copy the environment and `STATIC_ROOT` into the final stage.

## Tests

The manifest storage raises an error for files that `collectstatic` has not seen.
Use Django's plain storage in the test settings:

```python
STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}
```

## Alternatives

- [django-manifeststaticfiles-enhanced](https://github.com/blighj/django-manifeststaticfiles-enhanced) improves the manifest storage and does not bundle.
- [django-esm](https://github.com/codingjoe/django-esm) serves native modules through an import map and takes packages from npm.
- [django-vite](https://github.com/MrBin99/django-vite) integrates the Vite toolchain.

## License

MIT
