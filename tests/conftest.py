import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from caret import app, apps, runtime, store


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    """No test reads or changes the real settings, history or Windows defaults of this PC."""
    monkeypatch.setattr(store, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(store, "HISTORY", tmp_path / "history.jsonl")
    monkeypatch.setattr(apps, "windows_default", lambda kind: None)


class Page:
    """Caret's real page and Api in a window nobody sees. Keys go to this page only, never to the desktop."""

    HELD = {"ctrl": ("Control", 17, 2), "alt": ("Alt", 18, 1), "shift": ("Shift", 16, 8), "win": ("Meta", 91, 4)}

    def __init__(self, shortcuts: dict):
        import webview
        self.shortcuts, self.api, self.pressed = shortcuts, app.Api(), []
        address = (app.WEB / "index.html").as_uri()
        with ThreadPoolExecutor(1) as other:  # after the start, pywebview only makes windows for threads other than the main one
            self.window = other.submit(webview.create_window, "Caret test", address + "#main", js_api=self.api, x=-32000, y=-32000, hidden=True, focus=False).result()
        self.api._main, self.api._float = self.window, SimpleNamespace(evaluate_js=lambda script: None)
        self.wait("App.state")
        self.cdp("Emulation.setFocusEmulationEnabled", enabled=True)
        self.api._keys.set({name: self.api._settings[name] for name in self.api._keys.actions})

    def js(self, script: str):
        return self.window.evaluate_js(script)

    def wait(self, script: str, seconds: float = 5):
        end = time.monotonic() + seconds
        while not (value := self.js(f"!!({script})")):
            assert time.monotonic() < end, f"never true: {script}\n{self.js('document.body.innerText')}"
            time.sleep(0.02)
        return value

    def cdp(self, method: str, **values):
        from System import Action
        view, sent = self.window.native, []
        view.Invoke(Action(lambda: sent.append(view.browser.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(method, json.dumps(values)))))
        assert sent[0].Wait(5000), method

    def click(self, selector: str):
        self.wait(f"document.querySelector({json.dumps(selector)})")
        self.js(f"(() => {{ const node = document.querySelector({json.dumps(selector)}); node.focus(); node.click(); }})()")
        time.sleep(0.05)

    def key(self, kind: str, key: str, code: int, held: int, physical: str = ""):
        self.cdp("Input.dispatchKeyEvent", type=kind, key=key, code=physical, windowsVirtualKeyCode=code, nativeVirtualKeyCode=code, modifiers=held)

    def press(self, *held: str, code: int = 0, key: str = "", physical: str = "", release: bool = True):
        """Hold the keys, press the last one, let go. Like Windows, a registered shortcut never reaches the page."""
        bits = 0
        for name in held:
            bits |= self.HELD[name][2]
            self.key("rawKeyDown", self.HELD[name][0], self.HELD[name][1], bits, self.HELD[name][0] + "Left")
        if code:
            number = self.shortcuts.get((sum({"alt": 1, "ctrl": 2, "shift": 4, "win": 8}[name] for name in held), code))
            if number is not None:
                self.pressed.append([*self.api._keys.actions, "another app"][number])
            else:
                self.key("rawKeyDown", key, code, bits, physical)
                self.key("keyUp", key, code, bits, physical)
        if release:
            for name in reversed(held):
                bits &= ~self.HELD[name][2]
                self.key("keyUp", self.HELD[name][0], self.HELD[name][1], bits, self.HELD[name][0] + "Left")
        time.sleep(0.05)


@pytest.fixture(scope="session")
def windows():
    """pywebview wants the main thread, which pytest is using. A thread with that name does as well, without the Ctrl+C handler."""
    import webview
    from webview.platforms import winforms
    winforms.signal = SimpleNamespace(signal=lambda *_: None, SIGINT=2)
    started = threading.Event()
    keep = webview.create_window("Caret tests", html="", x=-32000, y=-32000, hidden=True, focus=False)
    thread = threading.Thread(target=lambda: webview.start(started.set), name="MainThread", daemon=True)
    thread.start()
    assert started.wait(60)
    yield
    keep.destroy()
    thread.join(10)


@pytest.fixture
def shortcuts(monkeypatch):
    """Pretend global shortcuts: {(held, key): number}. Nothing is taken from the apps on this PC."""
    taken = {}

    def register(_, number, held, code):
        return taken.setdefault((held & ~0x4000, code), number) == number

    def unregister(_, number):
        for keys in [keys for keys, owner in taken.items() if owner == number]:
            del taken[keys]
        return True
    monkeypatch.setattr(app.user32, "RegisterHotKey", register)
    monkeypatch.setattr(app.user32, "UnregisterHotKey", unregister)
    return taken


@pytest.fixture
def open_page(windows, shortcuts, monkeypatch):
    """Opens the page as a fresh start of Caret would. Call it again to check what survives a restart."""
    monkeypatch.setattr(runtime, "find_gpu", lambda size: ("Vulkan1", "Test card"))
    monkeypatch.setattr(app.models, "installed", lambda: True)
    opened = []

    def start() -> Page:
        shortcuts.clear()
        opened.append(Page(shortcuts))
        return opened[-1]
    yield start
    for page in opened:
        page.window.destroy()
