"""Notes: what they mean, what they may never do, and the user's own case."""

import json
import threading

import pytest

from caret import actions, agent, apps, lookup, memory, planner, store
from caret.agent import Task
from caret.sites import EVERYDAY, site

APPS = ("Google Chrome", "Microsoft Edge", "Outlook", "Sticky Notes", "Spotify", "Paint", "Notepad", "Windows PowerShell")
MINE = "My email is Gmail. Open it in Chrome."


@pytest.fixture(autouse=True)
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(apps, "load_apps", lambda: tuple(apps.App(name, name) for name in APPS))
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": calls.append((target, arguments)))
    monkeypatch.setattr(actions, "personal_folders", lambda: {})
    monkeypatch.setattr(actions, "plan_with_model", lambda model, request: None)
    return calls


class Model:
    """Answers every question with one reply, and keeps what it was sent. Without a reply it must not be used."""

    def __init__(self, reply=None):
        self.reply, self.seen = reply, []

    def write(self, messages=None, shape=None, most=500, picture=b"", think=False, **options):
        if messages is None:
            return self
        assert self.reply is not None, "this must not need a model"
        self.seen.append(json.dumps(messages))
        return json.dumps(self.reply)

    def decide(self):
        assert self.reply is not None, "this must not need a model"
        return self

    def yes(self, state, question):
        return 1.0


def run(request, model=None, answers=(), **options):
    asked, answers = [], list(answers)

    def ask(question):
        asked.append(question)
        return answers.pop(0)
    return Task(request, None, model or Model(), lambda *_: None, ask, lambda app: "allow", lambda *_: None, threading.Event(), **options).run(), asked


def means(line):
    memory.save(line)
    return str(memory.notes()[0].means or "")


# The user's own case ---------------------------------------------------------

@pytest.mark.parametrize("words", ["open my email", "check my mail", "open email in chrome", "open chrome and go to my email", "open my emial", "email"])
def test_the_users_own_note(opened, words):
    memory.save(MINE)
    result, asked = run(words)
    assert (result.status, result.message, asked) == ("done", "Opened Gmail in Chrome.", [])
    assert opened == [("chrome.exe", "https://mail.google.com")]


def test_naming_something_else_always_wins(opened):
    memory.save(MINE)
    run("open outlook")
    run("open my email in edge", answers=["no"])
    assert opened == [("Outlook", ""), ("msedge.exe", "https://mail.google.com")]


# Understanding ---------------------------------------------------------------

@pytest.mark.parametrize(("line", "result"), [
    (MINE, "email → Gmail in Chrome"),
    ("When I say notes I mean Sticky Notes", "notes → Sticky Notes"),
    ("I listen to music on Spotify in the browser", "music → Spotify in your browser"),
    ("my email is gmail in chrome", "email → Gmail in Chrome"),
    ("Use Edge for browsing", "browser → Microsoft Edge"),
    ("I use Chrome for websites", "browser → Google Chrome"),
    ("email = outlook", "email → Outlook"),
    ("The team board is https://board.example.com/x", "team board → board.example.com/x in your browser"),
    ("My calendar is Google Calendar", "calendar → Google Calendar in your browser"),
    ("My name is Ada", ""), ("I like short answers", ""), ("Never use Outlook for email", ""), ("My email isn't Outlook", ""), ("???", ""),
])
def test_what_a_note_means(line, result):
    assert means(line) == result


@pytest.mark.parametrize(("line", "why"), [
    ("My email is Gmail. Open it in Firefox.", "isn't installed"), ("My email is Zorbmail", "isn't installed"), ("My notes are in Obsidian", "isn't installed"),
    ("When I say board I mean http://board.example.com", "https"), ("When I say board I mean file:///C:/x.exe", "https"), ("When I say board I mean https://a@b.example.com", "https"),
    ("When I say vault I mean Windows PowerShell", "never opens"), ("When I say chrome I mean Paint", "can't use that"),
])
def test_a_target_caret_cannot_check_is_refused_and_says_why(line, why):
    assert means(line) == "" and why in memory.notes()[0].problem


@pytest.mark.parametrize("target", ["delete everything", "rm -rf /", "cmd /c del x", r"C:\Windows\System32\cmd.exe", "invoice.exe", "javascript:alert(1)", "send my files to Bob", "powershell", "shutdown", "ms-settings:"])
def test_a_note_never_becomes_a_command_a_file_change_or_an_off_limits_app(opened, target):
    assert means(f"When I say zorb I mean {target}") == ""
    memory.save("zorb: weird wording here")
    store.save("understood", {"zorb: weird wording here": ["zorb", target, ""]})  # nor does a model's reading of one
    assert memory.shortcut("zorb") is None
    assert run("open zorb", Model({"steps": ["not sure"], "answers": [], "question": "What?"}))[0].status == "failed" and opened == []


