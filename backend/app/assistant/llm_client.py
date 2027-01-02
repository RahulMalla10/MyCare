import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import SecretStr

from app.core.config import Settings


class AssistantUnavailable(RuntimeError):
    pass


class LocalLLMClient:
    def __init__(self, settings: Settings):
        self.base_url = settings.assistant_url
        self.context_size = settings.assistant_context_size
        self.max_output_tokens = settings.assistant_max_output_tokens
        self.api_key: SecretStr | None = settings.assistant_api_key

    def check_health(self) -> None:
        if self.api_key is None or not self.api_key.get_secret_value():
            raise AssistantUnavailable(
                "Local assistant is not configured. Set ASSISTANT_API_KEY and start llama-server."
            )
        request = Request(
            self.base_url + "/health",
            headers={"Authorization": f"Bearer {self.api_key.get_secret_value()}"},
        )
        try:
            with urlopen(request, timeout=3) as response:
                result = json.load(response)
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            raise AssistantUnavailable("The local assistant is unavailable.") from error
        if not isinstance(result, dict) or result.get("status") != "ok":
            raise AssistantUnavailable("The local assistant returned an invalid health response.")

    def _post(self, path: str, payload: dict, timeout: float) -> dict:
        if self.api_key is None or not self.api_key.get_secret_value():
            raise AssistantUnavailable(
                "Local assistant is not configured. Set ASSISTANT_API_KEY and start llama-server."
            )
        request = Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key.get_secret_value()}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                result = json.load(response)
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            raise AssistantUnavailable("The local assistant could not complete the request.") from error
        if not isinstance(result, dict):
            raise AssistantUnavailable("The local assistant returned an invalid response.")
        return result

    def count_tokens(self, prompt: str) -> int:
        response = self._post("/tokenize", {"content": prompt}, timeout=30)
        tokens = response.get("tokens")
        if not isinstance(tokens, list):
            raise AssistantUnavailable("The local assistant could not count prompt tokens.")
        return len(tokens)

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        response_format: dict[str, object] | None = None,
    ) -> str:
        payload: dict[str, object] = {
            "model": "mycare",
            "messages": messages,
            "temperature": 0,
            "seed": 42,
            "max_tokens": self.max_output_tokens,
            "stream": False,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        response = self._post("/v1/chat/completions", payload, timeout=180)
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices:
            raise AssistantUnavailable("The local assistant returned no answer.")
        first = choices[0]
        if not isinstance(first, dict):
            raise AssistantUnavailable("The local assistant returned an invalid answer.")
        message = first.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise AssistantUnavailable("The local assistant returned an invalid answer.")
        content = message["content"].strip()
        if not content:
            raise AssistantUnavailable("The local assistant returned an empty answer.")
        return content
