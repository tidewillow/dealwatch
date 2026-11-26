"""Load YAML configuration and optional notification credentials."""

from copy import deepcopy
import logging
import os
from pathlib import Path
from urllib.parse import urlsplit

import yaml

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "forums": [
        {
            "name": "V2EX Hot",
            "type": "v2ex",
            "url": "https://www.v2ex.com/api/topics/hot.json",
        },
        {
            "name": "Linux Do Latest",
            "type": "linuxdo",
            "url": "https://linux.do/latest.json",
        },
    ],
    "keywords": ["Google AI", "Gemini", "free", "免费", "羊毛", "Pro", "Ultra"],
    "poll_interval_seconds": 600,
    "database": "dealwatch.db",
    "push": {"bark_url": "", "telegram_bot_token": "", "telegram_chat_id": ""},
}

PUSH_ENV = {
    "bark_url": "DEALWATCH_BARK_URL",
    "telegram_bot_token": "DEALWATCH_TELEGRAM_BOT_TOKEN",
    "telegram_chat_id": "DEALWATCH_TELEGRAM_CHAT_ID",
}


def load_config(path="config.yaml"):
    config = deepcopy(DEFAULT_CONFIG)
    config_path = Path(path)
    try:
        with config_path.open(encoding="utf-8") as handle:
            supplied = yaml.safe_load(handle) or {}
    except FileNotFoundError:
        logger.warning("Config file %s not found; using built-in defaults", config_path)
        supplied = {}
    if not isinstance(supplied, dict):
        raise ValueError("Configuration must be a YAML mapping")

    push = supplied.get("push") or {}
    if not isinstance(push, dict):
        raise ValueError("push must be a mapping")
    config.update(supplied)
    config["push"] = {**DEFAULT_CONFIG["push"], **push}
    for field, variable in PUSH_ENV.items():
        value = os.environ.get(variable, config["push"].get(field))
        value = str(value).strip() if value is not None else ""
        config["push"][field] = "" if "YOUR_" in value.upper() else value

    forums = config["forums"]
    if not isinstance(forums, list):
        raise ValueError("forums must be a list")
    for forum in forums:
        if not isinstance(forum, dict):
            raise ValueError("Each forum must be a mapping")
        for field in ("name", "type", "url"):
            if not isinstance(forum.get(field), str) or not forum[field].strip():
                raise ValueError(f"Each forum needs a nonempty {field}")
        if forum["type"] not in {"rss", "v2ex", "linuxdo"}:
            raise ValueError("Forum type must be rss, v2ex, or linuxdo")
        parsed = urlsplit(forum["url"])
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Forum URLs must use HTTP or HTTPS")

    keywords = config["keywords"]
    if not isinstance(keywords, list) or any(not isinstance(word, str) for word in keywords):
        raise ValueError("keywords must be a list of strings")
    config["keywords"] = [word.strip() for word in keywords if word.strip()]
    interval = config["poll_interval_seconds"]
    if isinstance(interval, bool) or not isinstance(interval, int) or interval <= 0:
        raise ValueError("poll_interval_seconds must be a positive integer")
    if not isinstance(config["database"], str) or not config["database"].strip():
        raise ValueError("database must be a nonempty path")
    return config
