"""Caret window. WebView2 shell, same host Tauri uses on Windows. The page is not tkinter."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from harness.agent import probe_model
from harness.chat import ChatEvent, ChatSession
from harness.config import DEFAULT_MODELS, PROVIDERS
from harness.apps import app_from_request
from harness.execute import SessionDesktop, launch_app
from harness.observe import Target, list_windows, window_label
from harness.providers import build_provider
from harness.routing import choose_window
from harness.settings import (
    Preferences,
    has_credentials,
    load_preferences,
    runtime_settings,
    save_preferences,
    write_stored_key,
)
from harness.voice import dictate


def ui_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / "harness" / "web" / "index.html"
    return Path(__file__).resolve().parent / "web" / "index.html"


class DesktopApi:
    def __init__(self) -> None:
        self._window = None
        self._session = ChatSession()
        self._cancel = threading.Event()
        self._busy = False
        self._open_windows: list = []
        self._chosen: Target | None = None
        self._pinned = False

    def _bind(self, window) -> None:
        self._window = window

    def boot(self) -> dict:
        prefs = load_preferences()
        return {
            "configured": has_credentials(),
            "provider": prefs.provider,
            "model": prefs.model,
            "base_url": prefs.base_url,
            "act": prefs.act,
            "providers": list(PROVIDERS),
            "default_models": DEFAULT_MODELS,
        }

    def save(self, payload: dict) -> str:
        prefs = _prefs_from(payload)
        key = str(payload.get("key") or "").strip()
        if key:
            write_stored_key(key)
        elif not has_credentials():
            return "Add an API key first."
        save_preferences(prefs)
        # The page is still inside this call. Updating it here freezes WebView2.
        self._after({"type": "ready", **self.boot()})
        return f"Saved {prefs.provider}"

    def check(self, payload: dict) -> str:
        prefs = _prefs_from(payload)
        key = str(payload.get("key") or "").strip()
        if key:
            write_stored_key(key)
        save_preferences(prefs)
        try:
            settings = runtime_settings()
            elapsed = probe_model(build_provider(settings))
        except Exception as exc:
            return str(exc)
        return f"Connected to {settings.model} in {elapsed:.1f}s."

    def set_act(self, enabled: bool) -> None:
        prefs = load_preferences()
        prefs.act = bool(enabled)
        save_preferences(prefs)

    def send(self, text: str, act: bool = True) -> str:
        text = (text or "").strip()
        if not text:
            return "empty"
        if self._busy:
            return "busy"
        self._busy = True
        self._cancel = threading.Event()
        threading.Thread(target=self._run, args=(text, bool(act)), daemon=True).start()
        return "ok"

    def targets(self) -> list[dict]:
        self._refresh()
        return [
            {"pid": info.pid, "title": window_label(info.title, info.process), "process": info.process}
            for info in self._open_windows
        ]

    def use_window(self, pid: int) -> str:
        pid = int(pid or 0)
        if pid == 0:
            self._chosen = None
            self._pinned = False
            return ""
        self._refresh()
        for info in self._open_windows:
            if info.pid == pid:
                self._chosen = Target(pid=info.pid, title=info.title, process=info.process)
                self._pinned = True
                return window_label(info.title, info.process)
        self._chosen = None
        return ""

    def speak(self) -> str:
        if self._busy:
            return "busy"
        self._busy = True
        self._cancel = threading.Event()
        threading.Thread(target=self._listen, daemon=True).start()
        return "ok"

    def stop(self) -> str:
        self._cancel.set()
        self._after({"type": "status", "text": "Stopping"})
        return "ok"

    def _listen(self) -> None:
        self._wait_until_the_click_has_returned()
        self._push({"type": "listen_start"})
        last_level = 0.0

        def on_update(kind: str, value) -> None:
            nonlocal last_level
            if kind == "level":
                if abs(float(value) - last_level) < 0.03:
                    return
                last_level = float(value)
            self._push({"type": kind, "text": value if isinstance(value, str) else "", "value": value})

        try:
            heard = dictate(cancel=self._cancel, on_update=on_update)
        except Exception as exc:
            self._push({"type": "listen_stop"})
            self._push({"type": "error", "text": str(exc)})
            self._busy = False
            return
        self._push({"type": "transcript", "text": heard})
        self._push({"type": "listen_stop"})
        self._busy = False

    def _run(self, text: str, act: bool) -> None:
        self._wait_until_the_click_has_returned()
        try:
            self.set_act(act)
            self._refresh()
            explicit = bool(re.search(r"\b(open|launch|start|switch)\b", text, re.I))
            pinned = self._pinned and self._chosen and self._chosen.pid and not explicit
            match = None if pinned else choose_window(text, self._open_windows, skip_pid=os.getpid())
            target = None
            if pinned:
                target = self._chosen
                label = window_label(target.title or "", target.process or "")
                self._push({"type": "context", "pid": target.pid, "title": label})
                self._push({"type": "think", "text": f"Using {label}"})
            elif match is not None:
                target = Target(pid=match.pid, title=match.title, process=match.process)
                label = window_label(match.title, match.process)
                self._push({"type": "think", "text": f"Using {label}"})
            else:
                installed = app_from_request(text)
                if installed is not None and act:
                    try:
                        info = launch_app(installed.name)
                    except Exception as exc:
                        self._push({"type": "error", "text": str(exc)})
                    else:
                        target = Target(pid=info.pid, title=info.title, process=info.process)
                        self._chosen = target
                        self._pinned = True
                        label = window_label(info.title, info.process)
                        self._push({"type": "context", "pid": info.pid, "title": label})
                        self._push({"type": "think", "text": f"Opened {label}"})
                elif installed is not None:
                    self._push({"type": "meta", "text": f"Would open {installed.name}"})
            settings = runtime_settings()
            provider = build_provider(settings)
            desktop = SessionDesktop(target, os.getpid())

            def others() -> list[str]:
                from harness.observe import other_window_lines

                return other_window_lines(desktop.target.pid or None)

            def on_event(event: ChatEvent) -> None:
                if event.kind == "status":
                    self._push({"type": "think", "text": event.text})
                    return
                kind = {"say": "say", "action": "action", "error": "error", "done": "done"}.get(event.kind, "meta")
                self._push({"type": kind, "text": event.text})

            self._session.send(
                text,
                desktop,
                provider,
                execute=act,
                on_event=on_event,
                others_provider=others,
                cancel=self._cancel,
            )
        except Exception as exc:
            self._push({"type": "error", "text": str(exc)})
        finally:
            self._busy = False

    def _refresh(self) -> None:
        try:
            self._open_windows = [info for info in list_windows() if info.pid != os.getpid()]
        except Exception:
            self._open_windows = []

    def _wait_until_the_click_has_returned(self) -> None:
        # WebView2 deadlocks if Python evaluates script before the button call returns.
        time.sleep(0.2)

    def _after(self, payload: dict) -> None:
        threading.Thread(target=self._push_later, args=(payload,), daemon=True).start()

    def _push_later(self, payload: dict) -> None:
        self._wait_until_the_click_has_returned()
        self._push(payload)

    def _push(self, payload: dict) -> None:
        if self._window is None:
            return
        raw = json.dumps(payload)
        try:
            self._window.evaluate_js(f"window.caret && window.caret.receive({raw})")
        except Exception:
            return


def _prefs_from(payload: dict) -> Preferences:
    current = load_preferences()
    provider = str(payload.get("provider") or current.provider).strip().casefold()
    if provider not in PROVIDERS:
        provider = "gemini"
    model = str(payload.get("model") or "").strip() or DEFAULT_MODELS.get(provider, "")
    return Preferences(
        provider=provider,
        model=model,
        base_url=str(payload.get("base_url") or "").strip(),
        act=bool(payload.get("act", current.act)),
        on_top=current.on_top,
        onboarding_completed=True,
    )


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--check" in args:
        windows = list_windows()
        print(f"windows={len(windows)}")
        return 0 if windows else 1
    page = ui_path()
    if "--smoke" in args:
        if not page.is_file():
            print(f"missing {page}")
            return 1
        desktop = SessionDesktop(None, 0)
        if not hasattr(desktop, "target"):
            return 1
        return 0
    import webview

    api = DesktopApi()
    window = webview.create_window(
        "Caret",
        url=page.as_uri(),
        js_api=api,
        width=520,
        height=760,
        x=48,
        y=48,
        min_size=(400, 640),
        background_color="#1F1E1D",
        on_top=load_preferences().on_top,
    )
    api._bind(window)
    webview.start()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
