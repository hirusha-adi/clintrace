from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, system: str, user: str) -> str:
        raise NotImplementedError

    def generate_stream(self, system: str, user: str) -> Iterator[dict[str, str]]:
        """Yield {type: thinking|token, text: ...} chunks. Default: one-shot."""
        yield {"type": "token", "text": self.generate(system, user)}


class DisabledProvider(LLMProvider):
    def generate(self, system: str, user: str) -> str:
        raise RuntimeError("LLM generation is disabled")


class OllamaProvider(LLMProvider):
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def generate(self, system: str, user: str) -> str:
        parts = [
            chunk["text"]
            for chunk in self.generate_stream(system, user)
            if chunk.get("type") == "token"
        ]
        content = "".join(parts)
        if not content:
            raise RuntimeError("Ollama returned an empty response")
        return content

    def generate_stream(self, system: str, user: str) -> Iterator[dict[str, str]]:
        import time

        from app.core.logging import pipeline_log

        url = f"{self.settings.llm_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": True,
        }
        start = time.perf_counter()
        pipeline_log(
            logger,
            "llm.ollama.request",
            "Calling Ollama chat API (stream)",
            event="start",
            model=self.settings.llm_model,
            base_url=self.settings.llm_base_url,
            system_chars=len(system),
            user_chars=len(user),
            stream=True,
        )
        thinking_chars = 0
        content_chars = 0
        with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
            with client.stream("POST", url, json=payload) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    import json

                    try:
                        data = json.loads(line)
                    except Exception:
                        continue
                    message = data.get("message") or {}
                    thinking = message.get("thinking") or ""
                    content = message.get("content") or ""
                    if thinking:
                        thinking_chars += len(thinking)
                        yield {"type": "thinking", "text": thinking}
                    if content:
                        content_chars += len(content)
                        yield {"type": "token", "text": content}
                    if data.get("done"):
                        break
        pipeline_log(
            logger,
            "llm.ollama.response",
            "Ollama chat stream finished",
            event="complete",
            model=self.settings.llm_model,
            thinking_chars=thinking_chars,
            response_chars=content_chars,
            latency_ms=(time.perf_counter() - start) * 1000,
        )
        if content_chars == 0:
            raise RuntimeError("Ollama returned an empty response")


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def generate(self, system: str, user: str) -> str:
        url = f"{self.settings.llm_base_url.rstrip('/')}/v1/chat/completions"
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        }
        with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("OpenAI-compatible endpoint returned no choices")
        content = choices[0].get("message", {}).get("content")
        if not content:
            raise RuntimeError("OpenAI-compatible endpoint returned empty content")
        return str(content)

    def generate_stream(self, system: str, user: str) -> Iterator[dict[str, str]]:
        import json

        url = f"{self.settings.llm_base_url.rstrip('/')}/v1/chat/completions"
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "stream": True,
        }
        with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
            with client.stream("POST", url, json=payload) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    if line.startswith("data: "):
                        line = line[6:]
                    if line.strip() == "[DONE]":
                        break
                    try:
                        data = json.loads(line)
                    except Exception:
                        continue
                    choices = data.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content") or ""
                    if content:
                        yield {"type": "token", "text": content}


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    settings = settings or get_settings()
    if not settings.generation_available:
        return DisabledProvider()
    if settings.llm_provider == "ollama":
        return OllamaProvider(settings)
    if settings.llm_provider == "openai_compatible":
        return OpenAICompatibleProvider(settings)
    return DisabledProvider()


def llm_health(settings: Settings | None = None) -> dict[str, str | bool]:
    settings = settings or get_settings()
    if not settings.generation_available:
        return {"available": False, "provider": settings.llm_provider, "detail": "disabled"}
    try:
        if settings.llm_provider == "ollama":
            url = f"{settings.llm_base_url.rstrip('/')}/api/tags"
        else:
            url = f"{settings.llm_base_url.rstrip('/')}/v1/models"
        with httpx.Client(timeout=5.0) as client:
            response = client.get(url)
            response.raise_for_status()
        return {
            "available": True,
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "detail": "reachable",
        }
    except Exception as exc:
        return {
            "available": False,
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "detail": str(exc),
        }
