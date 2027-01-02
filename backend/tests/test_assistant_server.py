import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.assistant import server as assistant_server
from app.assistant.llm_client import AssistantUnavailable
from app.core.config import Settings
from app import main


class FakeProcess:
    def __init__(self):
        self.terminated = False

    def poll(self):
        return 0 if self.terminated else None

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0


def assistant_settings(model_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        assistant_api_key=SecretStr("local-test-key"),
        assistant_model_path=model_path,
    )


def test_starts_and_stops_only_the_server_it_started(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger=assistant_server.__name__)
    model_path = tmp_path / "local-model.gguf"
    model_path.touch()
    settings = assistant_settings(model_path)
    process = FakeProcess()
    health_checks = iter((AssistantUnavailable("not ready"), None))
    commands = []

    def check_health(_client):
        result = next(health_checks)
        if isinstance(result, AssistantUnavailable):
            raise result

    monkeypatch.setattr(assistant_server.shutil, "which", lambda _command: "/usr/bin/llama-server")
    monkeypatch.setattr(
        assistant_server.subprocess,
        "Popen",
        lambda command, **_kwargs: commands.append(command) or process,
    )
    monkeypatch.setattr(
        assistant_server.LocalLLMClient,
        "check_health",
        check_health,
    )
    monkeypatch.setattr(assistant_server.time, "sleep", lambda _seconds: None)

    manager = assistant_server.LocalAssistantServer(settings)
    manager.start()

    assert "Local assistant server is ready." in caplog.text
    assert commands[0][commands[0].index("--model") + 1] == str(model_path)
    assert commands[0][commands[0].index("--host") + 1] == "127.0.0.1"
    manager.stop()
    assert process.terminated


def test_logs_when_local_assistant_autostart_is_disabled(tmp_path, caplog):
    settings = assistant_settings(tmp_path / "unused.gguf").model_copy(
        update={"assistant_auto_start": False},
    )

    assistant_server.LocalAssistantServer(settings).start()

    assert "autostart is disabled by ASSISTANT_AUTO_START" in caplog.text


def test_leaves_an_already_running_server_alone(monkeypatch, tmp_path):
    monkeypatch.setattr(
        assistant_server.LocalLLMClient,
        "check_health",
        lambda _client: None,
    )
    monkeypatch.setattr(
        assistant_server.subprocess,
        "Popen",
        lambda *_args, **_kwargs: pytest.fail("Should not start a second server"),
    )

    manager = assistant_server.LocalAssistantServer(assistant_settings(tmp_path / "unused.gguf"))
    manager.start()
    manager.stop()
    assert manager.process is None


def test_reports_missing_model_instead_of_silently_skipping_ai(tmp_path, monkeypatch):
    def unavailable(_client):
        raise AssistantUnavailable("not running")

    monkeypatch.setattr(
        assistant_server.LocalLLMClient,
        "check_health",
        unavailable,
    )
    manager = assistant_server.LocalAssistantServer(assistant_settings(tmp_path / "missing.gguf"))

    with pytest.raises(RuntimeError, match="model file was not found"):
        manager.start()


def test_fastapi_lifespan_starts_and_stops_the_managed_server(tmp_path, monkeypatch):
    events = []

    class ManagedServer:
        def __init__(self, _settings):
            pass

        def start(self):
            events.append("start")

        def stop(self):
            events.append("stop")

    monkeypatch.setattr(main, "LocalAssistantServer", ManagedServer)
    main.app.state.settings = assistant_settings(tmp_path / "unused.gguf")
    try:
        with TestClient(main.app):
            assert events == ["start"]
    finally:
        del main.app.state.settings

    assert events == ["start", "stop"]
