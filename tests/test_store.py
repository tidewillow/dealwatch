from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from dealwatch.store import Store


def test_duplicate_ids_create_one_record(tmp_path, post):
    database = tmp_path / "matches.db"
    with Store(database) as store:
        assert store.add_post(post, ["Gemini", "free"]) is True
        assert store.add_post(post, ["Gemini", "free"]) is False
        assert store.count() == 1
        row = store.list_matches()[0]
        assert row["id"] == post["id"]
        assert row["keywords"] == "Gemini,free"
        assert datetime.fromisoformat(row["first_seen_at"]).utcoffset().total_seconds() == 0
    with Store(database) as store:
        assert store.count() == 1


def test_filters_order_limit_and_literal_text(post):
    with Store(":memory:") as store:
        store.add_post(post, ["Gemini"])
        second = {**post, "id": "example:102", "title": "免费 STRASSE 100%_ offer", "source": "Other"}
        store.add_post(second, ["免费"])
        assert [row["id"] for row in store.list_matches()] == [second["id"], post["id"]]
        assert len(store.list_matches(limit=1)) == 1
        assert store.list_matches(keyword="gEMINI", source="Example Forum")[0]["id"] == post["id"]
        assert store.list_matches(keyword="Straße")[0]["id"] == second["id"]
        assert store.list_matches(keyword="免费", source="Other")[0]["id"] == second["id"]
        assert len(store.list_matches(keyword="100%_")) == 1
        assert store.list_matches(source="Missing") == []
        assert store.list_matches(keyword="' OR 1=1 --") == []
        assert store.list_sources() == ["Example Forum", "Other"]


def test_atomic_dedup_across_connections(tmp_path, post):
    database = tmp_path / "concurrent.db"
    with Store(database):
        pass

    def insert(_):
        with Store(database) as store:
            return store.add_post(post, ["Gemini"])

    with ThreadPoolExecutor(max_workers=4) as executor:
        assert sum(executor.map(insert, range(8))) == 1
