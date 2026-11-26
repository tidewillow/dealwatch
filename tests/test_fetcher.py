import json
from unittest.mock import MagicMock, patch
from urllib.error import URLError

import pytest

from dealwatch import fetcher


@pytest.mark.parametrize(
    ("kind", "fixture", "url", "expected_title"),
    [
        ("rss", "rss.xml", "https://forum.example.invalid/feed.xml", "Gemini Pro 免费 trial"),
        ("v2ex", "v2ex.json", "https://www.v2ex.com/api/topics/hot.json", "Google AI Gemini Pro free trial"),
        ("linuxdo", "linuxdo.json", "https://linux.do/latest.json", "Gemini Ultra 免费体验"),
    ],
)
def test_feed_fetchers_normalize_fixture(kind, fixture, url, expected_title, fixture_dir):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status = 200
    response.read.return_value = (fixture_dir / fixture).read_bytes()
    forum = {"name": "Example", "type": kind, "url": url}
    with patch("dealwatch.fetcher.urlopen", return_value=response) as mocked:
        posts = fetcher.fetch_source(forum)
    assert len(posts) == 2
    assert posts[0]["title"] == expected_title
    assert posts[0]["source"] == "Example"
    assert isinstance(posts[0]["id"], str)
    assert posts[0]["published_at"].endswith("+00:00")
    assert "<p>" not in posts[0]["snippet"]
    assert set(posts[0]) == {"id", "title", "url", "source", "snippet", "published_at"}
    request = mocked.call_args.args[0]
    assert request.get_header("User-agent").startswith("Mozilla/5.0")
    assert mocked.call_args.kwargs["timeout"] == 10
    assert posts[1]["url"].startswith("https://")


def test_rss_missing_date_and_atom_namespace(fixture_dir):
    forum = {"name": "RSS", "url": "https://forum.example.invalid/feed"}
    assert fetcher.parse_rss((fixture_dir / "rss.xml").read_bytes(), forum)[1]["published_at"] is None
    atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <id>example:atom:1</id><title>Free example</title>
        <link rel="self" href="/feed/1"/><link href="/t/1"/>
        <summary>Offer details</summary><updated>2026-11-25T09:00:00Z</updated>
        </entry></feed>'''
    post = fetcher.parse_rss(atom, forum)[0]
    assert post["url"] == "https://forum.example.invalid/t/1"
    assert post["published_at"] == "2026-11-25T09:00:00+00:00"


def test_rss_ids_do_not_collide_across_sites(fixture_dir):
    payload = (fixture_dir / "rss.xml").read_bytes()
    first = {"name": "First", "url": "https://first.example.invalid/feed"}
    second = {"name": "Second", "url": "https://second.example.invalid/feed"}
    assert fetcher.parse_rss(payload, first)[0]["id"] != fetcher.parse_rss(payload, second)[0]["id"]
    assert fetcher.parse_rss(payload, first) == fetcher.parse_rss(payload, first)


def test_linuxdo_category_and_top_endpoint(fixture_dir):
    forum = {
        "name": "Linux Do Welfare", "type": "linuxdo", "url": "https://linux.do/top.json?period=weekly",
        "category_id": 7, "category_slug": "welfare",
    }
    response = MagicMock()
    response.__enter__.return_value = response
    response.status = 200
    response.read.return_value = (fixture_dir / "linuxdo.json").read_bytes()
    with patch("dealwatch.fetcher.urlopen", return_value=response) as mocked:
        posts = fetcher.fetch_linuxdo(forum)
    assert len(posts) == 1
    assert posts[0]["url"] == "https://linux.do/t/gemini-ultra-example/201"
    assert mocked.call_args.args[0].full_url == "https://linux.do/c/welfare/7/l/top.json?period=weekly"


@pytest.mark.parametrize("status", [302, 403, 429, 500])
@pytest.mark.parametrize("kind", ["rss", "v2ex", "linuxdo"])
def test_non_200_returns_empty(kind, status, caplog):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status = status
    with patch("dealwatch.fetcher.urlopen", return_value=response):
        assert fetcher.fetch_source({"name": "Blocked", "type": kind, "url": "https://forum.example.invalid/feed"}) == []
    assert "WARNING" in caplog.text


@pytest.mark.parametrize("kind", ["rss", "v2ex", "linuxdo"])
@pytest.mark.parametrize("payload", [b"<html>Login required</html>", b"invalid", b'{"errors":["login required"]}', b"null"])
def test_bad_or_login_payload_returns_empty(kind, payload):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status = 200
    response.read.return_value = payload
    with patch("dealwatch.fetcher.urlopen", return_value=response):
        assert fetcher.fetch_source({"name": "Bad payload", "type": kind, "url": "https://forum.example.invalid/feed"}) == []


@pytest.mark.parametrize("kind", ["rss", "v2ex", "linuxdo"])
def test_network_failure_returns_empty(kind):
    with patch("dealwatch.fetcher.urlopen", side_effect=URLError("network unavailable")):
        assert fetcher.fetch_source({"name": "Offline", "type": kind, "url": "https://forum.example.invalid/feed"}) == []


def test_malformed_items_are_skipped():
    forum = {"name": "Example", "url": "https://forum.example.invalid/latest.json"}
    assert fetcher.parse_v2ex(json.dumps([None, {}, {"id": 1, "title": "Example", "url": "javascript:alert(1)"}]), forum) == []
    assert fetcher.parse_linuxdo('{"topic_list":{"topics":[null,{},1]}}', forum) == []
    assert fetcher.fetch_source({"type": "unknown"}) == []
