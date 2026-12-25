"""Tasks that take several actions: carrying on, noticing when nothing changes, and stopping."""

import json
import threading

import pytest

from caret import actions, agent
from caret.agent import Task
from caret.screen import Control, Window

WINDOW = Window(1, "Player", "player.exe", 10)


class App:
    """A pretend app. `moves` maps a button to the controls shown after pressing it. Other buttons change nothing."""

    def __init__(self, first, moves=None):
        self.controls, self.moves, self.pressed = [Control("Button", name) for name in first], moves or {}, []

    def click(self, window, control):
        self.pressed.append(control.name)
        if control.name in self.moves:
            self.controls = [Control("Button", name) for name in self.moves[control.name]]


class Brain:
    """`picks` are the decision model's choices, `says` the language model's, and `finished` decides when the task is done."""

    def __init__(self, picks, says=(), finished=lambda state: False):
        self.picks, self.says, self.finished, self.told = list(picks), list(says), finished, []

    def decide(self):
        return self

    def write(self, messages=None, shape=None, most=500, picture=b"", think=False, **options):
        if messages is None:
            return self
        self.told.append(messages[-1]["content"])
        if shape and shape.get("required") == ["done"]:
            return json.dumps({"done": True})
        if shape and "steps" in shape.get("properties", {}):
            return json.dumps({"steps": []})
        action, what = self.says.pop(0) if self.says else ("stuck", "")
        return json.dumps({"action": action, "what": what})

    def yes(self, state, question):
        return float(self.finished(state)) if question is agent.FINISHED else 1.0

    def ask(self, state, question, options):
        pick = next((pick for pick in self.picks if any(f'"{pick}"' in option for option in options)), None)
        return [float(f'"{pick}"' in option if pick else index == len(options) - 2) for index, option in enumerate(options)]


@pytest.fixture
def play(monkeypatch):
    def play(app, brain, answers=(), request="shuffle this album", stop=None, **options):
        asked, answers = [], list(answers)
        monkeypatch.setattr(Window, "exists", True)
        monkeypatch.setattr(agent.screen, "read_controls", lambda window: app.controls)
        monkeypatch.setattr(agent.screen, "front_window", lambda: WINDOW)
        monkeypatch.setattr(agent.screen, "list_windows", lambda: [WINDOW])
        monkeypatch.setattr(agent.hands, "click", app.click)
        monkeypatch.setattr(agent.hands, "press", lambda window, keys: app.pressed.append(keys))
        monkeypatch.setattr(agent.hands, "wheel", lambda *args: None)
        monkeypatch.setattr(agent.screen, "photo", lambda *args, **kwargs: b"")
        monkeypatch.setattr(agent.hands, "focus", lambda window: None)
        monkeypatch.setattr(agent.time, "sleep", lambda seconds: None)
        monkeypatch.setattr(actions, "plan_with_model", lambda model, request: None)

        def ask(question):
            asked.append(question)
            return answers.pop(0)
        task = Task(request, WINDOW, brain, lambda *_: None, ask, lambda app: "allow", lambda *_: None, stop or threading.Event(), **options)
        task._steps = lambda: [request]
        return task.run(), asked
    return play


def test_the_language_model_carries_on_after_the_first_click(play):
    app = App(["Menu", "Queue"], {"Menu": ["Sound", "About"], "Sound": ["Louder", "Quieter"], "Louder": ["Louder", "Quieter", "80%"]})
    brain = Brain(["Menu"], [("click", "Sound"), ("click", 'Button "Louder"')], lambda state: "Louder" in state["done so far"][-1])
    result, asked = play(app, brain)
    assert (result.status, app.pressed, asked) == ("done", ["Menu", "Sound", "Louder"], [])
    told = [text for text in brain.told if text.startswith("Task:")]
    assert any("Used Button" in text and "Louder" in text for text in told)  # it sees what was done, and what is on screen now


