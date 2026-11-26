from threading import Event
from unittest.mock import patch

from dealwatch.store import Store
from dealwatch import watcher


def test_run_once_stores_only_matches_and_notifies_once(config, post):
    config["forums"] = [{"name": "Example Forum", "type": "v2ex", "url": "https://forum.example.invalid/feed"}]
    config["push"] = {
        "bark_url": "https://push.example.invalid/PLACEHOLDER/",
        "telegram_bot_token": "EXAMPLE_BOT_TOKEN",
        "telegram_chat_id": "EXAMPLE_CHAT_ID",
    }
    other = {**post, "id": "example:102", "title": "Keyboard discussion", "snippet": "Switch preferences"}
    with patch("dealwatch.fetcher.fetch_v2ex", return_value=[post, other]) as fetch:
        with patch("dealwatch.push.notify_bark") as bark, patch("dealwatch.push.notify_telegram") as telegram:
            first = watcher.run_once(config)
            second = watcher.run_once(config)
    assert fetch.call_count == 2
    assert (first["fetched"], first["matched"], first["new"]) == (2, 1, 1)
    assert second["new"] == 0
    bark.assert_called_once()
    telegram.assert_called_once()
    assert bark.call_args.args[0] == post["title"]
    assert post["url"] in bark.call_args.args[1]
    assert "chat_id=EXAMPLE_CHAT_ID" in telegram.call_args.args[2]
    assert watcher.get_last_poll_time() == second["last_poll_at"]
    with Store(config["database"]) as store:
        assert store.count() == 1


def test_push_disabled_and_failed_source_does_not_stop_other_sources(config, post):
    with patch("dealwatch.fetcher.fetch_source", side_effect=[RuntimeError("unavailable"), [post]]):
        with patch("dealwatch.push.notify_bark") as bark, patch("dealwatch.push.notify_telegram") as telegram:
            result = watcher.run_once(config)
    assert result["new"] == 1
    bark.assert_not_called()
    telegram.assert_not_called()


def test_run_loop_waits_and_can_stop(config):
    stop = Event()
    config["poll_interval_seconds"] = 5
    with patch("dealwatch.watcher.run_once") as poll, patch.object(stop, "wait", side_effect=lambda interval: stop.set()) as wait:
        watcher.run_loop(config, stop)
    poll.assert_called_once_with(config)
    wait.assert_called_once_with(5)


def test_run_loop_recovers_after_error(config):
    stop = Event()
    with patch("dealwatch.watcher.run_once", side_effect=RuntimeError("temporary")) as poll:
        with patch.object(stop, "wait", side_effect=lambda interval: stop.set()):
            watcher.run_loop(config, stop)
    poll.assert_called_once()
