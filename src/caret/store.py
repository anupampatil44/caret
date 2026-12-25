"""Settings, app permissions and history, all in %LOCALAPPDATA%\\Caret."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path

from caret.runtime import HOME

SETTINGS, HISTORY = HOME / "settings.json", HOME / "history.jsonl"
DEFAULTS = {"theme": "system", "gpu": True, "every_step": False, "web_help": "parallel", "ask_search": False, "voice_input": True, "mic_on": True, "stop_on_type": True, "speech_model": "parakeet-v2", "open_keys": "alt+shift+space", "stop_keys": "alt+shift+backspace", "ready": False, "told_tray": False, "permissions": {}, "super_user": False,
            # memory.py keeps the user's notes. These are the offers they said no to, and what the language model made of a note.
            "declined": [], "understood": {}}


def settings() -> dict:
    """Saved settings over the defaults. Unknown or damaged values are ignored."""
    try:
        with _saving:  # Windows can't replace a file while it's being read
            saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    saved = saved if isinstance(saved, dict) else {}
    return {key: saved[key] if isinstance(saved.get(key), type(value)) else value for key, value in DEFAULTS.items()}


_saving = threading.RLock()  # the screens and a task can save at the same moment


def save(key: str, value) -> None:
    if key not in DEFAULTS or not isinstance(value, type(DEFAULTS[key])):
        raise ValueError(key)
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    with _saving:
        temporary = SETTINGS.with_suffix(".tmp")
        temporary.write_text(json.dumps({**settings(), key: value}, indent=2), encoding="utf-8")
        os.replace(temporary, SETTINGS)


def permission(*names: str) -> str:
    """The answer for an app that may be saved under any of these names. Never always wins."""
    saved = settings()["permissions"]
    answers = [saved[name] for name in names if name in saved]
    return "never" if "never" in answers else answers[0] if answers else "ask"


def set_permission(app: str, answer: str) -> None:
    if answer not in {"allow", "ask", "never"}:
        raise ValueError(answer)
    save("permissions", {**settings()["permissions"], app: answer})


def add_run(run: dict) -> None:
    """Each entry carries a fingerprint of the one before, so a later edit shows."""
    runs = history()
    run = {**run, "before": runs[-1]["fingerprint"] if runs else ""}
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORY, "a", encoding="utf-8") as file:
        file.write(json.dumps({**run, "fingerprint": _fingerprint(run)}, ensure_ascii=False) + "\n")


def history() -> list[dict]:
    try:
        lines = HISTORY.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    runs = []
    for line in lines:
        try:
            runs.append(json.loads(line))
        except ValueError:  # a line cut short by a power loss
            continue
    return runs


def unchanged(runs: list[dict]) -> bool:
    before = ""
    for run in runs:
        body = {key: value for key, value in run.items() if key != "fingerprint"}
        if body.get("before") != before or run.get("fingerprint") != _fingerprint(body):
            return False
        before = run["fingerprint"]
    return True


def export(folder: Path) -> Path:
    runs, number = history(), 1
    while (target := folder / f"caret-history{'' if number == 1 else f'-{number}'}.json").exists():
        number += 1
    target.write_text(json.dumps({"unchanged": unchanged(runs), "runs": runs}, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def delete_history() -> None:
    HISTORY.unlink(missing_ok=True)


def _fingerprint(run: dict) -> str:
    return hashlib.sha256(json.dumps(run, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
