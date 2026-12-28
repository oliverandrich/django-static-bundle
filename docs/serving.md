# Serving files

`wrap()` serves static files, and on request media, without a separate file server.

## Arguments of `wrap()`

Pass them in `asgi.py`:

```python
application = wrap(get_asgi_application(), media=True, media_max_age=3600)
```

| Argument | Default | Meaning |
|---|---|---|
| `media` | `False` | Also serves `MEDIA_ROOT` at `MEDIA_URL`. See [Media](media.md). |
| `media_max_age` | `0` | The seconds a browser reuses a media file without asking. With `0`, it asks before each reuse. |
| `immutable` | `None` | Whether browsers keep every static file for good. With `None`, the content hash in the name decides. See [Caching](#caching). |

A `STATIC_URL` or `MEDIA_URL` with a host, such as an S3 bucket, turns that part off.

## Caching

- A name with a content hash, as `collectstatic` writes it, is `immutable`: browsers never ask for it again.
- Any other static file is sent with `max-age=0`, so browsers revalidate it.
- If `STATIC_URL` changes with every release, such as `/static/1.4/`, pass `wrap(application, immutable=True)`.
  This keeps every static file for good, hashed or not. `immutable=False` revalidates every file.

## Below a path prefix

Below a path prefix, set `FORCE_SCRIPT_NAME` or start `STATIC_URL` and `MEDIA_URL` with the prefix.
The server must pass on the full path.
