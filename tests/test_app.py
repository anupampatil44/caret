import threading
import types

from caret import store
from caret.agent import Ask
from caret.app import SPARE_KEYS, Api, Hotkeys


def test_shortcuts_need_two_held_keys_and_a_known_key():
    assert Hotkeys.parse("alt+shift+space") == (5, 0x20)
    assert Hotkeys.parse("ctrl+alt+k") == (3, ord("K"))
    assert Hotkeys.parse("f5") is None
    assert Hotkeys.parse("shift+a") is None
    assert Hotkeys.parse("win+r") is None
    assert Hotkeys.parse("") is None
    for everyday in ("ctrl+c", "alt+tab", "alt+f4"):
        assert Hotkeys.parse(everyday) is None


def test_every_default_and_spare_shortcut_is_valid():
    for name, spare in SPARE_KEYS.items():
        assert store.DEFAULTS[name] == spare[0]
        assert all(Hotkeys.parse(keys) for keys in spare)


def test_a_refused_shortcut_keeps_the_one_that_worked(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "SETTINGS", tmp_path / "settings.json")
    store.save("open_keys", "ctrl+alt+shift+f11")
    store.save("stop_keys", "ctrl+alt+shift+f12")
    api, pushed = Api(), {}
    monkeypatch.setattr(api, "_push", lambda **changes: pushed.update(changes))
    for refused in ("ctrl+c", "ctrl+alt+shift+f12"):  # an everyday shortcut, and the one Stop uses
        api.save_setting("open_keys", refused)
        assert pushed["keyRefused"] and store.settings()["open_keys"] == "ctrl+alt+shift+f11"
    api.save_setting("open_keys", "ctrl+alt+shift+f10")
    assert not pushed["keyRefused"] and store.settings()["open_keys"] == "ctrl+alt+shift+f10"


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
