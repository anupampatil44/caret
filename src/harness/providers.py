from __future__ import annotations

from harness.config import Settings
from harness.errors import ConfigError, ProviderError


class GeminiProvider:
    name = "gemini"

    def __init__(self, model: str, api_key: str):
        self.model = model
        self.api_key = api_key
        self._client = None

    def complete(self, system: str, user: str) -> str:
        client = self._client_or_create()
        attempts = [
            {
                "system_instruction": system,
                "temperature": 0,
                "max_output_tokens": 2048,
                "response_mime_type": "application/json",
                "thinking_config": {"thinking_budget": 0},
            },
            {
                "system_instruction": system,
                "temperature": 0,
                "max_output_tokens": 2048,
                "response_mime_type": "application/json",
            },
            {"system_instruction": system, "max_output_tokens": 2048},
        ]
        last_error = "model returned no text"
        for config in attempts:
            try:
                response = client.models.generate_content(
                    model=self.model,
                    contents=user,
                    config=config,
                )
            except Exception as exc:
                last_error = _public_error(exc, self.api_key)
                continue
            text = _response_text(response)
            if text:
                return text
            last_error = "model returned no text"
        raise ProviderError(last_error)

    def _client_or_create(self):
        if self._client is not None:
            return self._client
        try:
            from google import genai
        except ImportError as exc:
            raise ProviderError("Install google-genai to use the Gemini provider.") from exc
        self._client = genai.Client(api_key=self.api_key)
        return self._client


class OpenAIProvider:
    def __init__(self, name: str, model: str, api_key: str, base_url: str | None):
        self.name = name
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self._client = None

    def complete(self, system: str, user: str) -> str:
        client = self._client_or_create()
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        attempts = [
            {"temperature": 0, "response_format": {"type": "json_object"}},
            {"temperature": 0},
            {},
        ]
        last_error = "model returned no text"
        for extra in attempts:
            try:
                response = client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    **extra,
                )
            except Exception as exc:
                last_error = _public_error(exc, self.api_key)
                continue
            text = response.choices[0].message.content or ""
            if text.strip():
                return text
            last_error = "model returned no text"
        raise ProviderError(last_error)

    def _client_or_create(self):
        if self._client is not None:
            return self._client
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ProviderError("Install openai to use this provider.") from exc
        kwargs = {"api_key": self.api_key}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        self._client = OpenAI(**kwargs)
        return self._client


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str, api_key: str):
        self.model = model
        self.api_key = api_key
        self._client = None

    def complete(self, system: str, user: str) -> str:
        client = self._client_or_create()
        try:
            message = client.messages.create(
                model=self.model,
                max_tokens=1024,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except Exception as exc:
            raise ProviderError(_public_error(exc, self.api_key)) from exc
        chunks = []
        for block in message.content:
            text = getattr(block, "text", None)
            if text:
                chunks.append(text)
        text = "\n".join(chunks).strip()
        if not text:
            raise ProviderError("model returned no text")
        return text

    def _client_or_create(self):
        if self._client is not None:
            return self._client
        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise ProviderError("Install anthropic to use the Anthropic provider.") from exc
        self._client = Anthropic(api_key=self.api_key)
        return self._client


def build_provider(settings: Settings):
    if settings.provider == "gemini":
        return GeminiProvider(settings.model, settings.api_key)
    if settings.provider in {"openai", "openai-compatible"}:
        return OpenAIProvider(settings.provider, settings.model, settings.api_key, settings.base_url)
    if settings.provider == "anthropic":
        return AnthropicProvider(settings.model, settings.api_key)
    raise ConfigError(f"Unknown provider {settings.provider}.")


def _response_text(response) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()
    chunks = []
    for candidate in getattr(response, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        if content is None:
            continue
        for part in getattr(content, "parts", None) or []:
            if getattr(part, "thought", False):
                continue
            part_text = getattr(part, "text", None)
            if part_text:
                chunks.append(part_text)
    return "\n".join(chunks).strip()


def _public_error(exc: Exception, secret: str) -> str:
    text = " ".join(str(exc).split())
    if secret:
        text = text.replace(secret, "***")
    if len(text) > 500:
        text = text[:500] + "..."
    return text or exc.__class__.__name__
