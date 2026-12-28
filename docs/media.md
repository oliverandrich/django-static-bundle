# Media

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

## Limits

Know the limits before you turn it on:

- Every file is public to anyone who knows its URL. There is no permission check.
- Uploads share the origin of your site. A separate domain isolates them better.
- The files lie on a local disk, so several machines need shared storage.
