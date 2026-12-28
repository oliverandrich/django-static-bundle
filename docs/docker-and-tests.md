# Docker and tests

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
