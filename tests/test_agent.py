import json
import threading

import pytest

from caret import actions, agent, apps
from caret.agent import Task, arithmetic, recipe
from caret.hands import HandsError, parse_keys
from caret.screen import Control, Window

WINDOW = Window(1, "Inbox - Mail", "mail.exe", 10)


@pytest.mark.parametrize("step, expected", [
    ("write buy milk", ("type", "buy milk", "")), ('type "hello there"', ("type", "hello there", "")), ("type Ada in the name field", ("type", "Ada", "name")),
    ("search for black holes", ("search", "black holes")), ("press ctrl+s", ("press", "ctrl+s")), ("press Enter", ("press", "Enter")),
    ("save it as groceries", ("save", "groceries")), ("save the drawing as sun", ("save", "sun")), ("save", ("save", "")),
    ("work out 45 times 12", ("sum", "45*12")), ("click Reply", None), ("put this message away", None), ('put "hi" in the subject field', ("type", "hi", "subject")), ("press the blue button", None),
    ("close this", ("close", "")), ("close the window", ("close", "")), ("close this tab", ("press", "ctrl+w")), ("quit Spotify", ("close", "Spotify")),
])
def test_known_steps_need_no_model(step, expected):
    assert recipe(step) == expected


def test_arithmetic():
    assert arithmetic("what is 600 divided by 4?") == "600/4"
    assert arithmetic("1,200 plus 3.5 minus 2") == "1200+3.5-2"
    assert arithmetic("type 3 apples") is None


def test_keys():
    assert parse_keys("Ctrl + Shift + S") == "{Ctrl}{Shift}s"
    for keys in ("win+r", "ctrl+{Enter}", "blue button"):
        with pytest.raises(HandsError):
            parse_keys(keys)


class Brain:
    """Picks the control called `pick`, says the task is finished after one click, and always splits a request into `steps`."""

    def __init__(self, pick="", steps=()):
        self.pick, self.steps = pick, steps

    def decide(self):
        return self

    def write(self):
        return type("Writer", (), {"write": lambda _, messages, shape: json.dumps({"steps": self.steps})})()

    def yes(self, state, question):
        return 1.0

    def ask(self, state, question, options):
        return [1.0 if f'"{self.pick}"' in option else 0.0 for option in options]


@pytest.fixture
def desk(monkeypatch):
    """A pretend desktop with one mail window."""
    clicked = []
    controls = [Control("Button", "Archive"), Control("Button", "Send"), Control("Edit", "Subject"), Control("Edit", "Password", password=True)]
    monkeypatch.setattr(Window, "exists", True)
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: controls)
    monkeypatch.setattr(agent.screen, "front_window", lambda: WINDOW)
    monkeypatch.setattr(agent.screen, "list_windows", lambda: [WINDOW])
    monkeypatch.setattr(agent.hands, "click", lambda window, control: clicked.append(control.name))
    monkeypatch.setattr(agent.hands, "fill", lambda window, control, text: clicked.append((control.name, text)))
    monkeypatch.setattr(agent.hands, "press", lambda window, keys: clicked.append(keys))
    monkeypatch.setattr(actions, "plan_with_model", lambda model, request: None)
    return clicked


def run(request, brain, answers=(), permission="allow", stop=None, window=WINDOW, **options):
    asked, answers = [], list(answers)

    def ask(question):
        asked.append(question.title)
        return answers.pop(0)
    task = Task(request, window, brain, lambda *_: None, ask, lambda app: permission, lambda *_: None, stop or threading.Event(), **options)
    return task.run(), asked


def test_safe_button_needs_no_approval(desk):
    result, asked = run("click Archive", Brain("Archive"))
    assert (result.status, desk, asked) == ("done", ["Archive"], [])


def test_sending_always_asks(desk):
    result, asked = run("click Send", Brain("Send"), ["no"])
    assert result.status == "stopped" and desk == [] and asked == ["Press “Send”?"]
    result, _ = run("click Send", Brain("Send"), ["yes"])
    assert result.status == "done" and desk == ["Send"]


def test_enter_after_typing_asks(desk):
    brain = Brain("Subject")
    result, asked = run('type "hi" in the subject field', brain)
    assert desk == [("Subject", "hi")] and not asked
    monkey = Task('type "hi" and press enter', WINDOW, brain, lambda *_: None, lambda question: "no", lambda app: "allow", lambda *_: None, threading.Event())
    monkey._steps = lambda: ['type "hi" in the subject field', "press enter"]
    assert monkey.run().status == "stopped" and "enter" not in desk


