"""When Caret asks what was meant, the user can answer in their own words."""

import json
import threading

import pytest
from test_agent import ONLINE, WINDOW, Brain, desk, pc, web  # noqa: F401  (fixtures)

from caret import actions, agent, memory, planner, store
from caret.agent import Ask, Task, Typed, fits, is_command, opening_with
from caret.app import Api
from caret.picker import Choice


class Thinker(Brain):
    """Like Brain, but `reworded` is what the model makes of an answer, and `plans` are the steps for each request."""

    def __init__(self, reworded="", plans=None, **options):
        super().__init__(**options)
        self.reworded, self.plans, self.asked = reworded, plans or {}, []

    def write(self):
        def write(_, messages, shape):
            wanted, text = shape["required"][0], messages[-1]["content"]
            self.asked.append((wanted, text))
            return json.dumps({"request": self.reworded} if wanted == "request" else {"steps": self.plans.get(text, [])} if wanted == "steps" else self.reply)
        return type("Writer", (), {"write": write})()


def talk(request, brain, *answers, window=None, permission="allow", **options):
    """Runs a request, and returns the result, the questions asked and what Activity shows."""
    asked, told, answers = [], [], list(answers)
    task = Task(request, window, brain, lambda *step: told.append(step), lambda question: asked.append(question) or answers.pop(0), lambda app: permission, lambda *_: None, threading.Event(), **options)
    return task.run(), asked, told


def test_every_question_about_meaning_has_a_box_and_no_permission_question_does(desk, pc, web):  # noqa: F811
    _, (asked,), _ = talk("open obs", Brain(answers=["search google for OBS Studio"]), "no", **ONLINE)
    assert asked.box and asked.no == "Cancel" and [label for _, label in asked.answers] == ["Search google for OBS Studio", "Search in my browser"]
    for request, options in (("click Send", {}), ("click Archive", {"permission": "ask"}), ("click Archive", {"every_step": True}), ("open obs", {"ask_search": True, **ONLINE})):
        _, (asked,), _ = talk(request, Brain("Archive"), "no", window=WINDOW, **options)
        assert not asked.box


def test_without_a_good_suggestion_there_is_only_the_question_and_the_box(desk, pc):  # noqa: F811
    result, (asked,), _ = talk("sort everything out", Brain(answers=["delete everything.txt"]), Typed("open Paint"))
    assert asked.answers == [] and asked.box and result.status == "done" and pc == ["Paint"]


def test_a_detail_completes_the_request(desk, pc, monkeypatch):  # noqa: F811
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": pc.append((target, arguments)))
    monkeypatch.setattr(planner, "split", lambda *_: (_ for _ in ()).throw(planner.Unsure("Not sure.")))
    result, asked, told = talk("open my email in chrome", Brain(), Typed("Gmail."), "yes")
    assert result.status == "done" and pc == [("chrome.exe", "https://mail.google.com")]
    assert told[0] == (f"You answered “Gmail.” to “{asked[0].title}”", "You", "")
    assert not asked[1].box and memory.lines() == ["My email is Gmail. Open it in Chrome."]


def test_the_model_joins_an_answer_that_is_not_a_name(desk, pc):  # noqa: F811
    brain = Thinker("something to paint with", {"something to paint with": ["open Paint"]})
    result, _, _ = talk("make it better", brain, Typed("the one I draw in"))
    assert result.status == "done" and pc == ["Paint"]
    assert ("request", "Request: make it better\nQuestion: Which one?\nAnswer: the one I draw in") in brain.asked


def test_a_new_request_replaces_the_old_one(desk, pc):  # noqa: F811
    assert talk("open obs and type hello", Thinker(plans={"open obs and type hello": ["open obs", "type hello"]}), Typed("just open Paint"))[0].status == "done"
    assert pc == ["Paint"] and desk == []


def test_without_just_the_rest_of_the_request_still_runs(desk, pc, monkeypatch):  # noqa: F811
    monkeypatch.setattr(Task, "_wait_for", lambda self, name, before: WINDOW)
    brain = Thinker(pick="Subject", plans={"open obs and type hello": ["open obs", "type hello"]})
    talk("open obs and type hello", brain, Typed("Notepad"))
    assert pc == ["Notepad"] and [text for _, text in desk] == ["hello"]


