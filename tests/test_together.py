"""Features that meet in one task: Never, super user mode, longer tasks, drawing and typed answers."""

import threading

import pytest
from test_agent import FOUND, ONLINE, WINDOW, Brain, desk, pc, web  # noqa: F401
from test_drawing import PAINT, paint  # noqa: F401
from test_progress import App, play  # noqa: F401
from test_progress import Brain as Player
from test_typed_answers import Thinker, talk

from caret import __main__ as terminal
from caret import actions, agent, apps, store
from caret.agent import Task, Typed
from caret.app import Api
from caret.picker import Choice

MANY = {f"b{n}": [f"b{n + 1}"] for n in range(200)}


def go(request, window=None, brain=None, ask=lambda question: "no", permission=store.permission, **options):
    told = []
    task = Task(request, window, brain or Brain(), lambda title, *_: told.append(title), ask, permission, store.set_permission, threading.Event(), **options)
    return task, told


# Never and super user mode, in longer tasks and drawings ------------------------


@pytest.mark.parametrize("super_user", [False, True])
def test_never_covers_paint(paint, monkeypatch, super_user):  # noqa: F811
    opened = []
    monkeypatch.setattr(apps, "load_apps", lambda: (apps.App("Paint", "shell:AppsFolder\\p"),))
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": opened.append(target))
    monkeypatch.setattr(agent.screen, "app_ids", lambda window: (["p"], ""))
    store.set_permission("Paint", "never")
    for window in (None, PAINT):
        assert go("draw a duck", window, super_user=lambda: super_user)[0].run().message == apps.NEVER.format("Paint")
    assert paint == opened == []


def test_a_drawing_asks_again_when_super_user_mode_went_off_while_it_was_worked_out(paint, monkeypatch):  # noqa: F811
    on, asked = [True], []
    monkeypatch.setattr(agent.drawing, "plan", lambda *_: on.clear() or agent.drawing.known("duck"))
    task, _ = go("draw my boss", PAINT, ask=lambda question: asked.append(question.title) or "no", permission=lambda *_: "ask", super_user=lambda: bool(on))
    assert task.run().status == "stopped" and asked == ["Let Caret use Mspaint?"] and paint == []


@pytest.mark.parametrize("second", [("click", "Two"), ("scroll", "down"), ("back", ""), ("type", "shuffle")])
@pytest.mark.parametrize("change", ["off", "never"])
def test_every_action_in_a_longer_task_checks_again(play, monkeypatch, second, change):  # noqa: F811
    """Super user mode goes off, or the app is set to Never, after the first click."""
    on, app = [True], App(["One"], {"One": ["Two", "x"]})
    monkeypatch.setattr(Task, "_field", lambda *_: agent.Control("Edit", "Box"))
    monkeypatch.setattr(agent.hands, "fill", lambda window, control, text: app.pressed.append(text))
    permission = lambda self, window: "Player" if change == "never" and not on else ""  # noqa: E731
    monkeypatch.setattr(Task, "_never", permission)
    monkeypatch.setattr(App, "click", lambda self, window, control, click=App.click: (click(self, window, control), on.clear()))
    run = Task._run

    def ask_first(self):
        self.permission = lambda *_: "ask"
        return run(self)
    monkeypatch.setattr(Task, "_run", ask_first)
    result, asked = play(app, Player(["One"], [second]), ["no"], super_user=lambda: bool(on))
    assert app.pressed == ["One"]
    if change == "off":
        assert result.status == "stopped" and [question.title for question in asked] == ["Let Caret use Player?"]
    else:
        assert result.message == apps.NEVER.format("Player") and asked == []


def test_try_another_way_still_asks_about_a_risky_button(play):  # noqa: F811
    app = App(["Oval", "Line", "Delete all"])
    result, asked = play(app, Player(["Oval", "Line", "Delete all"]), ["again", "no"])
    assert [question.title for question in asked] == ["Nothing I tried changed what's on screen.", "Press “Delete all”?"]
    assert result.status == "stopped" and "Delete all" not in app.pressed and not any(question.box for question in asked)


def test_super_user_mode_does_not_skip_the_check_in(play):  # noqa: F811
    app = App(["b0"], MANY)
    result, asked = play(app, Player(["b0"], [("click", f"b{n}") for n in range(1, 2 * agent.MOST_ACTIONS)]), ["again", "no"], super_user=lambda: True)
    assert len(app.pressed) == 2 * agent.MOST_ACTIONS and result.status == "failed"
    assert [question.title for question in asked] == ["This is taking many steps, so I'm checking with you first."] * 2


def test_help_online_does_not_open_a_blocked_browser(play, monkeypatch):  # noqa: F811
    opened = []
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": opened.append(target))
    monkeypatch.setattr(actions.apps, "opens_in", lambda target: ["Google Chrome"])
    store.set_permission("Google Chrome", "never")
    result, _ = play(App(["Oval"]), Player(["Oval"]), ["online"], web_help="parallel")
    assert result.message == apps.NEVER.format("Google Chrome") and opened == []


# Typed answers -------------------------------------------------------------------


