"""Requests about what is already on screen."""

import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_agent import Brain, desk, run  # noqa: F401

from caret import agent, app
from caret.agent import counted
from caret.app import Api
from caret.screen import Control, Window

YOUTUBE = Window(1, "b99 shorts - YouTube - Google Chrome", "chrome.exe", 10)
PAGE = [Control("Edit", ""), Control("Edit", "Address and search bar", rect=(200, 87, 1210, 123)), Control("Document", "b99 shorts - YouTube", rect=(32, 177, 1574, 1539)),
        Control("Hyperlink", "YouTube Home", rect=(116, 177, 301, 261)), Control("Hyperlink", "Skip to the main content of this page", rect=(116, 177, 301, 261)),
        Control("Hyperlink", "Captain Holt just broke the 99th precinct", rect=(176, 803, 371, 870)), Control("Button", "More actions", rect=(364, 803, 425, 864)),
        Control("Hyperlink", "Not the tattoo Jake was expecting", rect=(721, 803, 916, 870)), Control("Hyperlink", "Captain Holt just broke the 99th precinct", rect=(993, 422, 1243, 795)),
        Control("Hyperlink", "Bloopers VS Actual Scene 29 minutes", rect=(857, 1377, 1417, 1417))]


@pytest.mark.parametrize("request_text, title", [
    ("open the first video", "Captain Holt just broke the 99th precinct"), ("play the second one", "Not the tattoo Jake was expecting"),
    ("watch the third b99 video", "Bloopers VS Actual Scene 29 minutes"), ("click the last result", "Bloopers VS Actual Scene 29 minutes"),
])
def test_counting_on_the_page_in_front(desk, monkeypatch, request_text, title):  # noqa: F811
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: PAGE)
    result, asked = run(request_text, Brain(steps=["open YouTube"]), window=YOUTUBE)
    assert (result.status, desk, asked) == ("done", [title], [])


def test_counting_past_the_end_is_left_to_the_model():
    assert counted("open the fifth video", PAGE) is None and counted("open the b99 video", PAGE) is None and counted("open Paint", PAGE) is None


def test_a_described_item_is_looked_for_on_screen(desk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: PAGE)
    result, _ = run("open the tattoo video", Brain("Not the tattoo Jake was expecting"), window=YOUTUBE)
    assert result.status == "done" and desk == ["Not the tattoo Jake was expecting"]


def test_a_headline_on_the_current_page_is_used_before_the_web(desk, monkeypatch):  # noqa: F811
    yahoo = Window(2, "Yahoo News - Google Chrome", "chrome.exe", 20)
    page = [Control("Hyperlink", "NORAD tracks Santa's Christmas Eve flight"), Control("Hyperlink", "2026 Midterm Elections")]
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: page)
    monkeypatch.setattr(agent.screen, "front_window", lambda: yahoo)
    monkeypatch.setattr(agent.screen, "list_windows", lambda: [yahoo])
    searched = []
    monkeypatch.setattr(agent.lookup, "pages", lambda words, service, stop: searched.append(words) or ([], []))
    result, asked = run("open the NORAD tracks headline", Brain(steps=["open YouTube"]), window=yahoo, web_help="parallel")
    assert result.status == "done" and desk == ["NORAD tracks Santa's Christmas Eve flight"] and searched == [] and asked == []


def test_the_blank_check_runs_even_when_the_page_never_answers(monkeypatch):
    api, checked, stuck = Api(), threading.Event(), threading.Event()
    api._float = SimpleNamespace(evaluate_js=lambda script: stuck.wait(5))
    monkeypatch.setattr(api, "_handle", lambda: 1)
    monkeypatch.setattr(api, "_check_drawn", checked.set)
    monkeypatch.setattr(app, "_bring_forward", lambda handle: None)
    monkeypatch.setattr(app, "user32", MagicMock(**{"GetDpiForWindow.return_value": 96}))
    threading.Thread(target=api._place, args=("bar",), daemon=True).start()
    try:
        assert checked.wait(2)
    finally:
        stuck.set()
        api._worker.shutdown()


def test_opened_from_carets_own_window_it_works_in_the_one_behind(monkeypatch):
    api = Api()
    api._settings["voice_input"] = False  # showing the bar must not start the mic
    own = Window(5, "Caret", "Caret.exe", app.os.getpid())
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    monkeypatch.setattr(api, "_place", lambda shape: None)
    monkeypatch.setattr(api, "_warm", lambda: None)
    monkeypatch.setattr(app.screen, "front_window", lambda: own)
    monkeypatch.setattr(app.screen, "list_windows", lambda: [own, YOUTUBE])
    api.show_bar()
    api._worker.shutdown()
    assert api._target == YOUTUBE


@pytest.mark.parametrize("request_text, planned, steps", [
    ("in the message add more detail", ["open Mail"], ["in the message add more detail"]),  # a lone "open Mail" would look finished
    ("reply to the newest", ["open Mail", "click Reply"], ["click Reply"]),
    ("open mail and click Reply", ["open Mail", "click Reply"], ["open Mail", "click Reply"]),
    ("in paint make the drawing nicer", ["open Paint"], ["open Paint", "make the drawing nicer"]),
])
def test_a_follow_up_stays_in_the_app_in_front(desk, request_text, planned, steps):  # noqa: F811
    task = agent.Task(request_text, Window(1, "Inbox - Mail", "mail.exe", 10), None, None, None, lambda *_: "allow", None, threading.Event())
    assert task._stay(planned) == steps


def test_the_model_hears_what_is_in_front_and_what_was_just_done(desk):  # noqa: F811
    def told(process, permission="allow"):
        return agent.Task("x", Window(1, "Inbox - Mail", process, 10), None, None, None, lambda *_: permission, None, threading.Event(), just_done="open mail")._here()
    assert told("mail.exe") == "(In front: Inbox - Mail. Just done: open mail)\n"
    assert told("1Password.exe") == told("mail.exe", "never") == "(Just done: open mail)\n"
    trail = agent.Task("x", Window(1, "Inbox - Mail", "mail.exe", 10), None, None, None, lambda *_: "allow", None, threading.Event(),
                       just_done="search youtube for news", trail=("open youtube → Opened YouTube",))._here()
    assert "Earlier: open youtube → Opened YouTube" in trail
