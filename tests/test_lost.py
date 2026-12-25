"""When Caret can't tell which button is meant, it offers real ones, after a web search if nothing private can be in the words."""

import json

import pytest
from test_agent import ONLINE, WINDOW, Brain, desk, pc, web  # noqa: F401  (fixtures)
from test_progress import App, play  # noqa: F401
from test_progress import Brain as Player
from test_typed_answers import talk

from caret import agent, apps, lookup
from caret.agent import Typed
from caret.picker import Choice
from caret.screen import Window


class Guide(Brain):
    """A language model that suggests `names`, and remembers what it was shown."""

    def __init__(self, *names):
        super().__init__("nothing here", steps=["put this away"])
        self.reply["names"], self.shown = list(names), []

    def write(self):
        return type("Writer", (), {"write": lambda _, messages, shape, most=500, picture=b"", think=False, **options: self.shown.append(messages[-1]["content"]) or json.dumps(self.reply)})()


@pytest.fixture(autouse=True)
def lost(monkeypatch):
    monkeypatch.setattr(agent, "choose", lambda *_: Choice("absent"))


@pytest.fixture
def mail(monkeypatch):
    monkeypatch.setattr(apps, "load_apps", lambda: (apps.App("Mail", "Mail"),))


def test_it_offers_buttons_that_are_on_screen_and_uses_the_one_picked(desk):  # noqa: F811
    result, (asked,), _ = talk("put this away", Guide("Archive", "Made up", "Password"), "click Archive", window=WINDOW)
    assert asked.answers == [("click Archive", "Archive")] and asked.box and "Is it one of these" in asked.title
    assert result.status == "done" and desk == ["Archive"]


@pytest.mark.parametrize("answer", ["archive", "the archive one"])
def test_the_name_can_be_typed_too(desk, answer):  # noqa: F811
    assert talk("put this away", Guide("Archive", "Send"), Typed(answer), window=WINDOW)[0].status == "done" and desk == ["Archive"]


def test_a_risky_button_still_needs_a_yes(desk):  # noqa: F811
    result, asked, _ = talk("put this away", Guide("Send"), "click Send", "no", window=WINDOW)
    assert asked[1].title == "Press “Send”?" and result.status == "stopped" and desk == []


def test_the_web_is_asked_first_and_only_helps_to_choose(desk, web, mail):  # noqa: F811
    brain = Guide("Archive")
    _, (asked,), told = talk("put this away", brain, "no", window=WINDOW, **ONLINE)
    assert web == [("how to put this away in Mail", "parallel")] and told[0][0] == "Searched the web for “how to put this away in Mail” with Parallel"
    assert "Found on the web" in brain.shown[-1] and asked.facts == [("You said", "put this away")] and desk == []


@pytest.mark.parametrize("request_text, options", [
    ("put this away", {}), ("put this away", {"ask_search": True, **ONLINE}), ("click the divorce thing", ONLINE), ("click the chat with priya", ONLINE), ("click my notes", ONLINE)])
def test_nothing_is_sent_when_it_is_off_or_could_be_private(desk, web, mail, request_text, options):  # noqa: F811
    _, (asked,), _ = talk(request_text, Guide("Archive"), "no", window=WINDOW, **options)
    assert web == [] and asked.answers[0] == ("click Archive", "Archive")


def test_an_app_caret_does_not_know_is_not_named_online(desk, pc, web):  # noqa: F811
    talk("put this away", Guide("Archive"), "no", window=WINDOW, **ONLINE)
    assert web == []


def test_everyday_words():
    assert all(map(lookup.everyday, ["make it black and white", "put page numbers at the bottom", "stop the top row from moving", "Snooze this"]))
    assert not any(map(lookup.everyday, ["", "email sam", "delete invoice.pdf", "open 4155550123", "add a note about my results", " ".join(["the"] * 11)]))


def test_a_known_website_is_named_instead_of_the_browser(monkeypatch):
    monkeypatch.setattr(agent.screen, "app_ids", lambda window: ([], ""))
    monkeypatch.setattr(apps, "load_apps", lambda: (apps.App("Google Chrome", "Chrome"),))
    monkeypatch.setattr(agent, "app_names", lambda window: ["Google Chrome"])
    assert agent.place(Window(1, "Inbox (3) - sam@example.com - Gmail - Google Chrome", "chrome.exe", 1)) == "Gmail"
    assert agent.place(Window(1, "Sam's divorce - lawyers.example - Google Chrome", "chrome.exe", 1)) == "Google Chrome"


def test_a_task_that_gets_stuck_offers_buttons_and_carries_on(play, monkeypatch):  # noqa: F811
    monkeypatch.undo()
    monkeypatch.setattr(agent.planner, "likely", lambda model, task, window, names, found=(): [name for name in names if name == "Help"])
    app = App(["Oval", "Help"], {"Help": ["Shuffle"]})
    brain = Player(["Oval"], finished=lambda state: "Help" in state["done so far"][-1])
    result, asked = play(app, brain, ["click Help"])
    assert asked[0].answers == [("click Help", "Try “Help”")] and result.status == "done" and app.pressed == ["Oval", "Help"]
