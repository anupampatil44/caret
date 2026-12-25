"""Every control, used on the real page in a hidden window and checked by what it changes. See conftest.py."""

import contextlib
import ctypes
import json
import time

import pytest

from caret import __main__ as terminal
from caret import actions, app, listen, models, runtime, screen, store
from caret.agent import Ask, Result
from caret.app import APPROVED_KEY, RUN_KEY, Hotkeys

OPEN = "[data-key=open_keys]"


def saved(page, name="open_keys"):
    """What is stored, in use, and on the button. They must agree."""
    page.wait("!App.state.recording && App.state.keyNote")
    time.sleep(0.1)
    keys = store.settings()[name]
    assert page.shortcuts.get(Hotkeys.parse(keys)) == list(page.api._keys.actions).index(name)
    assert page.text(f"[data-key={name}]") == Hotkeys.label(keys).replace("+", " ")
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
    assert ("won't get" in (settings.text(".key-note") or "")) == (len(held) < 2)
    settings.js("App.go('home')")
    assert Hotkeys.label(expected).replace("+", " ") in settings.text("[data-key=start]")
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
    assert settings.text(".key-note.is-bad") == reason
    assert settings.pressed == []


def test_held_keys_show_at_once_and_escape_cancels(settings):
    settings.click(OPEN)
    assert settings.text(OPEN) == "Press the new keys"
    settings.press("ctrl", "alt", release=False)
    assert settings.text(OPEN) == "Ctrl Alt + …"
    settings.press("ctrl", "alt")  # and let go without another key
    assert "Only the held keys arrived" in settings.text(".key-note")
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
    assert settings.text(OPEN) == "Ctrl Alt + …"
    settings.press("ctrl", "alt", code=75, key="k")
    assert saved(settings) == "ctrl+alt+k"


def test_keys_another_app_has(settings):
    settings.click(OPEN)
    settings.press("ctrl", "alt", code=75, key="k")
    saved(settings)
    settings.shortcuts.update({(3, 74): 2, (5, 32): 2})  # another app takes Ctrl+Alt+J and Caret's default
    settings.click(OPEN)
    settings.press("ctrl", "alt", code=74, key="j")  # Windows gives J to that app, so the page only sees Ctrl and Alt
    assert settings.pressed == ["another app"] and "another app uses that shortcut" in settings.text(".key-note")
    settings.press(code=27, key="Escape")
    settings.click("[data-key=reset-open_keys]")
    settings.wait("App.state.keyNote?.text")
    assert settings.text(".key-note.is-bad") == "Another app already uses Alt+Shift+Space. Try a different key."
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


def test_a_task_that_starts_while_keys_are_changed_can_be_stopped(settings, monkeypatch):
    monkeypatch.setattr(app.Task, "run", lambda self: self.stop.wait(5) and Result("stopped", "Stopped."))
    settings.click(OPEN)
    assert not settings.shortcuts
    settings.api.run("anything")
    settings.press("alt", "shift", code=8, key="Backspace")
    assert settings.pressed == ["stop_keys"]
    settings.api.stop()


def test_the_open_shortcut_can_be_changed_during_setup(open_page):
    page = open_page()
    page.js("App.set({chosen: true})")
    page.click(OPEN)
    page.press("ctrl", "alt", code=75, key="k")
    assert saved(page) == "ctrl+alt+k"


# Every other control -------------------------------------------------------


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end
        time.sleep(0.02)


def title_bar_is_dark(page):
    dark = ctypes.c_int(-1)
    assert screen.dwmapi.DwmGetWindowAttribute(int(page.window.native.Handle.ToInt64()), 20, ctypes.byref(dark), 4) == 0
    return bool(dark.value)


def test_theme(settings, open_page):
    shown = "document.documentElement.dataset.theme"
    for theme in ("dark", "light"):
        settings.choose("[data-key=theme]", theme)
        assert settings.js(shown) == theme and title_bar_is_dark(settings) == (theme == "dark")
        assert open_page().js(shown) == theme
    settings.choose("[data-key=theme]", "system")
    for theme in ("dark", "light"):  # follows Windows while it is open
        settings.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": theme}])
        settings.wait(f"{shown} === '{theme}'")


def test_start_with_windows(settings, open_page, registry):
    toggle = "[data-key=startup]"
    assert not settings.js(f"document.querySelector('{toggle}').checked")
    settings.click(toggle)
    until(lambda: registry)
    assert registry[RUN_KEY, "Caret"].endswith("-m caret --hidden")
    again = open_page()
    again.js("App.go('settings')")
    assert again.js(f"document.querySelector('{toggle}').checked")
    again.click(toggle)
    until(lambda: not registry)


