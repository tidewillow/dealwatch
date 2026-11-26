from copy import deepcopy
from pathlib import Path

import pytest

from dealwatch import fetcher, push, watcher
from dealwatch.config import DEFAULT_CONFIG, PUSH_ENV


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Tests must mock all HTTP requests")

    monkeypatch.setattr(fetcher, "urlopen", blocked)
    monkeypatch.setattr(push, "urlopen", blocked)
    monkeypatch.setattr(watcher, "_last_poll_at", None)
    for variable in PUSH_ENV.values():
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture
def fixture_dir():
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def config(tmp_path):
    value = deepcopy(DEFAULT_CONFIG)
    value["database"] = str(tmp_path / "matches.db")
    return value


@pytest.fixture
def post():
    return {
        "id": "example:101",
        "title": "Gemini Pro free trial",
        "url": "https://forum.example.invalid/t/101",
        "source": "Example Forum",
        "snippet": "免费 Google AI offer",
        "published_at": "2026-11-25T09:00:00+00:00",
    }
