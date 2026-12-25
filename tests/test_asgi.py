import asyncio

import pytest
from asgiref.testing import ApplicationCommunicator
from django.core.exceptions import ImproperlyConfigured
from django.urls import clear_script_prefix
from servestatic.base import ServeStaticBase

from django_static_bundle.asgi import wrap

HASHED = "app.0123456789ab.js"


async def django(scope, receive, send):
    """Stands in for Django: every request servestatic passes on gets a 418."""

    await send({"type": "http.response.start", "status": 418, "headers": []})
    await send({"type": "http.response.body", "body": b""})


def get(application, path, headers=(), extensions=None):
    async def run():
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(name.encode(), value.encode()) for name, value in headers],
            "extensions": extensions or {},
        }

        communicator = ApplicationCommunicator(application, scope)
        await communicator.send_input({"type": "http.request", "body": b""})
        start = await communicator.receive_output()
        body = await communicator.receive_output()
        await communicator.wait()

        sent = {name.decode(): value.decode() for name, value in start["headers"]}
        return start["status"], sent, body

    return asyncio.run(run())


@pytest.fixture(autouse=True)
def files(settings, tmp_path):
    settings.DEBUG = False
    settings.STATIC_ROOT = tmp_path / "static"
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.MEDIA_URL = "/media/"

    settings.STATIC_ROOT.mkdir()
    settings.MEDIA_ROOT.mkdir()

    (settings.STATIC_ROOT / HASHED).write_text("script")
    (settings.STATIC_ROOT / f"{HASHED}.br").write_bytes(b"brotli")
    (settings.MEDIA_ROOT / "photo.jpg").write_bytes(b"jpeg")
    (tmp_path / "secret.txt").write_text("secret")

    yield

    clear_script_prefix()


def test_a_hashed_static_file_is_immutable():
    status, headers, _body = get(wrap(django), f"/static/{HASHED}")
    assert status == 200
    assert "immutable" in headers["cache-control"]


def test_an_unhashed_static_file_is_revalidated(settings):
    (settings.STATIC_ROOT / "app.js").write_text("script")
    _status, headers, _body = get(wrap(django), "/static/app.js")
    assert headers["cache-control"] == "max-age=0, public"


@pytest.mark.parametrize("name", [HASHED, "app.js"])
@pytest.mark.parametrize("immutable", [True, False])
def test_immutable_replaces_the_test_of_the_name(settings, name, immutable):
    settings.STATIC_URL = "/static/R_1.0/"
    (settings.STATIC_ROOT / "app.js").write_text("script")
    application = wrap(django, immutable=immutable)
    _status, headers, _body = get(application, f"/static/R_1.0/{name}")
    assert ("immutable" in headers["cache-control"]) is immutable


def test_a_browser_gets_brotli():
    accept = [("accept-encoding", "gzip, deflate, br, zstd")]
    _status, headers, _body = get(wrap(django), f"/static/{HASHED}", accept)
    assert headers["content-encoding"] == "br"
    assert headers["vary"] == "Accept-Encoding"


def test_the_server_sends_the_file_when_it_offers_pathsend():
    extensions = {"http.response.pathsend": {}}
    _status, _headers, body = get(wrap(django), f"/static/{HASHED}", extensions=extensions)
    assert body["type"] == "http.response.pathsend"


def test_an_unknown_static_file_reaches_django():
    assert get(wrap(django), "/static/missing.js")[0] == 418


def test_static_files_on_another_host_are_not_served(settings):
    settings.STATIC_URL = "https://static.example.com/"
    assert wrap(django) is django


def test_media_is_off_by_default():
    assert get(wrap(django), "/media/photo.jpg")[0] == 418


def test_an_upload_after_the_start_is_served_and_revalidated(settings):
    application = wrap(django, media=True)
    (settings.MEDIA_ROOT / "upload.jpg").write_bytes(b"jpeg")
    status, headers, _body = get(application, "/media/upload.jpg")
    assert status == 200

    # Without the header, a browser may reuse the file for a tenth of its age.
    assert headers["cache-control"] == "no-cache"

    match = [("if-none-match", headers["etag"])]
    assert get(application, "/media/upload.jpg", match)[0] == 304