def test_start_with_windows_after_task_manager_turned_it_off(settings, registry):
    registry.update({(RUN_KEY, "Caret"): "x", (APPROVED_KEY, "Caret"): bytes([3, *[0] * 11])})
    settings.api._push(startup=settings.api.state()["startup"])
    assert not settings.js("document.querySelector('[data-key=startup]').checked")
    settings.click("[data-key=startup]")
    settings.wait("App.state.startup")
    assert (APPROVED_KEY, "Caret") not in registry


@pytest.fixture
def task(open_page):
    """A page with the bar, ready to turn on dark mode in the pretend registry."""
    store.save("ready", True)
    page = open_page(bar=True)

    def run():
        page.api.show_bar()
        page.bar.js("App.focusBar()")
        page.bar.js("(() => { const input = document.querySelector('.bar-input'); input.value = 'turn on dark mode'; input.dispatchEvent(new Event('input')); })()")
        page.bar.press(code=13, key="Enter")
    page.run = run
    return page


def dark(registry):
    return registry.get((actions._THEME, "AppsUseLightTheme")) == 0


def test_the_mic_toggle_keeps_the_bar_quiet(task, monkeypatch):
    store.save("voice_input", True)
    store.save("mic_on", False)
    task.api._settings = store.settings()
    task.api._push(settings=task.api._settings)
    monkeypatch.setattr(app.listen, "installed", lambda: True)
    started = []
    monkeypatch.setattr(app.listen, "hear", lambda stop, progress=None, **_: (started.append(1), stop.wait(10), "")[2])
    task.api.show_bar()
    task.bar.js("App.focusBar()")
    task.bar.wait("document.querySelector('[data-key=bar-mic]')")
    assert not task.bar.js("App.state.listening") and started == []
    task.bar.click("[data-key=bar-mic]")
    task.bar.wait("App.state.listening && document.querySelector('[data-key=bar-stop]') && !document.querySelector('[data-key=bar-mic]')")
    assert store.settings()["mic_on"] is True
    task.bar.click("[data-key=bar-stop]")
    task.bar.wait("!App.state.listening && document.querySelector('[data-key=bar-mic]')")
    assert store.settings()["mic_on"] is True
    task.bar.click("[data-key=bar-mic]")
    task.bar.wait("App.state.listening && document.querySelector('[data-key=bar-stop]')")


def test_the_bar_can_take_a_spoken_request(task, monkeypatch):
    store.save("voice_input", True)
    task.api._settings = store.settings()
    monkeypatch.setattr(app.listen, "installed", lambda: True)
    monkeypatch.setattr(app.listen, "hear", lambda stop, progress=None, update=None, silence=None: (update and update("turn on dark mode"), stop.wait(2), "turn on dark mode")[2])
    task.api.show_bar()
    task.bar.js("App.focusBar()")
    task.bar.wait("App.state.listening")
    task.bar.wait("document.querySelector('.bar-voice')")
    task.bar.wait("document.querySelector('.bar-input').value === 'turn on dark mode'")
    task.bar.press(code=13, key="Enter")
    task.bar.wait("App.state.current?.status === 'done'")
    task.js("App.go('settings')")
    task.click("[data-key=voice]")
    assert store.settings()["voice_input"] is False


def test_a_follow_up_stays_on_the_side_card(task, registry):
    task.run()
    task.bar.wait("document.querySelector('[data-key=pill-follow]')")
    assert task.bar.js("document.querySelector('.bar')") is None
    task.bar.js("(() => { const input = document.querySelector('[data-key=pill-follow]'); input.focus(); input.value = 'turn on light mode'; })()")
    task.bar.press(code=13, key="Enter")
    task.bar.wait("App.state.runs.length === 2 && App.state.current?.status === 'done'")
    assert not dark(registry) and task.bar.js("document.querySelector('.bar')") is None


def test_a_task_from_the_bar_then_undo_and_details(task, registry):
    task.run()
    task.bar.wait("App.state.current?.status === 'done'")
    assert dark(registry)
    task.wait("App.state.runs.length === 1")
    task.bar.js("[...document.querySelectorAll('.btn')].find((node) => node.innerText === 'Undo').click()")
    task.bar.wait("App.state.current.message === 'Undone.'")
    assert not dark(registry)
    task.bar.js("[...document.querySelectorAll('.btn')].find((node) => node.innerText === 'Details').click()")
    task.wait("document.querySelector('.run-detail')")
    assert "turn on dark mode" in task.text() and "For Windows and your apps" in task.text(".sent")


