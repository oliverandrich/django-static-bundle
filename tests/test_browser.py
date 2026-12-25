"""One page in Chromium, as development and as production serve it.

Run with `mise run test-browser`, which installs daphne and granian.
"""

import os
import re
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

pytestmark = pytest.mark.browser

ROOT = Path(__file__).parents[1]
HOST = "127.0.0.1"


def free_port():
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


@contextmanager
def server(arguments, env, log):
    """Run `python -m <arguments>` on a free port and yield its URL."""

    port = free_port()
    command = [sys.executable, "-m", *(part.format(port=port) for part in arguments)]
    with log.open("wb") as output:
        process = subprocess.Popen(command, env=env, cwd=ROOT, stdout=output, stderr=output)

    try:
        deadline = time.monotonic() + 20
        while True:
            assert process.poll() is None, log.read_text()
            with socket.socket() as probe:
                if probe.connect_ex((HOST, port)) == 0:
                    break

            assert time.monotonic() < deadline, log.read_text()
            time.sleep(0.05)

        yield f"http://{HOST}:{port}"
    finally:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser.new_page()
        browser.close()


@pytest.fixture
def env(tmp_path):
    (tmp_path / "media").mkdir()
    (tmp_path / "media/note.txt").write_text("uploaded")
    return {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "tests.settings",
        "TEST_STATIC_ROOT": str(tmp_path / "static"),
        "TEST_MEDIA_ROOT": str(tmp_path / "media"),
    }


def scripts(page, url):
    """Open the page, check that its modules ran and return the paths of the scripts."""

    requested = []
    page.on("request", lambda request: requested.append(urlsplit(request.url).path))
    page.goto(url)
    expect(page.locator("#greeting")).to_have_text("Hello modules")
    return [path for path in requested if path.startswith("/static/")]


def test_development_loads_the_single_modules_under_daphne(page, env, tmp_path):
    log = tmp_path / "server.log"
    command = ["django", "runserver", "--noreload", f"{HOST}:{{port}}"]

    with server(command, env | {"TEST_DEBUG": "1"}, log) as url:
        assert scripts(page, url) == [
            "/static/js/app.js",
            "/static/js/greeting.mjs",
            "/static/js/name.mjs",
        ]

    assert "Starting ASGI/Daphne" in log.read_text()
    assert not (tmp_path / "static").exists()


def test_production_loads_one_bundle_under_granian(page, env, tmp_path):
    collect = [sys.executable, "-m", "django", "collectstatic", "--no-input"]
    subprocess.run(collect, env=env, cwd=ROOT, check=True)

    command = ["granian", "--interface", "asgi", "--host", HOST, "--port", "{port}"]
    command.append("tests.asgi:application")

    with server(command, env, tmp_path / "server.log") as url:
        (script,) = scripts(page, url)
        assert re.fullmatch(r"/static/js/app\.[0-9a-f]{12}\.js", script)

        response = page.request.get(f"{url}{script}")
        assert "immutable" in response.headers["cache-control"]

        upload = page.request.get(f"{url}/media/note.txt")
        assert upload.text() == "uploaded"
        assert "sandbox" in upload.headers["content-security-policy"]
