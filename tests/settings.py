import os
from pathlib import Path

SITE = Path(__file__).parent / "site"

SECRET_KEY = "tests"
DEBUG = os.environ.get("TEST_DEBUG") == "1"
ALLOWED_HOSTS = ["127.0.0.1", "testserver"]
ROOT_URLCONF = "tests.urls"
ASGI_APPLICATION = "tests.asgi.application"
INSTALLED_APPS = ["django.contrib.staticfiles"]
if DEBUG:
    # Daphne replaces runserver with an ASGI server, as in the projects that use this package.
    INSTALLED_APPS.insert(0, "daphne")
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [SITE / "templates"],
    }
]
STATIC_URL = "/static/"
STATIC_ROOT = os.environ.get("TEST_STATIC_ROOT")
MEDIA_URL = "/media/"
MEDIA_ROOT = os.environ.get("TEST_MEDIA_ROOT", "")
STATICFILES_DIRS = [SITE / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django_static_bundle.storage.HashedStaticFilesStorage",
        "OPTIONS": {"bundle": ["js/app.js"]},
    },
}
SERVESTATIC_KEEP_ONLY_HASHED_FILES = True
USE_TZ = True
