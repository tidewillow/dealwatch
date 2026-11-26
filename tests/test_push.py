import json
from unittest.mock import MagicMock, patch
from urllib.error import URLError

import pytest

from dealwatch import push


@pytest.mark.parametrize("notify", [push.notify_bark, push.notify_telegram])
def test_push_sends_json_and_contains_unicode(notify):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status = 200
    response.read.return_value = b'{"ok":true,"code":200}'
    with patch("dealwatch.push.urlopen", return_value=response) as mocked:
        notify("免费 Gemini", "Example body", "https://push.example.invalid/PLACEHOLDER/")
    request = mocked.call_args.args[0]
    assert request.method == "POST"
    assert "免费" in str(json.loads(request.data))
    assert mocked.call_args.kwargs["timeout"] == 10


@pytest.mark.parametrize("notify", [push.notify_bark, push.notify_telegram])
def test_push_failure_is_logged_without_credentials(notify, caplog):
    with patch("dealwatch.push.urlopen", side_effect=URLError("EXAMPLE_TOKEN must not appear in logs")):
        notify("Example", "Example", "https://push.example.invalid/EXAMPLE_TOKEN/")
    assert "notification failed" in caplog.text
    assert "EXAMPLE_TOKEN" not in caplog.text


@pytest.mark.parametrize("payload", [b'{"ok":false}', b'{"code":400}', b"not JSON"])
def test_service_errors_do_not_raise(payload, caplog):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status = 200
    response.read.return_value = payload
    with patch("dealwatch.push.urlopen", return_value=response):
        push.notify_bark("Example", "Example", "https://push.example.invalid/PLACEHOLDER/")
    assert "notification failed" in caplog.text


def test_empty_and_placeholder_push_are_disabled():
    with patch("dealwatch.push.urlopen") as mocked:
        push.notify_bark("Example", "Example", "")
        push.notify_bark("Example", "Example", "https://api.day.app/YOUR_KEY/")
        push.notify_telegram("Example", "Example", "")
    mocked.assert_not_called()
    assert push.telegram_url("YOUR_BOT_TOKEN", "YOUR_CHAT_ID") == ""
    assert push.telegram_url("", "EXAMPLE_CHAT_ID") == ""
