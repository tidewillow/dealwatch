from unittest.mock import patch

from fastapi.testclient import TestClient

from dealwatch.web import create_app


def test_html_and_json_filters(config, post):
    app = create_app(config)
    with TestClient(app) as client:
        app.state.store.add_post(post, ["Gemini", "免费"])
        app.state.store.add_post({**post, "id": "other:1", "title": "Other offer", "source": "Other", "snippet": "", "published_at": None}, ["offer"])
        page = client.get("/")
        assert page.status_code == 200
        assert "2</strong> total matches" in page.text
        assert "Refresh now" in page.text
        assert 'method="post"' in page.text
        assert post["url"] in page.text
        assert "Unknown" in page.text
        result = client.get("/api/matches", params={"keyword": "gEMINI", "source": "Example Forum"})
        assert result.status_code == 200
        assert [row["id"] for row in result.json()] == [post["id"]]
        assert client.get("/api/matches", params={"source": "Missing"}).json() == []
        assert client.get("/api/matches?limit=0").status_code == 422
        filtered = client.get("/", params={"source": "Other"})
        assert "1 shown" in filtered.text
        assert "Other offer" in filtered.text
        assert post["title"] not in filtered.text


def test_page_escapes_untrusted_text(config, post):
    app = create_app(config)
    with TestClient(app) as client:
        app.state.store.add_post({**post, "title": '<script>alert("example")</script>', "url": "javascript:alert(1)"}, ["free"])
        page = client.get("/", params={"keyword": '\"><script>alert(1)</script>'})
        assert "<script>" not in page.text
        page = client.get("/")
        assert "&lt;script&gt;" in page.text
        assert 'href="javascript:' not in page.text


def test_refresh_polls_and_preserves_filters(config):
    with TestClient(create_app(config)) as client:
        with patch("dealwatch.web.watcher.run_once") as poll:
            response = client.post("/refresh?keyword=Gemini&source=Example", follow_redirects=False)
        poll.assert_called_once_with(config)
        assert response.status_code == 303
        assert response.headers["location"] == "/?keyword=Gemini&source=Example"
        assert client.get("/refresh").status_code == 405


def test_last_poll_time_shown(config):
    with TestClient(create_app(config)) as client:
        with patch("dealwatch.web.watcher.get_last_poll_time", return_value="2026-11-26T12:00:00+00:00"):
            assert "2026-11-26T12:00:00+00:00" in client.get("/").text


def test_filter_text_cannot_expand_template_markers(config, post):
    app = create_app(config)
    with TestClient(app) as client:
        app.state.store.add_post(post, ["Gemini"])
        page = client.get("/", params={"keyword": "__ROWS__"})
        assert 'value="__ROWS__"' in page.text
