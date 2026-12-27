"""Static files and media outside DEBUG, served by servestatic in front of Django."""

from typing import Any
from urllib.parse import urlsplit
from wsgiref.headers import Headers

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.urls import get_script_prefix, set_script_prefix
from servestatic import ServeStaticASGI
from servestatic.responders import StaticFile


class _MediaASGI(ServeStaticASGI):
    """Serves uploads, which change at runtime and come from users."""

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        # servestatic looks up every path in a thread, before it compares the prefix.
        _root, prefix = self.directories[0]
        if scope["type"] == "http" and scope["path"].startswith(prefix):
            await super().__call__(scope, receive, send)
        else:
            await self.application(scope, receive, send)

    @staticmethod
    def is_compressed_variant(path: str, stat_cache: Any = None) -> bool:  # noqa: ARG004
        # Next to a.txt, a.txt.gz is another upload and not a compressed copy.
        return False

    def get_static_file(
        self,
        path: str,
        url: str,  # noqa: ARG002
        stat_cache: Any = None,  # noqa: ARG002
        # servestatic 4.5.2 limits compressed variants to this directory; media has none.
        root: Any = None,  # noqa: ARG002
    ) -> StaticFile:
        headers = Headers()
        # Uploads arrive in any encoding, so the type names no charset.
        headers["Content-Type"] = self.media_types.get_type(path)

        # Media names carry no hash. no-cache lets browsers store the file, but they send the ETag
        # before each reuse.
        headers["Cache-Control"] = f"max-age={self.max_age}" if self.max_age else "no-cache"

        # Media skips Django's middleware and its Content-Security-Policy. An SVG or HTML upload
        # could otherwise run script on the site's origin.
        headers["X-Content-Type-Options"] = "nosniff"
        headers["Content-Security-Policy"] = "default-src 'none'; sandbox"

        return StaticFile(path, headers.items())


def _require(setting: str, empty: tuple[Any, ...]) -> None:
    if getattr(settings, setting) in empty:
        raise ImproperlyConfigured(f"django_static_bundle.asgi.wrap() needs the setting {setting}.")


def wrap(
    application: Any,
    *,
    media: bool = False,
    media_max_age: int = 0,
    immutable: bool | None = None,
) -> Any:
    """Serve STATIC_ROOT, and with `media` MEDIA_ROOT, in front of `application`.

    Browsers keep a static file for good if its name carries a content hash, and revalidate every
    other. `immutable` replaces that test for a STATIC_URL that changes with every release.

    Browsers revalidate a media file before each reuse, or after `media_max_age` seconds.

    A URL setting with a host, such as an S3 bucket, turns its part off. In DEBUG, `wrap()`
    returns `application` unchanged, so runserver and the URLconf serve the files.
    """

    if settings.DEBUG:
        return application

    if settings.FORCE_SCRIPT_NAME:
        # Django caches a relative STATIC_URL with the prefix of the first access, which is here.
        set_script_prefix(settings.FORCE_SCRIPT_NAME)

    if media and not urlsplit(settings.MEDIA_URL).netloc:
        # Django's defaults are empty: they would serve the working directory at the site's root.
        # Django reads an empty MEDIA_URL as the script prefix.
        _require("MEDIA_ROOT", (None, ""))
        _require("MEDIA_URL", (None, "/", get_script_prefix()))

        # Uploads arrive while the process runs, so autorefresh looks the file up per request.
        application = _MediaASGI(
            application,
            root=settings.MEDIA_ROOT,
            prefix=settings.MEDIA_URL,
            autorefresh=True,
            max_age=media_max_age,
        )

    if not urlsplit(settings.STATIC_URL).netloc:
        _require("STATIC_ROOT", (None, ""))
        application = ServeStaticASGI(
            application,
            root=settings.STATIC_ROOT,
            prefix=settings.STATIC_URL,
            max_age=0,
            # None leaves servestatic's test for 12 hex digits before the extension.
            immutable_file_test=None if immutable is None else lambda _path, _url: immutable,
        )

    return application
