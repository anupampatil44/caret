import threading
import types

import pytest

from caret import app, memory, store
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
    memory.save("My email is Gmail.\nmy cat is called Tom")
    for key, value in {"declined": ["Always use Firefox for websites."], "understood": {"my cat is called Tom": ["", "", ""]}, "theme": "dark"}.items():
        store.save(key, value)
    api = Api()
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    api.forget()
    api._worker.shutdown()
    assert store.settings() == {**store.DEFAULTS, "theme": "dark"} and memory.lines() == []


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


class Page:
    """A bar whose page draws only after being loaded again a number of times."""

    def __init__(self, api, blank_for):
        self.api, self.blank_for, self.loads = api, blank_for, 0

    def evaluate_js(self, script):
        if script.endswith("App.drawn()") and self.loads >= self.blank_for:
            self.api.drawn()

    def reload(self):
        self.loads += 1


@pytest.mark.parametrize(("blank_for", "loads", "warnings"), [(0, 0, 0), (1, 1, 1), (9, 1, 2)])
def test_a_bar_that_draws_nothing_is_loaded_again_once(monkeypatch, caplog, blank_for, loads, warnings):
    clock = [0.0]
    api = Api()
    api._float = page = Page(api, blank_for)
    api._shown = True
    monkeypatch.setattr(api, "_reload_bar", page.reload)
    monkeypatch.setattr(app.time, "monotonic", lambda: clock[0])
    wait = api._drawn.wait
    monkeypatch.setattr(api._drawn, "wait", lambda seconds: wait(0.05) or clock.__setitem__(0, clock[0] + seconds))
    api._check_drawn()
    assert page.loads == loads and len([record for record in caplog.records if record.levelname == "WARNING"]) == warnings


def test_a_failed_screen_update_is_a_warning(caplog):
    api = Api()
    api._push(current=None)  # there are no windows
    assert [record.levelname for record in caplog.records] == ["WARNING", "WARNING"]
    caplog.clear()
    api._quitting = True
    api._push(current=None)
    assert not caplog.records


def test_notes_that_cannot_be_saved_say_why(monkeypatch):
    api = Api()
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    monkeypatch.setattr(app.models, "installed", lambda: False)
    assert api.save_notes("My email is Gmail.") == ""
    assert "too long" in api.save_notes("x" * 400) and memory.lines() == ["My email is Gmail."]
    api._worker.shutdown()
