from unittest.mock import patch

import pytest
import yaml

from dealwatch.__main__ import main


def test_once_creates_database(tmp_path):
    database = tmp_path / "once.db"
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump({"forums": [], "database": str(database)}), encoding="utf-8")
    assert main(["--config", str(config_path), "--once"]) == 0
    assert database.exists()


def test_interval_runs_without_web_server():
    with patch("dealwatch.__main__.run_loop") as loop, patch("uvicorn.run") as serve:
        assert main(["--interval", "23"]) == 0
    assert loop.call_args.args[0]["poll_interval_seconds"] == 23
    serve.assert_not_called()


def test_ui_only_does_not_start_poller(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump({"forums": [], "database": str(tmp_path / "ui.db")}), encoding="utf-8")
    with patch("uvicorn.run") as serve, patch("dealwatch.__main__.Thread") as thread:
        assert main(["--ui-only", "--config", str(path)]) == 0
    serve.assert_called_once()
    thread.assert_not_called()
    serve.call_args.args[0].state.store.close()


def test_default_mode_starts_poller_and_foreground_server(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump({"forums": [], "database": str(tmp_path / "combined.db")}), encoding="utf-8")
    with patch("uvicorn.run") as serve, patch("dealwatch.__main__.Thread") as thread:
        assert main(["--config", str(path)]) == 0
    thread.assert_called_once()
    assert thread.call_args.kwargs["daemon"] is True
    thread.return_value.start.assert_called_once()
    thread.return_value.join.assert_called_once_with(timeout=1)
    assert thread.call_args.kwargs["args"][1].is_set()
    serve.assert_called_once()
    assert serve.call_args.kwargs["log_config"] is None
    serve.call_args.args[0].state.store.close()


@pytest.mark.parametrize("arguments", [["--interval", "0"], ["--interval", "-1"], ["--once", "--ui-only"], ["--port", "70000"]])
def test_invalid_cli_arguments(arguments):
    with pytest.raises(SystemExit) as result:
        main(arguments)
    assert result.value.code == 2