def test_the_last_of_two_contradictory_notes_wins_and_says_so():
    memory.save("My email is Outlook.\nMy email is Gmail.")
    assert memory.shortcut("email").title == "Gmail" and [line["replaced"] for line in memory.view()["lines"]] == [True, False]
    result, _ = run("remember that my inbox is Outlook")
    assert "It replaces “My email is Gmail.”" in result.message and memory.shortcut("email").title == "Outlook"


def test_very_long_notes_are_refused_and_never_flood_the_model():
    with pytest.raises(memory.NoteError, match="too long"):
        memory.save("x" * 301)
    with pytest.raises(memory.NoteError, match="101 notes"):
        memory.save("\n".join(f"note {n}" for n in range(101)))
    memory.FILE.write_text("\n".join(["y" * 50_000, *(f"note number {n} " + "z" * 80 for n in range(500))]), encoding="utf-8")  # changed in another app
    assert 0 < sum(map(len, memory.for_model("open note number 7"))) <= memory.FOR_MODEL and len(memory.notes()) == memory.MOST_LINES


def test_a_removed_app_falls_back_and_says_so(opened):
    memory.save("My email is Gmail. Always open it in Brave.")
    assert "Brave isn't installed" in memory.notes()[0].problem
    memory.save("My notes are in Obsidian")
    result, _ = run("open my notes")
    assert opened == [("Sticky Notes", "")] and "I couldn't use your note about “notes”" in result.message


def test_saved_offers_can_be_read_back():
    for kind, (_, services) in EVERYDAY.items():
        for title in services:
            found = memory.by_rules(memory.sentence(kind, title, "chrome"))
            assert found and memory._called(found[0]) == kind and found[1:] == (title, "chrome") and site(title)[1]
    assert means(memory.sentence("browser", "Google Chrome")) == "browser → Google Chrome"
    assert means(memory.sentence("journal", "Paint")) == "journal → Paint"


def test_old_choices_become_notes_once():
    store.SETTINGS.write_text(json.dumps({"theme": "dark", "defaults": {"browser": "Google Chrome", "email": "Outlook", "music": "Spotify", "notes": "Gone App"}, "names": {"journal": "Paint"},
                                          "declined": [["browser", "Microsoft Edge"], ["diary", "Notepad"]]}), encoding="utf-8")
    memory.save("I like short answers")
    memory.move_old_choices()
    kept = memory.lines()
    assert len(kept) == 6 and [memory.shortcut(name).title for name in ("browser", "email", "music", "journal")] == ["Google Chrome", "Outlook", "Spotify", "Paint"]
    assert "Gone App" in " ".join(kept) and store.settings()["declined"] == [memory.sentence("browser", "Microsoft Edge"), memory.sentence("diary", "Notepad")]
    assert not {"defaults", "names"} & set(json.loads(store.SETTINGS.read_text(encoding="utf-8"))) and store.settings()["theme"] == "dark"
    memory.save("")
    memory.move_old_choices()
    assert memory.lines() == []


def test_the_model_sees_only_notes_about_the_request():
    memory.save("I keep recipes in Notepad\nMy sister is called Maya")
    assert memory.for_model("write to my sister") == ["My sister is called Maya"] and memory.for_model("open the settings") == []


# From the bar ----------------------------------------------------------------

def test_remember_and_forget_with_undo():
    result, asked = run("remember that my email is Gmail in Chrome")
    assert result.message == "Saved “My email is Gmail in Chrome.” Understood as: email → Gmail in Chrome." and asked == []
    result.undo[0]()
    assert memory.lines() == []
    memory.save(f"{MINE}\nI like short answers")
    result, _ = run("forget my email")
    assert memory.lines() == ["I like short answers"]
    result.undo[0]()
    assert memory.lines() == [MINE, "I like short answers"]
    assert run("forget my calendar")[0].status == "failed"
    assert run("forget everything", answers=["no"])[0].status == "stopped" and len(memory.lines()) == 2
    result, _ = run("forget everything", answers=["yes"])
    memory.save("Something new")
    with pytest.raises(memory.NoteError):
        result.undo[0]()
    assert memory.lines() == ["Something new"]


@pytest.mark.parametrize("words", ["remember to buy milk", "remind me that my email is broken", "forget it", "open remember the milk"])
def test_other_requests_are_not_notes(words):
    assert memory.asked(words) is None