def test_examples_make_way_for_real_requests(task):
    task.api.show_bar()
    task.bar.js("App.focusBar()")
    assert "Examples" in task.bar.text() and app.SUGGESTIONS[0] in task.bar.text()
    task.run()
    task.bar.wait("App.state.runs.length === 1")
    task.bar.click("[aria-label=Close]")
    until(lambda: task.api._current is None)
    task.api.show_bar()
    task.bar.wait("document.querySelector('.bar-heading')")
    assert "turn on dark mode" in task.bar.text() and "Examples" not in task.bar.text()


def test_ask_before_every_step(task, registry):
    task.js("App.go('settings')")
    task.click("[data-key=every]")
    until(lambda: store.settings()["every_step"])
    for answer, done in (("deny", False), ("answer-0", True)):
        task.run()
        task.bar.wait("App.state.current?.status === 'asking'")
        assert not dark(registry)
        task.bar.click(f"[data-key={answer}]")
        task.bar.wait("App.state.current === null || ['done', 'stopped'].includes(App.state.current.status)")
        assert dark(registry) == done


def test_ask_before_every_step_in_a_terminal(registry, monkeypatch):
    store.save("every_step", True)
    monkeypatch.setattr("builtins.input", lambda _: "")
    terminal.in_terminal("turn on dark mode")
    assert not dark(registry)


def test_stop(task, registry):
    store.save("every_step", True)
    task.api._settings = store.settings()
    task.run()
    task.bar.wait("App.state.current?.status === 'asking'")
    task.api.stop()
    task.bar.wait("App.state.current === null")
    assert not dark(registry)
    until(lambda: task.api._current is None)


def test_an_answer_is_shown_in_full_and_never_saved(task, monkeypatch):
    reply = "Your appointment is on Friday at 3 pm. " * 8 + "The end."
    monkeypatch.setattr(app.Task, "run", lambda self: Result("done", reply, answer=True))
    task.run()
    task.bar.wait("App.state.current?.status === 'done'")
    assert task.bar.text(".pill-answer").endswith("The end.") and "on this PC" in task.bar.text(".pill-detail")
    until(lambda: store.HISTORY.exists())
    saved = store.HISTORY.read_text(encoding="utf-8")
    assert "Friday" not in saved and "Answers aren't saved" in saved


def test_the_stop_button(task, monkeypatch):
    monkeypatch.setattr(app.Task, "run", lambda self: self.stop.wait(5) and app.Task.run.result)
    app.Task.run.result = Result("stopped", "Stopped.")
    task.run()
    task.bar.click("[data-key=pill-stop]")
    task.bar.wait("App.state.current === null")


@pytest.fixture
def question(task, monkeypatch):
    """A question on the bar's window. `says` is what the task got as an answer, and `given_back` counts the keyboard going back."""
    task.says, task.given_back = [], []
    monkeypatch.setattr(app.Task, "run", lambda self: task.says.append(self.ask(Ask("Which one?", [], [("a", "This one")], "Cancel", box=True))) or Result("done", "Done."))
    monkeypatch.setattr(app.Api, "take_keys", lambda self: task.given_back.append("taken"))
    monkeypatch.setattr(app.Api, "give_keys_back", lambda self: task.given_back.append("back"))
    monkeypatch.setattr(app, "_bring_forward", lambda handle: None)
    monkeypatch.setattr(app, "_last_input", lambda: 0)
    yield task
    task.api.stop()  # or a failed test leaves the question open, and pytest never ends


def test_keys_meant_for_another_app_do_not_answer_a_question(question, monkeypatch):
    question.run()
    question.bar.wait("document.querySelector('.ask-input')")
    question.bar.js("App.state.current.ask.guard = Date.now() / 1000 + 60; 0")  # the first second, but slower
    for code, key in ((65, "a"), (13, "Enter"), (32, " "), (27, "Escape")):
        question.bar.press(code=code, key=key)
    assert question.says == [] and question.bar.js("document.querySelector('.ask-input').value") == ""
    until(lambda: question.given_back == ["back"] * 4)
    question.bar.js("document.querySelector('.ask-input').dispatchEvent(new Event('pointerdown'))")  # clicking the box ends that
    until(lambda: question.given_back[-1] == "taken")
    question.bar.js("(() => { const box = document.querySelector('.ask-input'); box.focus(); box.value = 'the blue one'; })()")
    question.bar.press(code=13, key="Enter")
    until(lambda: question.says == ["the blue one"])


