import os

from django.core.asgi import get_asgi_application

from django_static_bundle.asgi import wrap

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings")

application = wrap(get_asgi_application(), media=True)
