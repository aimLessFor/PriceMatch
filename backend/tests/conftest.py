import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings")
os.environ.setdefault("DATABASE_URL", "sqlite://")
import django

django.setup()
import pytest
from django.conf import settings
from app.api import search
from asgiref.sync import async_to_sync


@pytest.fixture(autouse=True)
def sync_jobs(monkeypatch):
    monkeypatch.setattr(
        settings, "ALLOWED_HOSTS", ["testserver", "localhost", "127.0.0.1"]
    )
    monkeypatch.setattr(search, "submit", lambda f, *args: async_to_sync(f)(*args))