def test_the_question_card_offers_yes_no_and_a_steer(question):
    question.run()
    question.bar.wait("document.querySelector('[data-key=answer-yes]')")
    assert "This one" in question.bar.text(".ask-answers")
    assert question.bar.text("[data-key=answer-yes]") == "Yes" and question.bar.text("[data-key=answer-no]") == "No"
    question.bar.click("[data-key=answer-yes]")
    until(lambda: question.says == ["yes"])


def test_the_question_card_listens_with_one_mic_and_keeps_an_unclear_answer(question, monkeypatch):
    monkeypatch.setattr(app.listen, "installed", lambda: True)

    def hear(stop, progress=None, update=None, silence=None):
        update and update("New Zealand have come, yes.")
        stop.wait(2)
        silence and silence.set()
        return "New Zealand have come, yes."

    monkeypatch.setattr(app.listen, "hear", hear)
    question.run()
    question.bar.wait("document.querySelector('.ask-input')")
    store.save("voice_input", True)
    store.save("mic_on", True)
    question.api._settings = store.settings()
    question.api._push(settings=question.api._settings)
    question.api.start_listen()
    question.bar.wait("document.querySelector('[data-key=ask-stop]') && document.querySelector('.bar-voice') && !document.querySelector('[data-key=ask-mic]')")
    question.bar.wait("document.querySelector('.ask-input').value === 'New Zealand have come, yes.'")
    assert question.says == []
    question.api.stop()


def test_the_working_card_shows_the_live_thought(task):
    task.api._current = {"id": "1", "task": "scroll down more", "status": "working", "started": 0, "steps": [], "message": "", "ask": None, "undo": False, "thought": "Keep scrolling the page.", "doing": "Interpreting…"}
    task.api._push(current=task.api._current)
    task.bar.wait("document.querySelector('.pill-thought.is-live')")
    assert "Interpreting" in task.bar.text(".pill-title") and "Keep scrolling the page." in task.bar.text(".pill-thought")


def test_the_card_says_how_to_type_when_it_has_no_keyboard(question):
    question.run()
    question.bar.wait("document.querySelector('.ask-input')")
    for kind, hint in (("blur", "Click the box or press Alt Shift Space to type"), ("focus", "Enter to send")):
        question.bar.js(f"window.dispatchEvent(new Event('{kind}'))")
        assert question.bar.text(".ask-keys").replace(" ", "").startswith(hint.replace(" ", ""))


def test_web_help_and_asking_before_searching(settings, open_page, monkeypatch):
    seen = []
    monkeypatch.setattr(app.Task, "run", lambda self: seen.append((self.web_help, self.ask_search)) or Result("done", "Done."))

    def used():
        settings.api.run("anything")
        until(lambda: seen and not settings.api._busy.locked())
        return seen.pop()
    assert used() == ("parallel", False)
    settings.click("[data-key=ask-search]")
    settings.choose("[data-key=web-help]", "google")
    settings.wait("document.querySelector('.sidebar-foot').innerText.includes('Google')")
    assert used() == ("google", True)
    settings.choose("[data-key=web-help]", "off")
    settings.wait("!document.querySelector('[data-key=ask-search]')")
    assert "Web help is off" in settings.text(".sidebar-foot") and used()[0] == "off"
    again = open_page()
    again.js("App.go('settings')")
    assert again.js("document.querySelector('[data-key=web-help]').value") == "off"


def test_first_run(open_page, monkeypatch):
    here, ran = [], []
    monkeypatch.setattr(models, "installed", lambda: bool(here))
    monkeypatch.setattr(models, "install", lambda progress: here.append(1))
    monkeypatch.setattr(app.Api, "run", lambda self, request: ran.append(request))
    page = open_page()
    page.click("[data-key=setup-next]")  # Download and set up
    page.wait("App.state.installed && !App.state.job")
    page.click("[data-key=setup-next]")  # Skip the defaults
    page.wait("document.querySelector('.big-keys')")
    page.click("[data-key=setup-next]")  # Try this task
    until(lambda: ran == [app.SUGGESTIONS[0]] and store.settings()["ready"])
    assert page.text("h1") == "Home" and open_page().text("h1") == "Home"


