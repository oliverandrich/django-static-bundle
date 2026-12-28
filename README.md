# django-static-bundle

[![Tests](https://img.shields.io/github/actions/workflow/status/oliverandrich/django-static-bundle/test.yml?branch=main)](https://github.com/oliverandrich/django-static-bundle/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/django-static-bundle.svg)](https://pypi.org/project/django-static-bundle/)
[![Docs](https://readthedocs.org/projects/django-static-bundle/badge/?version=latest)](https://django-static-bundle.readthedocs.io/)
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
  It also rewrites imports in `*.js` and `*.mjs` files to hashed names. See [Storage](https://django-static-bundle.readthedocs.io/en/latest/storage.html).
- An ASGI wrapper serves static files, and on request media, without a separate file server.
  See [Serving files](https://django-static-bundle.readthedocs.io/en/latest/serving.html) and [Media](https://django-static-bundle.readthedocs.io/en/latest/media.html).

Both build on [servestatic](https://github.com/Archmonger/ServeStatic), which compresses and serves the files.

## Quickstart

It needs Python 3.12+, Django 5.2+ and an ASGI server.

```shell
uv add django-static-bundle
uv add --group build "django-static-bundle[esbuild]"
```

Only `collectstatic` needs the `build` group. Production runs without esbuild.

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

Wrap the application in `asgi.py`:

```python
from django.core.asgi import get_asgi_application

from django_static_bundle.asgi import wrap

application = wrap(get_asgi_application())
```

Load only the entry in the template. In development, the browser loads its modules one by one:

```html+django
{% load static %}
<script type="module" src="{% static 'js/app.js' %}"></script>
```

[Getting started](https://django-static-bundle.readthedocs.io/en/latest/getting-started.html) explains each step with an example.

## Links

- Documentation: <https://django-static-bundle.readthedocs.io/>
- Source code and issues: <https://github.com/oliverandrich/django-static-bundle>
- [Changelog](https://django-static-bundle.readthedocs.io/en/latest/changelog.html)
- [Background and alternatives](https://django-static-bundle.readthedocs.io/en/latest/background.html)

## License

MIT