def test_app_permissions(desk):
    result, _ = run("click Archive", Brain("Archive"), permission="never")
    assert result.status == "failed" and "Never" in result.message and desk == []
    result, asked = run("click Archive", Brain("Archive"), ["no"], permission="ask")
    assert result.status == "stopped" and asked == ["Let Caret use Mail?"] and desk == []


@pytest.mark.parametrize("window", [Window(1, "Vault", "1Password.exe", 1), Window(1, "Windows PowerShell", "WindowsTerminal.exe", 1), Window(1, "cmd", "cmd.exe", 1)])
def test_some_apps_are_never_controlled(desk, window):
    result, _ = run("click Archive", Brain("Archive"), window=window)
    assert result.status == "failed" and "never controls" in result.message and desk == []


def test_stop_prevents_the_next_action(desk):
    stop = threading.Event()

    class Slow(Brain):
        def ask(self, *args):
            stop.set()  # the user presses Stop while the model is thinking
            return super().ask(*args)
    result, _ = run("put this message away", Slow("Archive"), stop=stop)
    assert result.status == "stopped" and desk == []


def test_language_model_cannot_add_its_own_words(desk):
    task = Task("open mail and say hi", WINDOW, Brain("Subject"), lambda *_: None, lambda question: "yes", lambda app: "allow", lambda *_: None, threading.Event())
    task._steps = lambda: ["type transfer the money in the subject field"]
    assert task.run().status == "failed" and desk == []


def test_unknown_app_is_explained(desk, monkeypatch):
    monkeypatch.setattr(actions, "resolve_app", lambda name: None)
    searched = []
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": searched.append(target))
    result, asked = run("open Zorbtastic", Brain(), ["no"])
    assert result.status == "failed" and "Zorbtastic" in result.message and asked == [result.message] and searched == []
    result, _ = run("open Zorbtastic", Brain(), ["search"])
    assert result.status == "failed" and searched == ["https://duckduckgo.com/?q=Zorbtastic"]


def test_duplicate_file_names_are_resolved_by_asking(desk, tmp_path, monkeypatch):
    folders = {"desktop": tmp_path / "Desktop", "documents": tmp_path / "Documents"}
    for folder in folders.values():
        folder.mkdir()
        (folder / "notes.txt").write_text(folder.name)
    monkeypatch.setattr(actions, "personal_folders", lambda: folders)
    wanted = str(folders["documents"] / "notes.txt")
    result, _ = run("rename notes.txt to ideas.txt", Brain(), [wanted])
    assert result.status == "done" and (folders["documents"] / "ideas.txt").exists() and (folders["desktop"] / "notes.txt").exists()
    result.undo[0]()
    assert (folders["documents"] / "notes.txt").exists()


@pytest.fixture
def pc(monkeypatch):
    """A PC with three apps, where opening things only makes a list."""
    installed = tuple(apps.App(name, name) for name in ("Notepad", "Paint", "Paint 3D"))
    opened = []
    monkeypatch.setattr(apps, "load_apps", lambda: installed)
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": opened.append(target))
    return opened


def test_vague_request_opens_the_best_app_without_asking(desk, pc):
    result, asked = run("something to draw with", Brain(steps=["open Paint"]))
    assert result.status == "done" and pc == ["Paint"] and asked == []


def test_a_guess_that_changes_something_asks_first(desk, pc, monkeypatch):
    monkeypatch.setattr(actions, "_theme", lambda dark: actions.Plan("Turn on dark mode", lambda: pc.append("dark") or actions.Done("Dark.")))
    result, asked = run("my eyes hurt", Brain(steps=["turn on dark mode"]), ["no"])
    assert result.status == "stopped" and asked == ["Turn on dark mode?"] and pc == []


def test_unclear_request_changes_nothing_and_offers_a_search(desk, pc):
    result, asked = run("tidy up and sort it all out", Brain(steps=[]), ["no"])
    assert result.status == "failed" and "not sure" in result.message and len(asked) == 1 and desk == pc == []


def test_closing_uses_the_named_window(desk, monkeypatch):
    other, closed = Window(2, "Song - Spotify", "spotify.exe", 11), []
    monkeypatch.setattr(agent.screen, "list_windows", lambda: [WINDOW, other])
    monkeypatch.setattr(agent.hands, "close", lambda window: (closed.append(window), monkeypatch.setattr(Window, "exists", False)))
    assert run("close Spotify", Brain())[0].status == "done" and closed == [other]


def test_made_up_commands_are_not_started(desk, pc):
    result, _ = run("make a picture", Brain(steps=["open Paint", "drag and drop the picture"]), ["no"], window=None)
    assert result.status == "failed" and pc == []
