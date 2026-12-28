# Getting started

## Installation

It needs Python 3.12+, Django 5.2+ and an ASGI server.

```shell
uv add django-static-bundle
uv add --group build "django-static-bundle[esbuild]"
```

Only `collectstatic` needs the `build` group. Production runs without esbuild.

## The JavaScript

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

[Writing the JavaScript](javascript.md) lists what the browser must understand.

## The settings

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

`INSTALLED_APPS` stays as it is. [Storage](storage.md) describes the other options.

## The application

Wrap the application in `asgi.py`:

```python
from django.core.asgi import get_asgi_application

from django_static_bundle.asgi import wrap

application = wrap(get_asgi_application())
```

[Serving files](serving.md) describes its arguments and the caching.

## The template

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

## When it acts

| Phase | `wrap()` | Storage |
|---|---|---|
| Development, `DEBUG=True` | returns the application unchanged | `{% static %}` returns unhashed names; the browser loads each module |
| `collectstatic` | not involved | bundles, hashes and compresses |
| Production, `DEBUG=False` | serves `STATIC_ROOT` and, on request, `MEDIA_ROOT` | reads the manifest; esbuild is not needed |
