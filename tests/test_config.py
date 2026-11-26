from copy import deepcopy

import pytest
import yaml

from dealwatch.config import DEFAULT_CONFIG, load_config


def test_missing_config_defaults_and_warning(tmp_path, caplog):
    config = load_config(tmp_path / "missing.yaml")
    assert config == DEFAULT_CONFIG
    assert "built-in defaults" in caplog.text
    config["keywords"].append("new keyword")
    assert "new keyword" not in DEFAULT_CONFIG["keywords"]


def test_empty_config_uses_defaults(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("", encoding="utf-8")
    assert load_config(path) == DEFAULT_CONFIG


def test_yaml_defaults_environment_overrides_and_disabling(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    path.write_text("keywords: [免费]\npush:\n  bark_url: https://api.day.app/YOUR_KEY/\n  telegram_bot_token: YOUR_BOT_TOKEN\n", encoding="utf-8")
    monkeypatch.setenv("DEALWATCH_TELEGRAM_CHAT_ID", "EXAMPLE_CHAT_ID")
    config = load_config(path)
    assert config["keywords"] == ["免费"]
    assert config["poll_interval_seconds"] == 600
    assert config["push"] == {"bark_url": "", "telegram_bot_token": "", "telegram_chat_id": "EXAMPLE_CHAT_ID"}
    monkeypatch.setenv("DEALWATCH_BARK_URL", "https://push.example.invalid/PLACEHOLDER/")
    assert load_config(path)["push"]["bark_url"] == "https://push.example.invalid/PLACEHOLDER/"
    monkeypatch.setenv("DEALWATCH_BARK_URL", "")
    assert load_config(path)["push"]["bark_url"] == ""


@pytest.mark.parametrize(
    "change",
    [
        {"poll_interval_seconds": 0}, {"poll_interval_seconds": True}, {"poll_interval_seconds": 1.5},
        {"keywords": "free"}, {"keywords": [123]}, {"forums": {}}, {"forums": [{}]},
        {"forums": [{"name": "x", "type": "rss", "url": "file:///tmp/example.xml"}]},
        {"push": "invalid"}, {"database": ""},
    ],
)
def test_invalid_configuration_is_rejected(tmp_path, change):
    config = {**deepcopy(DEFAULT_CONFIG), **change}
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def test_example_configuration_matches_default_file():
    assert load_config("config.yaml") == load_config("config.example.yaml")