def test_a_media_name_like_a_hashed_one_gets_no_long_cache(settings):
    (settings.MEDIA_ROOT / "report.0123456789ab.pdf").write_bytes(b"pdf")
    status, headers, _body = get(wrap(django, media=True), "/media/report.0123456789ab.pdf")
    assert status == 200
    assert headers["cache-control"] == "no-cache"


def test_media_max_age_lets_a_browser_reuse_the_file():
    application = wrap(django, media=True, media_max_age=3600)
    _status, headers, _body = get(application, "/media/photo.jpg")
    assert headers["cache-control"] == "max-age=3600"
    assert "etag" in headers


def test_an_upload_does_not_replace_another(settings):
    text = "text " * 100
    (settings.MEDIA_ROOT / "a.txt").write_text(text)
    (settings.MEDIA_ROOT / "a.txt.gz").write_bytes(b"other")
    application = wrap(django, media=True)

    _status, headers, body = get(application, "/media/a.txt", [("accept-encoding", "gzip")])
    assert "content-encoding" not in headers
    assert body["body"] == text.encode()

    status, _headers, body = get(application, "/media/a.txt.gz")
    assert status == 200
    assert body["body"] == b"other"


def test_a_text_upload_declares_no_charset(settings):
    (settings.MEDIA_ROOT / "list.txt").write_bytes("Größe".encode("cp1252"))
    _status, headers, _body = get(wrap(django, media=True), "/media/list.txt")
    assert headers["content-type"] == "text/plain"


def test_only_a_media_path_looks_up_a_file(monkeypatch):
    # The lookup runs in a thread; pages must not wait for one.
    paths = []
    monkeypatch.setattr(ServeStaticBase, "find_file", lambda _self, path: paths.append(path))
    application = wrap(django, media=True)

    get(application, "/page/")
    get(application, "/media/photo.jpg")

    assert paths == ["/media/photo.jpg"]


@pytest.mark.parametrize("path", ["/media/missing.jpg", "/media/folder"])
def test_an_unknown_media_file_reaches_django(settings, path):
    (settings.MEDIA_ROOT / "folder").mkdir()
    assert get(wrap(django, media=True), path)[0] == 418


def test_relative_urls_start_with_the_script_name(settings):
    settings.FORCE_SCRIPT_NAME = "/app"
    settings.STATIC_URL = "static/"
    settings.MEDIA_URL = "media/"
    application = wrap(django, media=True)
    assert settings.STATIC_URL == "/app/static/"
    assert get(application, f"/app/static/{HASHED}")[0] == 200
    assert get(application, "/app/media/photo.jpg")[0] == 200


def test_media_runs_no_script_and_other_origins_cannot_read_it():
    status, headers, _body = get(wrap(django, media=True), "/media/photo.jpg")
    assert status == 200
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["content-security-policy"] == "default-src 'none'; sandbox"
    assert "access-control-allow-origin" not in headers


def test_no_file_outside_media_root():
    application = wrap(django, media=True)
    assert get(application, "/media/photo.jpg")[0] == 200
    assert get(application, "/media/../secret.txt")[0] == 418


def test_media_on_another_host_is_not_served(settings):
    settings.MEDIA_URL = "https://media.example.com/"
    assert get(wrap(django, media=True), "/media/photo.jpg")[0] == 418


# Django's defaults are empty strings, which name the working directory and the URL "/".
@pytest.mark.parametrize("name", ["MEDIA_ROOT", "MEDIA_URL"])
@pytest.mark.parametrize("script_name", [None, "/app"])
def test_media_needs_a_root_and_a_url(settings, name, script_name):
    settings.FORCE_SCRIPT_NAME = script_name
    setattr(settings, name, "")
    with pytest.raises(ImproperlyConfigured, match=name):
        wrap(django, media=True)


def test_static_files_need_a_root(settings):
    settings.STATIC_ROOT = None
    with pytest.raises(ImproperlyConfigured, match="STATIC_ROOT"):
        wrap(django)


def test_debug_leaves_files_to_django(settings):
    settings.DEBUG = True
    assert wrap(django, media=True) is django
