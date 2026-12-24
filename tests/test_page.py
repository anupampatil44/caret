"""Every control, used on the real page in a hidden window and checked by what it changes. See conftest.py."""

import time

import pytest

from caret import store
from caret.app import Hotkeys

OPEN = "[data-key=open_keys]"


def text(page, selector):
    return page.js(f"document.querySelector({selector!r})?.innerText.replaceAll('\\n', ' ')")


def saved(page, name="open_keys"):
    """What is stored, in use, and on the button. They must agree."""
    page.wait("!App.state.recording && App.state.keyNote")
    time.sleep(0.1)
    keys = store.settings()[name]
    assert page.shortcuts.get(Hotkeys.parse(keys)) == list(page.api._keys.actions).index(name)
    assert text(page, f"[data-key={name}]") == Hotkeys.label(keys).replace("+", " ")
    return keys


@pytest.fixture
def settings(open_page):
    store.save("ready", True)
    page = open_page()
    page.js("App.go('settings')")
    return page


@pytest.mark.parametrize("held, key, code, physical, expected", [
    (("ctrl", "alt"), "k", 75, "KeyK", "ctrl+alt+k"),
    (("ctrl", "alt"), "a", 65, "KeyQ", "ctrl+alt+a"),  # a French keyboard: the letter, not where it is on a US one
    (("ctrl", "alt"), "ArrowLeft", 37, "ArrowLeft", "ctrl+alt+left"),
    (("ctrl", "shift"), ":", 186, "Semicolon", "ctrl+shift+;"),
    (("ctrl", "alt", "shift"), "F9", 120, "F9", "ctrl+alt+shift+f9"),
    (("ctrl",), " ", 32, "Space", "ctrl+space"),
    ((), "F13", 124, "F13", "f13"),
])
def test_new_keys_are_shown_saved_and_used_after_a_restart(settings, open_page, held, key, code, physical, expected):
    settings.click(OPEN)
    settings.press(*held, code=code, key=key, physical=physical)
    assert saved(settings) == expected
    assert ("won't get" in (text(settings, ".key-note") or "")) == (len(held) < 2)
    settings.js("App.go('home')")
    assert Hotkeys.label(expected).replace("+", " ") in text(settings, "[data-key=start]")
    again = open_page()
    again.js("App.go('settings')")
    again.js("App.set({keyNote: {}})")
    assert saved(again) == expected


@pytest.mark.parametrize("held, key, code, reason", [
    (("ctrl",), "c", 67, "Other apps need Ctrl+C. Try Alt+Shift+C."),
    (("alt",), "F4", 115, "Other apps need Alt+F4. Try Alt+Shift+F4."),
    ((), "F9", 120, "Other apps need F9. Try Alt+Shift+F9."),
    (("shift",), "A", 65, "Other apps need Shift+A. Try Alt+Shift+A."),
    (("ctrl", "alt"), "Tab", 9, "Caret can't use that key. Try a letter or a number, such as Alt+Shift+K."),
    (("ctrl", "win"), "k", 75, "Windows keeps shortcuts with the Windows key for itself. Try Ctrl, Alt or Shift."),
    (("alt", "shift"), "Backspace", 8, "Alt+Shift+Backspace is already Caret's other shortcut. Try a different key."),
])
def test_refused_keys_say_why_beside_the_button_and_keep_the_old_ones(settings, held, key, code, reason):
    settings.click(OPEN)
    settings.press(*held, code=code, key=key)
    assert saved(settings) == "alt+shift+space"
    assert text(settings, ".key-note.is-bad") == reason
    assert settings.pressed == []


def test_held_keys_show_at_once_and_escape_cancels(settings):
    settings.click(OPEN)
    assert text(settings, OPEN) == "Press the new keys"
    settings.press("ctrl", "alt", release=False)
    assert text(settings, OPEN) == "Ctrl Alt + …"
    settings.press("ctrl", "alt")  # and let go without another key
    assert "Only the held keys arrived" in text(settings, ".key-note")
    settings.press(code=27, key="Escape")
    assert saved(settings) == "alt+shift+space"
    assert settings.js("document.querySelector('.key-note')") is None


def test_carets_own_shortcuts_reach_the_page_while_recording(settings):
    settings.click(OPEN)
    settings.press("alt", "shift", code=32, key=" ", physical="Space")
    assert saved(settings) == "alt+shift+space" and settings.pressed == []
    settings.press("alt", "shift", code=32, key=" ", physical="Space")
    assert settings.pressed == ["open_keys"]


def test_an_update_in_the_middle_does_not_end_recording(settings):
    settings.click(OPEN)
    settings.press("ctrl", "alt", release=False)
    settings.api._push(card="Another card")
    assert text(settings, OPEN) == "Ctrl Alt + …"
    settings.press("ctrl", "alt", code=75, key="k")
    assert saved(settings) == "ctrl+alt+k"


def test_keys_another_app_has(settings):
    settings.click(OPEN)
    settings.press("ctrl", "alt", code=75, key="k")
    saved(settings)
    settings.shortcuts.update({(3, 74): 2, (5, 32): 2})  # another app takes Ctrl+Alt+J and Caret's default
    settings.click(OPEN)
    settings.press("ctrl", "alt", code=74, key="j")  # Windows gives J to that app, so the page only sees Ctrl and Alt
    assert settings.pressed == ["another app"] and "another app uses that shortcut" in text(settings, ".key-note")
    settings.press(code=27, key="Escape")
    settings.click("[data-key=reset-open_keys]")
    settings.wait("App.state.keyNote?.text")
    assert text(settings, ".key-note.is-bad") == "Another app already uses Alt+Shift+Space. Try a different key."
    assert saved(settings) == "ctrl+alt+k"


def test_reset_brings_the_default_back(settings):
    settings.click(OPEN)
    settings.press("ctrl", "alt", code=75, key="k")
    saved(settings)
    settings.click("[data-key=reset-open_keys]")
    settings.wait("App.state.settings.open_keys === 'alt+shift+space'")
    assert saved(settings) == "alt+shift+space"
    assert settings.js("document.querySelector('[data-key=reset-open_keys]')") is None


@pytest.mark.parametrize("leave", ["another window", "a click", "closing", "a crash"])
def test_shortcuts_always_come_back(settings, monkeypatch, leave):
    before = dict(settings.shortcuts)
    if leave == "a crash":
        timer = __import__("threading").Timer
        monkeypatch.setattr("caret.app.threading.Timer", lambda seconds, work: timer(0.3, work))
    settings.click(OPEN)
    if leave != "a crash":
        assert not settings.shortcuts
    if leave == "another window":
        settings.js("window.dispatchEvent(new Event('blur'))")
    elif leave == "a click":
        settings.click(".page-head h1")
    elif leave == "closing":
        assert settings.api._closing() is False
    end = time.monotonic() + 3
    while settings.shortcuts != before:
        assert time.monotonic() < end
        time.sleep(0.02)


def test_stop_keeps_working_when_keys_are_changed_during_a_task(settings):
    settings.api._current = {"status": "working"}
    settings.click(OPEN)
    settings.press("alt", "shift", code=8, key="Backspace")
    assert settings.pressed == ["stop_keys"]


def test_the_open_shortcut_can_be_changed_during_setup(open_page):
    page = open_page()
    page.js("App.set({chosen: true})")
    page.click(OPEN)
    page.press("ctrl", "alt", code=75, key="k")
    assert saved(page) == "ctrl+alt+k"