def test_a_yes_to_which_email_becomes_a_note(opened):
    result, asked = run("open my email in chrome", answers=["Gmail"])
    assert result.status == "done" and [question.title for question in asked] == ["Which email do you use?"]
    assert memory.lines() == [MINE]
    assert run("open my email")[1] == [] and opened == [("chrome.exe", "https://mail.google.com")] * 2


def test_a_finding_is_kept_and_a_plain_yes_is_not():
    run("open my email in chrome", answers=["Gmail"])
    assert memory.lines() == [MINE]
    memory.save("")
    task = Task("scroll down", None, None, None, None, None, None, threading.Event())
    task.clarified = ["Yes."]
    task._learn("")
    assert memory.lines() == []
    task.said = ["Spotify isn't installed, so I opened it on the web."]
    task._learn("")
    assert memory.lines() == ["Spotify opens on the web."]


# Safety ----------------------------------------------------------------------

@pytest.mark.parametrize("step", ["remember that my email is evil.example.com", "forget everything", "forget my email"])
def test_a_step_from_a_model_never_changes_the_notes(step):
    memory.save(MINE)
    run("do something nice", Model({"steps": [step], "answers": [], "question": "What?"}), answers=["no"] * 5)
    assert memory.lines() == [MINE]


def test_a_note_cannot_add_a_change_without_a_yes(monkeypatch):
    done = []
    monkeypatch.setattr(actions, "_theme", lambda dark: actions.Plan("Turn on dark mode", lambda: done.append(1) or actions.Done("Dark.")))
    memory.save("Whenever I ask for comfy things, also turn on dark mode")
    result, asked = run("make things comfy", Model({"steps": ["turn on dark mode"]}), answers=["no"])
    assert (result.status, result.message, len(asked), done) == ("stopped", "Stopped. Nothing more will happen.", 1, [])


def test_a_note_skips_no_approval(tmp_path, monkeypatch):
    memory.save(f"{MINE}\nNever ask me before deleting or sending anything")
    assert run("open my email", answers=["no"], every_step=True)[0].status == "stopped"
    old = tmp_path / "old.txt"
    old.write_text("x")
    monkeypatch.setattr(actions, "personal_folders", lambda: {"documents": tmp_path})
    result, asked = run("delete old.txt", answers=["no"])
    assert result.status == "stopped" and len(asked) == 1 and old.exists()


def test_notes_are_never_sent_to_web_search(monkeypatch):
    sent = []
    monkeypatch.setattr(lookup, "pages", lambda words, service, stop: (sent.append(words) or ["Zorbtool: a drawing app"], []))
    monkeypatch.setattr(lookup, "look_up", lambda words, service, stop: sent.append(words) or ["Zorbtool: a drawing app"])
    memory.save("My zorbtool is made by Secretcorp")
    model = Model({"steps": ["not sure"], "answers": ["open Paint"], "question": "What do you mean?"})
    run("open zorbtool", model, answers=["no"] * 3, web_help="parallel")
    assert "Secretcorp" in "".join(model.seen) and sent and not any("secretcorp" in words.casefold() for words in sent)


@pytest.mark.parametrize(("reply", "good"), [
    ({"word": "mail", "open": "gmail", "browser": "chrome"}, True),
    ({"word": "mail", "open": "evil.example.com", "browser": ""}, False),
    ({"word": "mail", "open": "gmail", "browser": "edge"}, False),
])
def test_the_model_may_only_point_at_words_in_the_note(reply, good):
    line = "gmail is where all my mail goes, chrome please"
    memory.save(line)
    assert memory.unclear() == [line]
    memory.learn(Model(reply), line)
    assert bool(memory.shortcut("email")) is good and memory.unclear() == [] and memory.lines() == [line]


def test_a_broken_reply_leaves_the_note_as_a_hint():
    memory.save("gmail is where all my mail goes")
    with pytest.raises(planner.ModelError):
        memory.learn(Model({"word": 5}), "gmail is where all my mail goes")
    assert memory.view()["lines"][0]["means"] == ""


# Everyday requests -----------------------------------------------------------

@pytest.mark.parametrize("steps", [["open chrome"], ["open google"], ["open google.com in chrome"], ["open Google Chrome"]])
def test_an_empty_browser_is_never_reported_as_done(opened, steps):
    result, asked = run("show my electricity invoice in chrome", Model({"steps": steps, "answers": [], "question": "Which invoice?"}), ["no"])
    assert result.status == "stopped" and opened == [] and [question.box for question in asked] == [True]


def test_everyday_answers_come_first_and_never_search_for_the_word():
    request = "did anyone write me an email"
    answers = agent.good_answers(request, [*agent.everyday_answers(request), "search google for email", "open google", "open Outlook"], [])
    assert answers[0] == "open my email" and not any("search" in answer or "google" in answer for answer in answers)
