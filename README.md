# django-static-bundle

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

Configure the storage in `settings.py`:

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

`INSTALLED_APPS` needs no entry. Wrap the application in `asgi.py`:

```python
from django.core.asgi import get_asgi_application

from django_static_bundle.asgi import wrap

application = wrap(get_asgi_application())
```

Load the entry as a module. The tag is the same in development and in production:

```html
<script type="module" src="{% static 'js/app.js' %}"></script>
```

## When it acts

| Phase | `wrap()` | Storage |
|---|---|---|
| Development, `DEBUG=True` | returns the application unchanged | `{% static %}` returns unhashed names; the browser loads each module |
| `collectstatic` | not involved | bundles, hashes and compresses |
| Production, `DEBUG=False` | serves `STATIC_ROOT` and, on request, `MEDIA_ROOT` | reads the manifest; esbuild is not needed |

## Storage options

| Option | Default | Meaning |
|---|---|---|
| `bundle` | `[]` | The entry scripts, by their names below `STATIC_URL`. Without entries, esbuild never runs. |
| `banner` | `""` | A comment that starts every bundle, such as a license line. Minifying drops all others except legal comments. |
| `esbuild` | `None` | The path of an esbuild binary. By default, the package `esbuild-bin` provides it. |

`collectstatic` stops with an error if an entry does not exist, esbuild is missing or a build fails.

## Caching

- A name with a content hash, as `collectstatic` writes it, is `immutable`: browsers never ask for it again.
- Any other static file is sent with `max-age=0`, so browsers revalidate it.
- If `STATIC_URL` changes with every release, such as `/static/1.4/`, pass `wrap(application, immutable=True)`.
  This keeps every static file for good, hashed or not. `immutable=False` revalidates every file.

Below a path prefix, set `FORCE_SCRIPT_NAME` or start `STATIC_URL` and `MEDIA_URL` with the prefix.
The server must pass on the full path.

[esbuild-bin](https://pypi.org/project/esbuild-bin/) repackages the official binary and is not part of the esbuild project.
Set `esbuild` to use a binary from another source.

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

- A new upload is available at once. Responses carry an `ETag` and `no-cache`, so browsers revalidate.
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
