"""A question gets an answer from what is on screen, and never turns into clicking, typing or a private search."""

import json

import pytest
from test_agent import WINDOW, desk, pc  # noqa: F401  (fixtures)
from test_typed_answers import talk

from caret import actions, agent, planner
from caret.screen import Window

LINES = ['ListItem "Dentist, Friday at 3 pm"', "Your bill is $84.20"]


class Reader:
    """A language model that answers `reply`, and otherwise suggests `steps`."""

    def __init__(self, reply="", steps=()):
        self.reply, self.steps, self.shown = reply, list(steps), []

    def write(self):
        def write(_, messages, shape, most=500, picture=b"", think=False, **options):
            self.shown.append(messages[-1]["content"])
            return json.dumps({"found": bool(self.reply), "wrong": bool(self.reply), "problem": LINES[1] if self.reply else "", "answer": self.reply} if "answer" in shape["required"] else {"steps": self.steps})
        return type("Writer", (), {"write": write})()

    def decide(self):
        return None


@pytest.fixture(autouse=True)
def text(monkeypatch):
    read = []
    monkeypatch.setattr(agent.screen, "read_text", lambda window, only_page=False: read.append(window.title) or LINES)
    return read


@pytest.mark.parametrize("request_text", ["what am I looking at", "When is my dentist appointment?", "how much is the bill", "what does this mean", "summarize this", "can you tell me who wrote this", "did anna write to me"])
def test_a_question_is_answered_and_nothing_else_happens(desk, pc, request_text):  # noqa: F811
    brain = Reader("Friday at 3 pm.", ["type hello"])
    result, asked, told = talk(request_text, brain, window=WINDOW)
    assert (result.status, result.message, result.answer) == ("done", "Friday at 3 pm.", True) and desk == pc == asked == []
    assert LINES[1] in brain.shown[0] and told == [("Read Mail to answer you", "Mail", "\n".join(LINES))]


@pytest.mark.parametrize("steps", [["type what am i looking at"], ["click Archive"], ["press enter"], ["delete notes.txt"], ["turn on dark mode"], ["search google for my results"], []])
def test_without_an_answer_a_question_never_acts_on_the_app(desk, pc, steps):  # noqa: F811
    result, asked, _ = talk("what are my results", Reader("", steps), window=WINDOW)
    assert result.status == "done" and result.answer and "can't see the answer in Mail" in result.message and desk == pc == asked == []


def test_a_question_about_the_world_still_opens_a_search(desk, pc):  # noqa: F811
    result, _, _ = talk("who won the world cup", Reader("", ["search google for world cup winner"]), window=WINDOW)
    assert result.status == "done" and not result.answer and len(pc) == 1 and "world+cup" in pc[0] and desk == []


def test_a_question_about_the_computer_still_opens_its_settings(desk, pc):  # noqa: F811
    result, _, _ = talk("is my computer up to date", Reader("", ["open windows update settings"]), window=WINDOW)
    assert result.status == "done" and not result.answer and len(pc) == 1 and desk == []


def test_an_app_that_is_off_limits_is_never_read(desk, pc, text):  # noqa: F811
    for window, options in ((Window(1, "Vault", "1Password.exe", 1), {}), (WINDOW, {"permission": "never"})):
        result, _, _ = talk("what is this", Reader("secret"), window=window, **options)
        assert "secret" not in result.message and "I can't answer that" in result.message and text == []


def test_a_new_app_is_asked_about_before_it_is_read(desk, text):  # noqa: F811
    result, (asked,), _ = talk("what is this", Reader("A page."), "no", window=WINDOW, permission="ask")
    assert asked.title == "Let Caret use Mail?" and result.status == "stopped" and text == []
    assert talk("what is this", Reader("A page."), "once", window=WINDOW, permission="ask")[0].message == "A page."


VAGUE = ["this isn't working", "it’s broken", "ugh, it won't load", "hmm", "??", "i'm stuck", "i dont get it", "help me with this", "can you fix this", "fix it", "now what", "nothing works", "this page is confusing", "what"]


@pytest.mark.parametrize("request_text", VAGUE)
def test_a_vague_message_gets_a_written_reply_and_nothing_is_touched(desk, pc, request_text):  # noqa: F811
    brain = Reader("The printer is out of paper. Add some, then try again.", ["press enter"])
    result, asked, _ = talk(request_text, brain, window=WINDOW)
    assert result.status == "done" and result.answer and "out of paper" in result.message and desk == pc == asked == []
    assert len(brain.shown) == 1


def test_when_nothing_is_wrong_it_asks_what_they_wanted(desk, pc):  # noqa: F811
    result, asked, _ = talk("this isn't working", Reader("", ["press enter"]), window=WINDOW)
    assert result.answer and "don't see anything wrong" in result.message and "What were you trying to do?" in result.message and desk == pc == asked == []


def test_a_problem_that_is_not_on_screen_is_ignored():
    class Inventing:
        def write(self, _, shape, most=500, picture=b"", think=False, **options):
            return json.dumps({"wrong": True, "problem": "Your disk has failed", "answer": "Buy a new disk."})
    assert planner.answer(Inventing(), "this isn't working", "Mail", LINES) == ""


def test_a_vague_message_without_a_window_asks_for_one(desk, pc):  # noqa: F811
    result, _, _ = talk("this isn't working", Reader("", ["press enter"]), window=None)
    assert result.answer and "Open the one you mean" in result.message and desk == pc == []


@pytest.mark.parametrize("request_text", ["hi", "Hello there!", "thanks", "ok thank you", "help", "what can you do?", "who are you", "never mind"])
def test_small_talk_gets_a_reply_without_reading_anything(desk, pc, text, request_text):  # noqa: F811
    brain = Reader("From the window.")
    result, asked, told = talk(request_text, brain, window=WINDOW, permission="ask")
    assert result.status == "done" and result.answer and result.message and desk == pc == asked == told == brain.shown == text == []


@pytest.mark.parametrize("request_text", ["wifi isn't working", "my sound is broken", "fix my wifi", "help me open paint", "what's the weather", "hey open paint", "nothing personal, open mail", "thanksgiving recipes", "next", "i'm lost in the woods"])
def test_a_message_that_names_something_is_not_vague(request_text):
    assert not planner.stuck(request_text) and not planner.small_talk(request_text)


def test_only_a_question_about_the_window_is_always_answered():
    class Unsure:
        def write(self, _, shape, most=500, picture=b"", think=False, **options):
            return json.dumps({"found": False, "answer": "A guess."} if "found" in shape["required"] else {"answer": "An error."})
    for question, reply in (("what does this mean", "An error."), ("what should i do here", "An error."), ("who won the world cup", ""), ("when is my flight", ""), ("who is this from", "")):
        assert planner.answer(Unsure(), question, "Setup", LINES) == reply
    assert planner.answer(Unsure(), "what does this mean", "Setup", []) == ""  # nothing could be read


@pytest.mark.parametrize("request_text", ["what is 600 divided by 4?", "click Reply", "open my email", "how do i turn on dark mode", "summarize this and press enter", "show me the first one", "whatsapp"])
def test_requests_are_not_questions(monkeypatch, request_text):
    monkeypatch.setattr(actions, "personal_folders", lambda: {})
    assert not agent.Task(request_text, WINDOW, None, None, None, None, None, None)._is_question()
