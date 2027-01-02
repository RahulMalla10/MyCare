import logging
import shutil
import subprocess
import time
from urllib.parse import urlparse

from app.assistant.llm_client import AssistantUnavailable, LocalLLMClient
from app.core.config import ROOT, Settings

logger = logging.getLogger(__name__)


class LocalAssistantServer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.process: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        if not self.settings.assistant_auto_start:
            logger.warning("Local assistant autostart is disabled by ASSISTANT_AUTO_START.")
            return

        client = LocalLLMClient(self.settings)
        try:
            client.check_health()
            logger.info("Reusing the already-running local assistant server.")
            return
        except AssistantUnavailable:
            pass

        if self.settings.assistant_api_key is None:
            raise RuntimeError(
                "Set ASSISTANT_API_KEY in .env before starting the local assistant."
            )
        model_path = self.settings.assistant_model_path
        if not model_path.is_absolute():
            model_path = ROOT / model_path
        if not model_path.is_file():
            raise RuntimeError(f"Local assistant model file was not found: {model_path}")
        logger.info("Starting local assistant server with model %s.", model_path)
        executable = shutil.which(self.settings.assistant_server_executable)
        if executable is None:
            raise RuntimeError(
                f"Local assistant executable was not found: "
                f"{self.settings.assistant_server_executable}"
            )

        parsed_url = urlparse(self.settings.assistant_url)
        port = parsed_url.port or (443 if parsed_url.scheme == "https" else 80)
        command = [
            executable,
            "--model",
            str(model_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--ctx-size",
            str(self.settings.assistant_context_size),
            "--reasoning",
            "off",
            "--api-key",
            self.settings.assistant_api_key.get_secret_value(),
        ]
        try:
            self.process = subprocess.Popen(command, start_new_session=True)
        except OSError as error:
            raise RuntimeError("The local assistant server could not be started.") from error

        deadline = time.monotonic() + 60
        last_error: AssistantUnavailable | None = None
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                self.stop()
                raise RuntimeError(
                    "The local assistant server exited before becoming ready. "
                    "Check the llama-server output above."
                )
            try:
                client.check_health()
                logger.info("Local assistant server is ready.")
                return
            except AssistantUnavailable as error:
                last_error = error
            time.sleep(0.5)

        self.stop()
        raise RuntimeError("The local assistant server did not become ready within 60 seconds.") from last_error

    def stop(self) -> None:
        process = self.process
        self.process = None
        if process is None or process.poll() is not None:
            return
        logger.info("Stopping the local assistant server started by this backend.")
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