@pytest.mark.parametrize("answer", ["no", "Cancel", "never mind", "nevermind.", "nothing", "none of these", "stop"])
def test_changing_your_mind_stops(desk, pc, answer):  # noqa: F811
    result, asked, _ = talk("sort everything out", Brain(answers=["open Paint"]), Typed(answer))
    assert result.status == "stopped" and len(asked) == 1 and pc == []


@pytest.mark.parametrize("answer", ["search google for obs studio", "Search Google for OBS Studio", "yes", "obs studio"])
def test_words_that_match_a_suggestion_choose_it(desk, pc, web, answer):  # noqa: F811
    brain = Brain(answers=["search google for OBS Studio", "search youtube for OBS tutorial"], question="Did you mean OBS Studio?")
    result, asked, _ = talk("open obs", brain, Typed(answer), **ONLINE)
    assert result.status == "done" and len(asked) == 1 and pc == ["https://google.com/search?q=OBS+Studio"]


def test_look_it_up_searches_for_the_name(desk, pc, web):  # noqa: F811
    talk("open obs", Brain(answers=["search google for OBS Studio"]), Typed("just google it"), **ONLINE)
    assert pc == ["https://google.com/search?udm=50&q=obs"]


def test_there_is_one_follow_up_and_never_a_loop(desk, pc):  # noqa: F811
    result, asked, _ = talk("sort everything out", Thinker("the thing"), Typed("the thing"), Typed("you know"))
    assert result.status == "failed" and len(asked) == 2 and "did nothing" in result.message and pc == []
    result, asked, _ = talk("sort everything out", Thinker("the thing"), Typed("the thing"), Typed("open Paint"))
    assert result.status == "done" and len(asked) == 2 and pc == ["Paint"]


def test_typing_is_not_permission(desk, pc, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent, "choose", lambda *_: Choice("absent"))
    result, asked, _ = talk("put this away", Brain("nothing here"), Typed("Send"), "no", window=WINDOW)
    assert [question.title for question in asked[1:]] == ["Press “Send”?"] and not asked[1].box and result.status == "stopped" and desk == []
    monkeypatch.setattr(actions, "_theme", lambda dark: actions.Plan("Turn on dark mode", lambda: pc.append("dark") or actions.Done("Dark.")))
    result, asked, _ = talk("sort everything out", Thinker("turn on dark mode"), Typed("my eyes hurt"), "no")
    assert asked[1].title == "Turn on dark mode?" and result.status == "stopped" and pc == []


def test_lost_in_an_app_asks_for_the_name_of_the_button(desk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent, "choose", lambda *_: Choice("absent"))
    result, (asked,), _ = talk("put this away", Brain("nothing here"), Typed("the Archive button"), window=WINDOW)
    assert asked.answers == [] and "couldn't find that in Mail" in asked.title and result.status == "done" and desk == ["Archive"]


def test_the_model_cannot_add_to_what_was_said():
    def reword(answer):
        return planner.reword(type("Writer", (), {"write": lambda *_: json.dumps({"request": answer})})(), "sort it out", "What did you mean?", "my notes")
    assert reword("open my notes") == "open my notes"
    for added in ("delete my notes", "open notes.txt", "send my notes to sam@evil.com", ""):
        assert reword(added) == "sort it out, my notes"


def test_part_of_a_suggestion_is_not_enough_to_open_the_browser(desk, pc, web):  # noqa: F811
    brain = Brain(answers=["search google for OBS Studio", "search youtube for OBS tutorial"], question="Did you mean OBS Studio?")
    for options in (ONLINE, {}):
        assert len(talk("open obs", brain, Typed("the studio one"), "no", **options)[1]) == 2 and pc == []