def test_web_help_in_setup(open_page):
    page = open_page()
    page.js("App.set({installed: false})")
    page.click("[data-key=setup-web]")
    until(lambda: store.settings()["web_help"] == "off")
    page.click("[data-key=setup-web]")
    until(lambda: store.settings()["web_help"] == "parallel")


def test_permissions(open_page):
    store.save("ready", True)
    store.set_permission("Notepad", "allow")
    page = open_page()
    page.js("App.go('permissions')")
    for answer in ("never", "ask", "allow", "never"):
        page.click(f"[data-key=perm-Notepad-{answer}]")
        until(lambda: store.permission("Notepad") == answer)
    again = open_page()
    again.js("App.go('permissions')")
    assert again.js("document.querySelector('[data-key=perm-Notepad-never]').checked")


@pytest.fixture
def activity(open_page, monkeypatch, tmp_path):
    store.save("ready", True)
    for number, status in enumerate(("done", "stopped", "failed"), 1):
        store.add_run({"id": str(number), "at": "2026-12-23T10:00:00-06:00", "task": f"task {number}", "status": status, "message": "", "seconds": 1, "device": "", "steps": [{"title": "Used it", "app": f"App{number}", "at": 1}]})
    monkeypatch.setattr(actions, "personal_folders", lambda: {"downloads": tmp_path})
    page = open_page()
    page.js("App.go('activity')")
    return page


def test_search_and_filters(activity):
    rows = "[...document.querySelectorAll('.run-task')].map((node) => node.innerText)"
    assert activity.js(rows) == ["task 3", "task 2", "task 1"]
    activity.click("[data-key=filter-stopped]")
    assert activity.js(rows) == ["task 2"]
    activity.click("[data-key=filter-all]")
    activity.js("(() => { const box = document.querySelector('[data-key=search]'); box.focus(); box.value = 'app3'; box.dispatchEvent(new Event('input')); })()")
    assert activity.js(rows) == ["task 3"]
    activity.click("[data-key=filter-done]")
    assert "No matching tasks" in activity.text()
    activity.click(".empty .btn")
    assert len(activity.js(rows)) == 3


def test_export_and_delete_history(activity, open_page, tmp_path):
    activity.click("[data-key=export]")
    activity.wait("document.querySelector('.notice')")
    assert activity.text(".notice strong") == "Saved caret-history.json in Downloads."
    assert len(json.loads((tmp_path / "caret-history.json").read_text(encoding="utf-8"))["runs"]) == 3
    focused = "document.activeElement.dataset.key"
    activity.click("[data-key=delete]")
    assert activity.js(focused) == "delete-cancel" and len(store.history()) == 3
    activity.click("[data-key=delete-cancel]")
    assert activity.js(focused) == "delete" and len(store.history()) == 3 and activity.js("document.querySelector('[data-key=delete-on]')") is None
    activity.click("[data-key=delete]")
    activity.click("[data-key=delete-on]")
    activity.wait("!App.state.runs.length")
    assert store.history() == [] and open_page().js("App.state.runs.length") == 0


def test_a_failed_export_says_so(activity, tmp_path, monkeypatch):
    monkeypatch.setattr(actions, "personal_folders", lambda: {"downloads": tmp_path / "gone"})
    activity.click(".page-head .btn")
    activity.wait("document.querySelector('.notice')")
    assert "couldn't be saved" in activity.text(".notice")


def test_graphics_card(open_page, monkeypatch):
    store.save("ready", True)
    page, used = open_page(), []
    models.FOLDER.mkdir()
    models.RECOMMENDED.path.write_bytes(b"abc")

    class Model:
        model, runs_on, running = models.RECOMMENDED.path, "", True
        start = close = lambda self: None
    monkeypatch.setattr(models, "load", lambda source, device, job: used.append(device) or Model())
    page.js("App.go('models')")
    for expected in ("auto", None, "auto", None):
        page.api._engine.decide()
        assert used[-1] == expected
        page.click("[data-key=gpu]")
        time.sleep(0.1)
        page.api._worker.submit(int).result()  # the old model has closed
    assert store.settings()["gpu"] and page.click("[data-key=gpu]") is None
    until(lambda: not store.settings()["gpu"])
    assert open_page().api._engine.device is None