def test_a_stuck_task_tries_one_other_way_and_then_asks(play):
    app = App(["Oval", "Line", "Save", "Help"])
    brain = Brain(["Oval", "Line", "Help"], [("click", "Oval")] * 9)  # it keeps suggesting what didn't work
    result, asked = play(app, brain, ["no"])
    assert app.pressed == ["Oval", "Line"]  # never the same one twice
    assert result.status == "failed" and "shuffle this album" in result.message and "Used “Oval”" in result.message
    assert [question.title for question in asked] == ["Nothing I tried changed what's on screen."] and asked[0].answers == [("again", "Try another way")]


def test_trying_again_uses_something_new_and_ends_when_nothing_is_left(play):
    app = App(["Oval", "Line", "Help"])
    result, asked = play(app, Brain(["Oval", "Line", "Help"]), ["again"], web_help="off")
    assert app.pressed == ["Oval", "Line", "Help"] and result.status == "failed" and len(asked) == 1


def test_a_menu_can_be_used_again_after_the_screen_changes(play):
    app = App(["Menu"], {"Menu": ["Standard", "Scientific"], "Standard": ["Menu"], "Scientific": ["Menu", "sin"]})
    brain = Brain(["Menu"], [("click", "Standard"), ("click", "Menu"), ("click", "Scientific")], lambda state: "Scientific" in state["done so far"][-1])
    result, asked = play(app, brain, request="switch to scientific mode")
    assert result.status == "done" and app.pressed == ["Menu", "Standard", "Menu", "Scientific"] and asked == []


def test_going_back_and_forth_is_not_progress(play):
    app = App(["One", "x"], {"One": ["Two", "y"], "Two": ["One", "x"]})
    result, asked = play(app, Brain(["One"], [("click", "Two"), ("click", "One")]), ["no"])
    assert app.pressed[:2] == ["One", "Two"] and result.status == "failed"


def test_many_steps_ask_before_carrying_on(play, monkeypatch):
    monkeypatch.setattr(agent, "MOST_ACTIONS", 2)
    app = App(["b0"], {f"b{n}": [f"b{n + 1}"] for n in range(9)})
    brain = Brain(["b0"], [("click", f"b{n}") for n in range(1, 9)], lambda state: "b4" in state["done so far"][-1])
    result, asked = play(app, brain, ["again", "again"])
    assert result.status == "done" and app.pressed == ["b0", "b1", "b2", "b3", "b4"] and asked[0].answers[0] == ("again", "Keep going")


def test_time_waiting_for_the_user_does_not_count(play, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(agent.time, "monotonic", lambda: clock.__setitem__(0, clock[0] + 0.5) or clock[0])
    task = Task("x", WINDOW, Brain([]), lambda *_: None, lambda question: clock.__setitem__(0, clock[0] + 500) or "yes", lambda app: "allow", lambda *_: None, threading.Event())
    before = task._worked()
    task._approve("Go on?", [])
    assert task._worked() - before < 5 and task.waited >= 500


def test_risky_buttons_and_made_up_words_are_still_checked(play):
    app = App(["Menu"], {"Menu": ["Delete all", "x"]})
    result, asked = play(app, Brain(["Menu"], [("click", "Delete all")]), ["no"])
    assert result.status == "stopped" and app.pressed == ["Menu"] and asked[0].title == "Press “Delete all”?"
    app = App(["Menu"], {"Menu": ["x"]})
    app.moves["Menu"] = ["x", "y"]
    result, _ = play(app, Brain(["Menu"], [("type", "my password is 1234")]), ["no"])
    assert result.status == "failed" and app.pressed == ["Menu"]  # words the user never said


def test_help_online_is_offered_and_shows_what_is_sent(play, monkeypatch):
    opened = []
    monkeypatch.setattr(actions, "web_search", lambda words: actions.Plan("s", lambda: opened.append(words)))
    result, asked = play(App(["Oval"]), Brain(["Oval"]), ["online"], web_help="parallel")
    assert opened == ["how to shuffle this album in Player"] and ("Words to search", opened[0]) in asked[0].facts and "web search" in result.message


def test_stop_works_between_actions(play):
    stop = threading.Event()
    app = App(["One"], {"One": ["Two"], "Two": ["Three"]})
    brain = Brain(["One"], [("click", "Two"), ("click", "Three")], lambda state: stop.set() or False)
    result, _ = play(app, brain, stop=stop)
    assert result.status == "stopped" and app.pressed == ["One"]