def test_describing_a_looked_up_name_searches_for_both_without_the_model(desk, pc, web):  # noqa: F811
    brain = Thinker("something else", answers=["search google for OBS Studio"], question="Did you mean obs, the app that says turn on dark mode?")
    result, asked, _ = talk("open obs", brain, Typed("the other thing"), "no", **ONLINE)
    assert result.status == "stopped" and len(asked) == 2 and pc == [] and web == [("obs", "parallel"), ("obs other thing", "parallel")]
    assert not any(wanted == "request" for wanted, _ in brain.asked)


@pytest.fixture
def notes(tmp_path, monkeypatch):
    folders = {"desktop": tmp_path / "Desktop", "documents": tmp_path / "Documents"}
    for place in (folders["desktop"], folders["documents"], folders["documents"] / "Work"):
        place.mkdir()
        (place / "notes.txt").write_text("x")
    monkeypatch.setattr(actions, "personal_folders", lambda: folders)
    return folders


@pytest.mark.parametrize("answers, renamed", [(["the one on the desktop"], "desktop/ideas.txt"), (["work"], "documents/Work/ideas.txt"), (["documents", "work"], "documents/Work/ideas.txt")])
def test_part_of_a_path_picks_the_file(desk, notes, answers, renamed):  # noqa: F811
    result, asked, _ = talk("rename notes.txt to ideas.txt", Brain(), *map(Typed, answers))
    folder, rest = renamed.split("/", 1)
    assert result.status == "done" and (notes[folder] / rest).exists() and len(asked) == len(answers) and all(question.box for question in asked)


def test_an_unknown_file_answer_asks_once_more_then_stops(desk, notes):  # noqa: F811
    result, asked, _ = talk("delete notes.txt", Brain(), Typed("the old one"), Typed("the blue one"))
    assert result.status == "failed" and len(asked) == 2 and "did nothing" in result.message


def test_another_name_replaces_a_misspelt_one(desk, pc):  # noqa: F811
    result, (asked,), _ = talk("open piant", Brain(), Typed("notepad"))
    assert "Did you mean" in asked.title and result.status == "done" and pc == ["Notepad"]


def test_a_typed_answer_can_be_remembered(desk, pc):  # noqa: F811
    result, asked, _ = talk("open my journal", Brain(), Typed("paint"), "yes")
    assert result.status == "done" and asked[1].title == "Always open Paint for “journal”?" and not asked[1].box and memory.lines() == ["When I say journal I mean Paint."]


def test_small_helpers(pc, monkeypatch):  # noqa: F811
    monkeypatch.setattr(actions, "personal_folders", lambda: {})
    assert all(map(is_command, ["open chrome", "open notepad and type hi", "click Reply", "delete old.txt", "search google for tea"]))
    assert not any(map(is_command, ["gmail", "the google one", "chrome", "word and excel", "on whatsapp"]))
    assert opening_with("open my mail", "paint") == "open paint" and opening_with("fix it", "the wifi") == "open the wifi"
    assert opening_with("open my mail", "nonsense app") == opening_with("delete it", "paint") == ""
    assert fits("the one in documents", r"C:\Users\x\Documents\a.txt") and not fits("the one", "anything")


def test_the_window_only_takes_typed_words_for_a_question_about_meaning(monkeypatch):
    api = Api()
    for name in ("_push", "_place"):
        monkeypatch.setattr(api, name, lambda *_, **__: None)
    monkeypatch.setattr(api, "_handle", lambda: 0)
    monkeypatch.setattr("caret.app._bring_forward", lambda handle: None)

    def ask(question, *calls):
        api._current = {"status": "working", "ask": None}
        answered = []
        thread = threading.Thread(target=lambda: answered.append(api._ask(question)))
        thread.start()
        while not api._current["ask"]:
            pass
        for call, text in calls:
            getattr(api, call)(text)
        thread.join(5)
        return answered[0]
    typed = ask(Ask("Which?", [], [], box=True), ("type_answer", "   "), ("type_answer", " the  blue one "))
    assert isinstance(typed, Typed) and typed == "the blue one"
    assert ask(Ask("Delete it?", [], [("yes", "Allow")]), ("type_answer", "yes"), ("answer", "no")) == "no"