def test_not_sure_which_item_asks_with_a_box(desk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent, "choose", lambda *_: Choice("ask"))
    result, (asked,), _ = talk("put this away", Brain("nothing here", steps=["put this away"]), Typed("Archive"), window=WINDOW)
    assert asked.box and "not sure which item" in asked.title and result.status == "done" and desk == ["Archive"]


def test_what_the_user_chose_is_not_called_done_without_asking(desk, pc, web, monkeypatch):  # noqa: F811
    """Super user mode skipped the question about the app, and then the user was asked something else."""
    monkeypatch.setattr(agent, "choose", lambda *_: Choice("absent"))
    result, _, told = talk("put this away", Brain("nothing here", steps=["put this away"]), "browser", window=WINDOW, permission="ask", super_user=lambda: True, **ONLINE)
    assert result.status == "failed" and len(pc) == 1 and [title for title, *_ in told] == ["Searched the web for “how to put this away in Mail”"]


def test_a_description_is_looked_up_and_never_opens_the_browser_by_itself(desk, pc, web):  # noqa: F811
    brain = Thinker(answers=["search google for DaVinci Resolve video editor"], question="Did you mean DaVinci Resolve?")
    result, asked, _ = talk("open davinci", brain, Typed("the video editor"), "no", **ONLINE)
    assert web == [("davinci", "parallel")] and pc == [] and result.status in {"stopped", "failed"}
    assert any(wanted == "request" and "the video editor" in text for wanted, text in brain.asked)
    talk("open davinci", brain, Typed("the video editor"), "search google for DaVinci Resolve video editor", **ONLINE)
    assert pc == ["https://google.com/search?q=DaVinci+Resolve+video+editor"]  # they clicked this one


@pytest.mark.parametrize("request_text, options", [("open davinci", {}), ("open my journal", ONLINE)])
def test_a_description_without_web_help_opens_no_search(desk, pc, web, request_text, options):  # noqa: F811
    """Even when the model turns it into a search. With web help on, the name is still private."""
    search = "search google for the video editor"
    brain = Thinker("open the best video editor there is", {"open the best video editor there is": [search]}, answers=[search])
    result, asked, _ = talk(request_text, brain, Typed("the video editor"), Typed("the video editor"), **options)
    assert web == pc == [] and len(asked) == 2 and result.status == "failed"


def test_a_private_description_is_not_sent(desk, pc, web):  # noqa: F811
    result, asked, _ = talk("open davinci", Thinker(answers=["open Paint"]), Typed("the one with my tax plans"), "no", **ONLINE)
    assert web == [("davinci", "parallel")] and len(asked) == 2 and pc == [] and result.status == "stopped"


def test_a_search_they_ask_for_still_opens(desk, pc, web):  # noqa: F811
    talk("open davinci", Thinker(), Typed("google it"))
    assert pc == ["https://google.com/search?udm=50&q=davinci"] and web == []


def test_typed_answers_in_a_terminal(desk, pc, monkeypatch):  # noqa: F811
    monkeypatch.setattr(terminal.models, "Engine", lambda *_: type("Engine", (Brain,), {"close": lambda self: None})())
    monkeypatch.setattr("builtins.input", lambda _: "open Paint")
    store.save("web_help", "off")
    assert terminal.in_terminal("sort everything out") == 0 and pc == ["Paint"]


# The question card and the keyboard -------------------------------------------------


@pytest.fixture
def card(monkeypatch):
    """Asks a question in a pretend desktop. `front` is the window with the keyboard: 7 is the user's, 1 is Caret's."""
    api, now = Api(), {"front": 7, "input": 0.0}
    api._settings["voice_input"] = False  # showing the bar must not start the mic
    monkeypatch.setattr(api, "_push", lambda **_: None)
    monkeypatch.setattr(api, "_handle", lambda: 1)
    monkeypatch.setattr(api, "_place", lambda shape, focus=True: None)
    monkeypatch.setattr("caret.app._last_input", lambda: now["input"])
    monkeypatch.setattr("caret.app._bring_forward", lambda handle: now.update(front=handle))
    monkeypatch.setattr("caret.app.user32", type("User32", (), {"GetForegroundWindow": lambda self: now["front"], "SetForegroundWindow": lambda self, handle: now.update(front=handle)})())
    api._current, api._used = {"status": "working", "ask": None}, 100.0

    def ask(box=True):
        thread = threading.Thread(target=api._ask, args=(agent.Ask("Which?", [], [], box=box),))
        thread.start()
        while api._current["status"] != "asking":
            pass
        thread.join(0.05)
        return lambda: (api.answer("no"), thread.join(5))
    return api, now, ask


def test_a_question_takes_the_keyboard_only_when_nobody_is_using_it(card):
    api, now, ask = card
    now["input"] = 100.1  # letting go of Enter in the bar
    finish = ask()
    assert now["front"] == 1 and api._current["ask"]["guard"] > 0
    finish()
    assert now["front"] == 7  # and gives it back
    now["input"] = api._used + 3  # typing in another app since then
    finish = ask()
    assert now["front"] == 7 and api._current["ask"]["guard"] == 0
    api.show_bar()  # the shortcut
    assert now["front"] == 1
    finish()
    assert now["front"] == 7


def test_a_permission_question_never_takes_the_keyboard(card):
    api, now, ask = card
    finish = ask(box=False)
    api.show_bar()
    assert now["front"] == 7
    finish()
