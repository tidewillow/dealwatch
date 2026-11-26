"""Optional, best-effort push delivery without logging credentials."""

import json
import logging
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


def telegram_url(token, chat_id):
    if not token or not chat_id or "YOUR_" in (str(token) + str(chat_id)).upper():
        return ""
    return f"https://api.telegram.org/bot{quote(str(token), safe=':')}/sendMessage?{urlencode({'chat_id': chat_id})}"


def _send(service, url, payload):
    if not url or "YOUR_" in url.upper():
        return
    try:
        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "dealwatch/0.1"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            if response.status != 200:
                raise ValueError("Push returned non-200 status")
            result = json.loads(response.read())
        if not isinstance(result, dict):
            raise ValueError("Push returned an invalid payload")
        if result.get("ok") is False or result.get("code", 200) != 200:
            raise ValueError("Push service rejected notification")
    except Exception as error:
        logger.warning("%s notification failed (%s)", service, type(error).__name__)


def notify_bark(title, body, url):
    _send("Bark", url, {"title": title, "body": body})


def notify_telegram(title, body, url):
    _send("Telegram", url, {"text": f"{title}\n{body}"[:4096]})
