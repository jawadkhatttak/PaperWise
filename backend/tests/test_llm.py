"""Provider selection, fallback, reply parsing and secret handling (no network)."""
import json
import logging

import httpx
import pytest

from app.core.config import Settings
from app.core.logging import RedactSecrets
from app.services.llm import LLMRouter, LLMUnavailable, build_providers, parse_json_object

from .conftest import FakeProvider


def settings(**values):
    base = dict(gemini_api_key="", groq_api_key="", openrouter_api_key="", ollama_model="")
    return Settings(_env_file=None, **{**base, **values})


def test_only_configured_providers_are_used_in_the_requested_order():
    with httpx.Client() as client:
        assert build_providers(settings(), client) == []
        providers = build_providers(settings(gemini_api_key="g", openrouter_api_key="o",
                                             llm_provider_order="openrouter,groq,gemini"), client)
    assert [p.name for p in providers] == ["openrouter", "gemini"]


def test_requests_keep_the_key_out_of_the_url():
    seen = []

    def handler(request):
        seen.append(request)
        if "googleapis" in request.url.host:
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "from gemini"}]}}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": "from groq"}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        gemini, groq = build_providers(settings(gemini_api_key="SECRET1", groq_api_key="SECRET2"), client)
        assert gemini.complete("s", "p", True, 100) == "from gemini"
        assert groq.complete("s", "p", True, 100) == "from groq"
    assert all("SECRET" not in str(r.url) for r in seen)
    assert seen[0].headers["x-goog-api-key"] == "SECRET1"
    assert seen[1].headers["authorization"] == "Bearer SECRET2"
    assert json.loads(seen[1].content)["response_format"] == {"type": "json_object"}


def test_falls_back_when_a_provider_is_rate_limited():
    request = httpx.Request("POST", "https://example.org")
    limited = FakeProvider(httpx.HTTPStatusError("x", request=request, response=httpx.Response(429, request=request)))
    working = FakeProvider("answer")
    assert LLMRouter([limited, working]).complete("s", "p").text == "answer"
    with pytest.raises(LLMUnavailable, match="rate limit"):
        LLMRouter([limited]).complete("s", "p")
    with pytest.raises(LLMUnavailable, match="No AI provider"):
        LLMRouter([]).complete("s", "p")


@pytest.mark.parametrize("reply", [
    '{"a": 1}', '```json\n{"a": 1}\n```', 'Here you go: {"a": 1} Hope that helps.',
])
def test_reads_json_replies(reply):
    assert parse_json_object(reply) == {"a": 1}


def test_tolerates_latex_backslashes_and_rejects_garbage():
    assert parse_json_object(r'{"answer": "H2 \ce I2"}') == {"answer": r"H2 \ce I2"}
    assert parse_json_object("not json") is None
    assert parse_json_object("[1, 2]") is None


def test_logs_never_contain_keys():
    record = logging.LogRecord("x", 20, "", 1, "calling with %s", ("gsk_abcdefghijklmnopqrstuvwx",), None)
    RedactSecrets().filter(record)
    assert "gsk_" not in record.getMessage() and "[redacted]" in record.getMessage()
