from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from harness.errors import ConfigError

PROVIDERS = ("gemini", "openai", "anthropic", "openai-compatible")
ALIASES = {"google": "gemini"}
DEFAULT_MODELS = {
    "gemini": "gemini-3.8-flash",
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-sonnet-4-5",
}
RETIRED_MODELS = {"gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash"}


@dataclass
class Settings:
    provider: str
    model: str
    api_key: str = field(repr=False)
    base_url: str | None = None


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_dotenv_files() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    candidates = [Path.cwd() / ".env"]
    if getattr(sys, "frozen", False):
        candidates.insert(0, Path(sys.executable).resolve().parent / ".env")
    try:
        candidates.append(repo_root() / ".env")
    except Exception:
        pass
    for path in candidates:
        if path.is_file():
            load_dotenv(path, override=False)


def load_settings(provider: str | None = None, model: str | None = None) -> Settings:
    load_dotenv_files()
    chosen = (provider or os.environ.get("CU_PROVIDER") or "gemini").strip().casefold()
    chosen = ALIASES.get(chosen, chosen)
    if chosen not in PROVIDERS:
        names = ", ".join(PROVIDERS)
        raise ConfigError(f"Unknown provider {chosen!r}. Use one of: {names}.")
    chosen_model = (model or os.environ.get("CU_MODEL") or DEFAULT_MODELS.get(chosen) or "").strip()
    if not chosen_model:
        raise ConfigError(f"Set CU_MODEL for the {chosen} provider.")
    api_key = _resolve_key(chosen)
    if not api_key:
        raise ConfigError(
            "No API key is set for "
            + chosen
            + ". Add GEMINI_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY, or CU_API_KEY to .env."
        )
    base_url = _clean(os.environ.get("CU_BASE_URL")) or None
    if chosen == "openai-compatible" and not base_url:
        raise ConfigError("Set CU_BASE_URL to the OpenAI-compatible endpoint.")
    if chosen not in {"openai", "openai-compatible"}:
        base_url = None
    return Settings(provider=chosen, model=chosen_model, api_key=api_key, base_url=base_url)


def env_api_key(provider: str) -> str:
    return _resolve_key(provider)


def _resolve_key(provider: str) -> str:
    override = _clean(os.environ.get("CU_API_KEY"))
    if override:
        return override
    if provider == "gemini":
        return _clean(os.environ.get("GEMINI_API_KEY")) or _clean(os.environ.get("GOOGLE_API_KEY"))
    if provider in {"openai", "openai-compatible"}:
        return _clean(os.environ.get("OPENAI_API_KEY"))
    if provider == "anthropic":
        return _clean(os.environ.get("ANTHROPIC_API_KEY"))
    return ""


def _clean(value: str | None) -> str:
    if not value:
        return ""
    return value.strip().strip('"').strip("'")
