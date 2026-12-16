"""App settings live in %APPDATA%\\CU, the same split FluidVoice uses: preferences in one file, the API key in another."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from harness.config import DEFAULT_MODELS, PROVIDERS, Settings, env_api_key, load_dotenv_files
from harness.errors import ConfigError


@dataclass
class Preferences:
    provider: str = "gemini"
    model: str = "gemini-3.5-flash-lite"
    base_url: str = ""
    act: bool = True
    on_top: bool = True
    onboarding_completed: bool = False


def app_dir() -> Path:
    root = Path(os.environ.get("APPDATA", str(Path.home()))) / "CU"
    root.mkdir(parents=True, exist_ok=True)
    return root


def load_preferences() -> Preferences:
    path = app_dir() / "settings.json"
    if not path.is_file():
        return Preferences()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Preferences()
    prefs = Preferences()
    provider = str(data.get("provider") or prefs.provider).strip().casefold()
    if provider in PROVIDERS:
        prefs.provider = provider
    model = str(data.get("model") or "").strip()
    prefs.model = model or DEFAULT_MODELS.get(prefs.provider, "")
    prefs.base_url = str(data.get("base_url") or "")
    prefs.act = bool(data.get("act", True))
    prefs.on_top = bool(data.get("on_top", True))
    prefs.onboarding_completed = bool(data.get("onboarding_completed", False))
    return prefs


def save_preferences(prefs: Preferences) -> None:
    path = app_dir() / "settings.json"
    path.write_text(json.dumps(asdict(prefs), indent=2), encoding="utf-8")


def read_stored_key() -> str:
    path = app_dir() / "api_key"
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def write_stored_key(value: str) -> None:
    path = app_dir() / "api_key"
    path.write_text(value.strip(), encoding="utf-8")


def has_credentials() -> bool:
    load_dotenv_files()
    if read_stored_key():
        return True
    return bool(env_api_key(load_preferences().provider))


def runtime_settings() -> Settings:
    load_dotenv_files()
    prefs = load_preferences()
    key = read_stored_key() or env_api_key(prefs.provider)
    if not key:
        raise ConfigError("Add an API key in Settings.")
    model = prefs.model.strip() or DEFAULT_MODELS.get(prefs.provider, "")
    if not model:
        raise ConfigError("Add a model name in Settings.")
    base_url = prefs.base_url.strip() or None
    if prefs.provider == "openai-compatible" and not base_url:
        raise ConfigError("Add the server URL for the OpenAI-compatible provider.")
    if prefs.provider not in {"openai", "openai-compatible"}:
        base_url = None
    return Settings(provider=prefs.provider, model=model, api_key=key, base_url=base_url)