@pytest.fixture
def shop(open_page, monkeypatch):
    """The Models page, with one pretend model on Hugging Face. `right` is how well it does in the quick check."""
    store.save("ready", True)
    source = models.Source("maker/model", "r", "m.gguf", 3, "abc", "mit")
    monkeypatch.setattr(models, "preview", lambda name, job: models.Preview([source], "maker", "", 7, 1, 1, "2026-01-01", "", "") if name == "maker/model" else (_ for _ in ()).throw(models.ModelError("No such model.")))
    monkeypatch.setattr(runtime, "find_gpu", lambda size: ("Vulkan1", "Test card"))
    monkeypatch.setattr(models, "room", lambda source: "Test card")
    monkeypatch.setattr(models, "load", lambda *_: contextlib.nullcontext())

    def download(source, progress):
        progress(1, 3)
        source.path.parent.mkdir(parents=True, exist_ok=True)
        source.path.write_bytes(b"abc")
    monkeypatch.setattr(models, "download", download)
    page = open_page()
    page.right = 5
    for check in ("check", "check_steps"):
        monkeypatch.setattr(models, check, lambda model: models.Report(page.right, 5, 0.1))
    page.js("App.go('models')")
    page.source = source
    return page


def look_up(page, name, job="write"):
    page.js(f"(() => {{ const box = document.querySelector('[data-key=add-{job}]'); box.focus(); box.value = {name!r}; }})()")
    page.click(f"[data-key=look-{job}]")
    page.wait(f"App.state.found.{job} && !App.state.found.{job}.looking")


def test_look_up_download_use_and_remove_a_model(shop, open_page):
    look_up(shop, "maker/none")
    assert "No such model." in shop.text(".model-error")
    look_up(shop, "maker/model")
    assert "Fits on your Test card" in shop.text(".model-card")
    shop.click("[aria-label='Close preview']")
    assert shop.js("document.querySelector('.model-card')") is None
    look_up(shop, "maker/model")
    shop.click("[data-key=get-write]")
    shop.wait("App.state.checked?.good && !App.state.job")
    assert models.chosen("write") == shop.source and models.chosen("decide") == models.RECOMMENDED
    assert "Now using maker/model" in shop.text()
    again = open_page()
    again.js("App.go('models')")
    assert again.js("App.state.models.find((model) => model.used && model.job === 'write').name") == "maker/model"
    again.click(".row-buttons .btn-danger")
    until(lambda: not shop.source.path.exists())
    assert models.chosen("write") == models.PLANNER


def test_the_models_page_can_switch_speech_models(open_page):
    store.save("ready", True)
    listen.SMALLER.folder.mkdir(parents=True)
    for name in listen.SMALLER.files:
        (listen.SMALLER.folder / name).write_text("x")
    page = open_page()
    page.js("App.go('models')")
    page.wait("document.body.innerText.includes('Parakeet CTC 110M')")
    assert "in memory" in page.text().lower()
    page.click("[data-key=use-speech-parakeet-110m]")
    page.wait("App.state.speeches.find((model) => model.id === 'parakeet-110m').used && !App.state.job")
    assert store.settings()["speech_model"] == "parakeet-110m"
    page.js("App.go('settings')")
    assert "in memory" in page.text().lower()


def test_a_model_that_does_badly_is_used_only_when_asked(shop):
    shop.right = 0
    look_up(shop, "maker/model")
    shop.click("[data-key=get-write]")
    shop.wait("App.state.checked && !App.state.job")
    assert models.chosen("write") == models.PLANNER
    shop.click(".notice-warn .btn")
    until(lambda: models.chosen("write") == shop.source)


def test_download_progress_leaves_the_controls_alone(shop):
    """A redraw closes an open list and loses a click that is half way, and downloads report four times a second."""
    shop.api._push(job={"title": "Downloading", "done": 1e9, "total": 4e9})
    for page in ("settings", "models"):
        shop.js(f"App.go('{page}'); window.kept = document.querySelector('select, .row input'); 0")
        shop.api._push(job={"title": "Downloading", "done": 2e9, "total": 4e9})
        assert shop.js("kept.isConnected")
    assert "2.00 of 4.00 GB" in shop.text(".job")


def test_notices(settings):
    settings.api._push(keyProblems=["open_keys"], page="home")
    settings.click(".notice .btn")
    assert settings.text("h1") == "Settings" and "A shortcut isn't working" in settings.text(".notice")
    settings.api._push(jobError="The download stopped.", page="models")
    assert "The download stopped." in settings.text(".notice-error")
