"""Configurable LLM providers with fallback. Keys come only from the environment."""
import json
import logging
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)


class LLMUnavailable(RuntimeError):
    """No configured provider could answer."""


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, prompt: str, json_mode: bool, max_tokens: int) -> str: ...


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, client: httpx.Client) -> None:
        self._key, self.model, self._client = api_key, model, client

    def complete(self, system: str, prompt: str, json_mode: bool, max_tokens: int) -> str:
        config: dict = {"temperature": 0.2, "maxOutputTokens": max_tokens}
        if json_mode:
            config["responseMimeType"] = "application/json"
        response = self._client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self._key},  # header, so the key never appears in a URL
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": config,
            },
        )
        response.raise_for_status()
        parts = response.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))


class OpenAICompatibleProvider:
    """Groq, OpenRouter and Ollama all expose the chat completions API."""

    def __init__(self, name: str, base_url: str, api_key: str, model: str, client: httpx.Client) -> None:
        self.name, self.model = name, model
        self._url, self._key, self._client = base_url.rstrip("/") + "/chat/completions", api_key, client

    def complete(self, system: str, prompt: str, json_mode: bool, max_tokens: int) -> str:
        body: dict = {
            "model": self.model,
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        }
        # Not every free model supports a JSON response format, so only ask Groq for it;
        # the others are instructed in the prompt and the reply is parsed tolerantly.
        if json_mode and self.name == "groq":
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        response = self._client.post(self._url, headers=headers, json=body)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"] or ""


def build_providers(settings: Settings, client: httpx.Client) -> list[Provider]:
    available: dict[str, Provider] = {}
    if key := settings.gemini_api_key.get_secret_value().strip():
        available["gemini"] = GeminiProvider(key, settings.gemini_model, client)
    if key := settings.groq_api_key.get_secret_value().strip():
        available["groq"] = OpenAICompatibleProvider(
            "groq", "https://api.groq.com/openai/v1", key, settings.groq_model, client
        )
    if key := settings.openrouter_api_key.get_secret_value().strip():
        available["openrouter"] = OpenAICompatibleProvider(
            "openrouter", "https://openrouter.ai/api/v1", key, settings.openrouter_model, client
        )
    if settings.ollama_model.strip():
        available["ollama"] = OpenAICompatibleProvider(
            "ollama", settings.ollama_base_url, "", settings.ollama_model.strip(), client
        )
    order = [name.strip() for name in settings.llm_provider_order.split(",")]
    return [available[name] for name in order if name in available]


class LLMRouter:
    def __init__(self, providers: list[Provider], total_seconds: float | None = None) -> None:
        self.providers = providers
        self.total_seconds = total_seconds

    @property
    def configured(self) -> bool:
        return bool(self.providers)

    def describe(self) -> list[dict[str, str]]:
        return [{"provider": p.name, "model": p.model} for p in self.providers]

    def complete(self, system: str, prompt: str, json_mode: bool = False, max_tokens: int = 4096) -> LLMResult:
        if not self.providers:
            raise LLMUnavailable("No AI provider is configured. Add an API key to the .env file.")
        failures = []
        started = time.monotonic()
        for provider in self.providers:
            if self.total_seconds and failures and time.monotonic() - started > self.total_seconds:
                failures.append("time limit reached")
                break
            try:
                text = provider.complete(system, prompt, json_mode, max_tokens)
                if text.strip():
                    return LLMResult(text.strip(), provider.name, provider.model)
                failures.append(f"{provider.name}: empty reply")
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                reason = "rate limit reached" if code == 429 else "key rejected" if code in (401, 403) else f"HTTP {code}"
                failures.append(f"{provider.name}: {reason}")
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
                failures.append(f"{provider.name}: {type(exc).__name__}")
            log.warning("LLM provider failed - %s", failures[-1])
        raise LLMUnavailable("The AI service could not answer (" + "; ".join(failures) + ").")

    def complete_json(self, system: str, prompt: str, max_tokens: int = 4096) -> tuple[dict, LLMResult]:
        result = self.complete(system, prompt, json_mode=True, max_tokens=max_tokens)
        data = parse_json_object(result.text)
        if data is None:
            raise LLMUnavailable("The AI service returned a reply that could not be read.")
        return data, result


def parse_json_object(text: str) -> dict | None:
    """Accept a JSON object, optionally wrapped in a code fence or surrounding prose."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    candidate = cleaned[start : end + 1]
    # Chemistry answers can contain backslashes (for example \rightarrow) that are invalid in JSON.
    for attempt in (candidate, re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", candidate)):
        try:
            value = json.loads(attempt, strict=False)
        except json.JSONDecodeError:
            continue
        return value if isinstance(value, dict) else None
    return None


@lru_cache
def get_router() -> LLMRouter:
    settings = get_settings()
    return LLMRouter(build_providers(settings, httpx.Client(timeout=settings.llm_timeout_seconds)), settings.llm_total_seconds)
