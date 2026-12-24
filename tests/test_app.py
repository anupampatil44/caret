import threading
import types

from caret import store
from caret.agent import Ask
from caret.app import SPARE_KEYS, Api, Hotkeys


def test_shortcuts_leave_everyday_keys_to_other_apps():
    assert Hotkeys.parse("alt+shift+space") == (5, 0x20)
    assert Hotkeys.parse("ctrl+alt+k") == (3, ord("K"))
    assert Hotkeys.parse("ctrl+space") == (2, 0x20)
    assert Hotkeys.parse("f13") == (0, 0x7C)
    for refused in ("f5", "shift+a", "shift+f5", "win+r", "", "space", "ctrl+c", "ctrl+f4", "alt+tab", "alt+f4", "ctrl+shift+escape"):
        assert Hotkeys.parse(refused) is None


def test_every_default_and_spare_shortcut_is_valid():
    for name, spare in SPARE_KEYS.items():
        assert store.DEFAULTS[name] == spare[0]
        assert all(Hotkeys.parse(keys) for keys in spare)


def test_forget_clears_everything_remembered_and_nothing_else(monkeypatch):
    for key, value in {"defaults": {"browser": "Firefox"}, "names": {"journal": "Paint"}, "declined": [["browser", "Microsoft Edge"]], "theme": "dark"}.items():
        store.save(key, value)
    api = Api()
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    api.forget()
    assert store.settings() == {**store.DEFAULTS, "theme": "dark"}


def test_closing_the_window_explains_the_tray_once(monkeypatch):
    api, told, hidden = Api(), [], []
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    api._main = types.SimpleNamespace(hide=lambda: hidden.append(1))
    api._icon = types.SimpleNamespace(ShowBalloonTip=lambda *args: told.append(args[1:3]), BalloonTipIcon=0)
    assert api._closing() is False
    for thread in threading.enumerate():
        if thread is not threading.current_thread():
            thread.join(2)
    assert api._closing() is False
    assert len(hidden) == 2 and len(told) == 1 and "Quit" in told[0][1] and store.settings()["told_tray"]


def test_a_question_nobody_answers_does_not_hold_the_models(monkeypatch):
    api, rests = Api(), []
    api._current = {"status": "working"}
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    monkeypatch.setattr(api, "_place", lambda shape: None)
    monkeypatch.setattr(api._engine, "rest", lambda: rests.append(1) or api.answer("yes"))
    waits = iter([False, True])
    monkeypatch.setattr(api, "_answered", types.SimpleNamespace(clear=lambda: None, set=lambda: None, wait=lambda seconds: next(waits)))
    assert api._ask(Ask("Go on?", [], [("yes", "Yes")])) == "yes" and rests == [1]
