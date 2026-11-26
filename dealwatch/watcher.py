"""Polling orchestration shared by the CLI and web refresh button."""

from datetime import datetime, timezone
import logging
from threading import Event, Lock

from . import fetcher, push
from .matcher import match_keywords
from .store import Store

logger = logging.getLogger(__name__)
_poll_lock = Lock()
_last_poll_at = None


def get_last_poll_time():
    return _last_poll_at


def run_once(config):
    global _last_poll_at
    with _poll_lock:
        fetched = 0
        matched = 0
        inserted = 0
        push_config = config.get("push") or {}
        bark_url = push_config.get("bark_url", "")
        telegram_url = push.telegram_url(
            push_config.get("telegram_bot_token"), push_config.get("telegram_chat_id")
        )
        with Store(config.get("database", "dealwatch.db")) as store:
            for forum in config.get("forums", []):
                try:
                    posts = fetcher.fetch_source(forum)
                except Exception as error:
                    logger.warning("Source poll failed (%s); continuing", type(error).__name__)
                    continue
                fetched += len(posts)
                for post in posts:
                    keywords = match_keywords(post, config.get("keywords", []))
                    if not keywords:
                        continue
                    matched += 1
                    if not store.add_post(post, keywords):
                        continue
                    inserted += 1
                    body = f"{post['source']} | {', '.join(keywords)}\n{post.get('snippet') or ''}\n{post['url']}"
                    if bark_url:
                        push.notify_bark(post["title"], body, bark_url)
                    if telegram_url:
                        push.notify_telegram(post["title"], body, telegram_url)
        _last_poll_at = datetime.now(timezone.utc).isoformat()
        result = {"fetched": fetched, "matched": matched, "new": inserted, "last_poll_at": _last_poll_at}
        logger.info("Poll complete: %d fetched, %d matching, %d new", fetched, matched, inserted)
        return result


def run_loop(config, stop_event=None):
    stop_event = stop_event if stop_event is not None else Event()
    interval = config.get("poll_interval_seconds", 600)
    while not stop_event.is_set():
        try:
            run_once(config)
        except Exception as error:
            logger.warning("Poll failed (%s); retrying next interval", type(error).__name__)
        stop_event.wait(interval)
