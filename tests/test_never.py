"""An app set to Never is not opened, switched to, closed or used, with super user mode on or off."""

import threading

import pytest
from test_agent import WINDOW, Brain, desk  # noqa: F401

from caret import actions, agent, apps, screen, store
from caret.agent import Task
from caret.app import Api
from caret.screen import Window

SHELL = "shell:AppsFolder\\"
CHROME, PAINT, CALCULATOR = "Chrome", "Microsoft.Paint_8wekyb3d8bbwe!App", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"
INSTALLED = (apps.App("Google Chrome", SHELL + CHROME, r"C:\Chrome\chrome.exe"), apps.App("Paint", SHELL + PAINT), apps.App("Calculator", SHELL + CALCULATOR),
             apps.App("File Explorer", SHELL + "Microsoft.Windows.Explorer"), apps.App("Kit", SHELL + "Kit", r"C:\Windows\explorer.exe"), apps.App("Blender 5.3", SHELL + "b", r"C:\Blender\blender-launcher.exe"),
             apps.App("GitHub Desktop", SHELL + "g", r"C:\GitHub\Update.exe"), apps.App("Git CMD", SHELL + "c", r"C:\Windows\cmd.exe"), apps.App("Notepad", SHELL + "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"))
OPENS = {(21, "https"): CHROME, (2, "https"): r"C:\Chrome\chrome.exe", (21, ".png"): PAINT, (2, ".zzz"): r"C:\Windows\OpenWith.exe"}


@pytest.fixture(autouse=True)
def pc(monkeypatch, tmp_path):
    """A PC with these apps. Opening something only adds it to a list."""
    opened = []
    monkeypatch.setattr(apps, "load_apps", lambda: INSTALLED)
    monkeypatch.setattr(apps, "_association", lambda what, kind: OPENS.get((what, kind), ""))
    monkeypatch.setattr(actions, "personal_folders", lambda: {"documents": tmp_path})
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": opened.append(target))
    monkeypatch.setattr(actions.subprocess, "Popen", lambda command: opened.append(command))
    (tmp_path / "sun.png").write_text("x")
    (tmp_path / "odd.zzz").write_text("x")
    return opened


@pytest.fixture(params=[False, True], ids=["asking", "super user"])
def do(request):
    def do(text, window=None, steps=()):
        asked = []
        task = Task(text, window, Brain("Archive", steps=steps), lambda *_: None, lambda question: asked.append(question.title) or "no", store.permission, store.set_permission, threading.Event(), super_user=lambda: request.param)
        return task.run(), asked
    return do


@pytest.mark.parametrize("text, app", [
    ("open Paint", "Paint"), ("switch to calculator", "Calculator"), ("open youtube", "Google Chrome"), ("open youtube in chrome", "Google Chrome"), ("search google for tea", "Google Chrome"),
    ("open sun.png", "Paint"), ("open documents", "File Explorer"), ("find sun.png", "File Explorer"),
])
def test_never_stops_opening(do, pc, text, app):
    store.set_permission(app, "never")
    result, asked = do(text)
    assert result.status == "failed" and result.message == apps.NEVER.format(app) and pc == asked == []


def test_other_apps_still_open(do, pc):
    store.set_permission("Paint", "never")
    assert do("open calculator")[0].status == "done" and do("open odd.zzz")[0].status == "done" and len(pc) == 2


def test_never_stops_using_and_closing(do, desk, monkeypatch):
    closed = []
    monkeypatch.setattr(agent.hands, "close", closed.append)
    store.set_permission("Mail", "never")
    for text in ("click Archive", "close this", "close Mail", "press enter"):
        result, asked = do(text, WINDOW)
        assert result.message == apps.NEVER.format("Mail") and asked == []
    assert desk == closed == []


def test_a_blocked_window_is_not_read_or_brought_forward(do, desk, monkeypatch):
    """A page can turn up in a browser other than the one Windows named."""
    touched, now = [], iter(range(0, 1000, 2))
    monkeypatch.setattr(agent.screen, "list_windows", lambda: [Window(5, "YouTube", "firefox.exe", 6)])
    monkeypatch.setattr(agent.screen, "front_window", lambda: None)
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: touched.append(window) or [])
    monkeypatch.setattr(agent.hands, "focus", touched.append)
    monkeypatch.setattr(agent.time, "monotonic", lambda: next(now))
    monkeypatch.setattr(agent.time, "sleep", lambda _: None)
    store.set_permission("Firefox", "never")
    result, _ = do("open youtube and click Archive", steps=["open youtube", "click Archive"])
    assert result.message == apps.NEVER.format("Firefox") and touched == []


def test_setting_never_during_a_task_works_at_once(desk):
    task = Task("x", WINDOW, Brain("Archive"), lambda *_: store.set_permission("Mail", "never"), lambda question: "once", store.permission, None, threading.Event())
    task._steps = lambda: ["click Archive", "click Archive"]
    assert task.run().message == apps.NEVER.format("Mail") and desk == ["Archive"]


@pytest.mark.parametrize("window, ids, path, name", [
    (Window(1, "Untitled - Paint", "mspaint.exe", 2), [PAINT], r"C:\WindowsApps\mspaint.exe", "Paint"), (Window(1, "Taschenrechner", "ApplicationFrameHost.exe", 2), [CALCULATOR], r"C:\Windows\ApplicationFrameHost.exe", "Calculator"),
    (Window(1, "Mail", "chrome.exe", 2), [], r"C:\Chrome\chrome.exe", "Google Chrome"), (Window(1, "Documents", "explorer.exe", 2), [], r"C:\Windows\explorer.exe", "File Explorer"),
    (Window(1, "Cube", "blender.exe", 2), [], r"C:\Blender\blender.exe", "Blender 5.3"), (Window(1, "Repo", "GitHubDesktop.exe", 2), [], r"C:\GitHub\app-3\GitHubDesktop.exe", "GitHub Desktop"),
    (Window(1, "Song", "player.exe", 2), [], r"C:\player.exe", "Player"),
])
def test_a_window_goes_by_its_start_menu_name(monkeypatch, window, ids, path, name):
    monkeypatch.setattr(screen, "app_ids", lambda window: (ids, path))
    assert agent.app_name(window) == name
    target = next((app.target for app in INSTALLED if app.name == name), None)
    assert target is None or apps.opens_in(target)[0] == name  # the same name when it's opened


def test_names_saved_by_earlier_versions_still_count():
    store.set_permission("Chrome", "allow")
    assert store.permission("Google Chrome", "Chrome") == "allow"
    store.set_permission("Google Chrome", "ask")
    assert store.permission("Google Chrome", "Chrome") == "ask"
    store.set_permission("Chrome", "never")
    assert store.permission("Google Chrome", "Chrome") == "never" and apps.never(apps.opens_in("chrome.exe")) == "Chrome"


def test_the_picker_offers_the_names_that_are_checked(monkeypatch):
    api = Api()
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    apps.load_apps.cache_clear = lambda: None  # the pretend list has nothing to clear
    api._look_at_apps()
    for name in api._apps:
        api.set_permission(name, "never")
        target = next(app.target for app in INSTALLED if app.name == name)
        assert apps.never(apps.opens_in(target)) == name
    assert Api()._settings["permissions"] == dict.fromkeys(api._apps, "never")  # and it survives a restart
