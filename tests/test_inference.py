import httpx
import pytest

from ai_software_engineer.orchestration.inference import (
    InferenceProviderError,
    OllamaConfig,
    OllamaInferenceProvider,
)


def test_ollama_provider_sends_chat_request_and_returns_content(monkeypatch) -> None:
    captured = {}

    def fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        return httpx.Response(
            200,
            json={"message": {"content": "Grounded answer [1]."}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    provider = OllamaInferenceProvider(
        OllamaConfig(base_url="http://example-host:11434", model="qwen2.5:7b")
    )
    answer = provider.generate("system prompt", "user prompt")

    assert answer == "Grounded answer [1]."
    assert captured["url"] == "http://example-host:11434/api/chat"
    assert captured["json"]["model"] == "qwen2.5:7b"
    assert captured["json"]["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user prompt"},
    ]
    assert captured["json"]["stream"] is False


def test_ollama_provider_wraps_connection_failures(monkeypatch) -> None:
    def fake_post(url, json, timeout):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "post", fake_post)

    provider = OllamaInferenceProvider(OllamaConfig(base_url="http://unreachable:11434"))

    with pytest.raises(InferenceProviderError, match="unreachable"):
        provider.generate("system prompt", "user prompt")


def test_ollama_provider_rejects_empty_message_content(monkeypatch) -> None:
    def fake_post(url, json, timeout):
        return httpx.Response(200, json={"message": {"content": ""}}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)

    provider = OllamaInferenceProvider(OllamaConfig())

    with pytest.raises(InferenceProviderError, match="did not include message content"):
        provider.generate("system prompt", "user prompt")


def test_ollama_config_reads_overrides_from_env(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://other-pc:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:14b")

    config = OllamaConfig.from_env()

    assert config.base_url == "http://other-pc:11434"
    assert config.model == "qwen2.5:14b"
