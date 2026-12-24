"""What is on this PC comes first: the open folder, the user's folders, then what is on screen. The web is last."""

import os

import pytest
from test_agent import ONLINE, WINDOW, Brain, desk, pc, web  # noqa: F401  (fixtures)
from test_sight import Eyes
from test_typed_answers import talk

from caret import actions, agent
from caret.agent import OTHER, Typed
from caret.screen import Control, Window

EXPLORER = Window(5, "Downloads - File Explorer", "explorer.exe", 50)


@pytest.fixture
def folders(desk, pc, web, tmp_path, monkeypatch):  # noqa: F811
    """Downloads with a resume in it, open in File Explorer."""
    found = {name: tmp_path / name.title() for name in ("downloads", "documents", "desktop")}
    for folder in found.values():
        folder.mkdir()
    for name in ("Anupam_s_Resume.pdf", "holiday.jpg", "setup.exe"):
        (found["downloads"] / name).write_text("x")
    monkeypatch.setattr(actions, "personal_folders", lambda: found)
    monkeypatch.setattr(agent.screen, "folder", lambda window: found["downloads"] if window == EXPLORER else None)
    monkeypatch.setattr(agent.apps, "opens_in", lambda target: [])
    return found


@pytest.mark.parametrize("request_text", ["open my resume", "open anupams resume", "open anupam's resume", "open the resume pdf", "open Anupam_s_Resume in File Explorer", "open resume in downloads in file explorer"])
def test_a_file_in_the_open_folder_just_opens(folders, pc, web, request_text):  # noqa: F811
    result, asked, _ = talk(request_text, Brain(steps=["open File Explorer"]), window=EXPLORER, **ONLINE)
    assert result.status == "done" and pc == [str(folders["downloads"] / "Anupam_s_Resume.pdf")] and asked == [] and web == []


@pytest.mark.parametrize("answer", ["in downloads open resume", "in downloads", "open pdf my resume", "the resume in downloads", "open resume in downloads in file explorer"])
def test_an_answer_that_says_where_it_is_finds_it_without_the_web(folders, pc, web, answer):  # noqa: F811
    """The first question was about something else, and the answer used to go straight back to the web."""
    result, asked, _ = talk("open resume thing", Brain(steps=["open File Explorer"], answers=["open Notepad"]), Typed(answer), *["no"] * 2, window=EXPLORER, **ONLINE)
    if answer == "in downloads":  # "resume thing" isn't there
        assert "can't find “resume thing” there" in asked[1].title and pc == []
    else:
        assert result.status == "done" and pc == [str(folders["downloads"] / "Anupam_s_Resume.pdf")] and len(asked) == 1
    assert [words for words, _ in web] == ["resume thing"]


def test_a_place_as_an_answer_is_never_searched_for(folders, pc, web):  # noqa: F811
    result, asked, _ = talk("open zorbtool", Brain(), Typed("in file explorer"), "no", **ONLINE)
    assert [words for words, _ in web] == ["zorbtool"] and "can't find “zorbtool” there" in asked[1].title and result.status == "stopped" and pc == []


def test_a_request_that_says_it_is_a_file_is_never_searched_for(folders, web):  # noqa: F811
    talk("open zorb pdf in downloads", Brain(steps=["open zorb pdf"]), "no", **ONLINE)
    assert web == []


def test_a_file_somewhere_else_is_confirmed_first(folders, pc, web):  # noqa: F811
    path = str(folders["downloads"] / "Anupam_s_Resume.pdf")
    result, (asked,), _ = talk("open my resume", Brain(), path, window=WINDOW, **ONLINE)
    assert asked.title == "Do you mean this file?" and result.status == "done" and pc == [path] and web == []


def test_several_that_fit_are_asked_about(folders, pc):  # noqa: F811
    other = folders["downloads"] / "Resume old.docx"
    other.write_text("x")
    result, (asked,), _ = talk("open my resume", Brain(), str(other), window=EXPLORER)
    assert "Which of these files" in asked.title and len(asked.answers) == 3 and result.status == "done" and pc == [str(other)]


def test_the_latest_one_is_the_newest(folders, pc):  # noqa: F811
    old = folders["downloads"] / "Resume old.docx"
    old.write_text("x")
    os.utime(old, (1, 1))
    assert talk("open my latest resume", Brain(), window=EXPLORER)[0].status == "done" and pc == [str(folders["downloads"] / "Anupam_s_Resume.pdf")]


def test_something_else_goes_on_to_the_web(folders, pc, web):  # noqa: F811
    (folders["documents"] / "obs receipt.pdf").write_text("x")
    talk("open obs", Brain(answers=["search google for OBS Studio"]), OTHER, "no", **ONLINE)
    assert web == [("obs", "parallel")] and pc == []


def test_programs_are_never_offered(folders, pc, web):  # noqa: F811
    talk("open setup", Brain(), "no", window=EXPLORER, **ONLINE)
    assert pc == []


def test_the_picture_comes_before_the_web(folders, pc, web, monkeypatch):  # noqa: F811
    """A name that says nothing: the file is called CV."""
    (folders["downloads"] / "Anupam_s_Resume.pdf").rename(folders["downloads"] / "CV.pdf")
    rows = [Control("ListItem", name, rect=(0, 100 * place, 200, 100 * place + 50)) for place, name in enumerate(("CV", "holiday"), 1)]
    monkeypatch.setattr(agent.screen, "read_controls", lambda window, unnamed=False: rows)
    monkeypatch.setattr(agent.screen, "photo", lambda *_, **__: b"png")
    result, (asked,), _ = talk("open my resume", Eyes("CV"), "CV", window=EXPLORER, **ONLINE)
    assert "Do you mean this in" in asked.title and result.status == "done" and pc == [str(folders["downloads"] / "CV.pdf")] and web == []


def test_a_silly_guess_from_the_picture_is_not_asked_about(folders, pc, web, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent.screen, "read_controls", lambda window, unnamed=False: [Control("Button", "Close", rect=(0, 0, 40, 40))])
    monkeypatch.setattr(agent.screen, "photo", lambda *_, **__: b"png")
    monkeypatch.setattr(Eyes, "yes", lambda self, state, question: 0.0 if question is agent.MEANT else 1.0, raising=False)
    _, asked, _ = talk("open zorbtool", Eyes("Close"), "no", window=EXPLORER, **ONLINE)
    assert len(asked) == 1 and "Do you mean" not in asked[0].title and [words for words, _ in web] == ["zorbtool"]


def test_a_name_on_screen_comes_before_the_web(desk, pc, web):  # noqa: F811
    result, asked, _ = talk("open archive", Brain(), window=WINDOW, **ONLINE)
    assert result.status == "done" and desk == ["Archive"] and asked == [] and web == []


def test_an_app_that_was_not_allowed_yet_is_not_looked_at(desk, pc, web):  # noqa: F811
    talk("open archive", Brain(), "no", window=WINDOW, permission="ask", **ONLINE)
    assert desk == [] and len(web) == 1


def test_the_users_own_name_is_not_sent(pc, web, monkeypatch):  # noqa: F811
    monkeypatch.setenv("USERNAME", "anupa")
    talk("open anupams resume", Brain(), "no", **ONLINE)
    assert web == []


def test_the_web_is_not_asked_what_a_thing_is(pc, web):  # noqa: F811
    talk("open the thing", Brain(), "no", **ONLINE)
    assert web == []


def test_yes_only_picks_what_the_question_was_about(pc):  # noqa: F811
    talk("sort everything out", Brain(answers=["open Notepad", "open Paint"], question="Did you mean a file in your Downloads folder?"), Typed("yes"), "no")
    assert pc == []


@pytest.mark.parametrize("name, words, found", [("Anupam_s_Resume.pdf", "anupams resume", True), ("Résumé 2026.docx", "resume", True), ("MyResume.pdf", "my resume", True), ("CV.pdf", "my cv", True), ("passwords.txt", "word", False),
                                                ("holiday.jpg", "resume", False), ("resume.pdf", "resume cover", False), ("anupamresume.pdf", "resume", True)])
def test_names_are_matched_loosely_but_not_in_the_middle_of_words(name, words, found):
    assert actions.called(name, actions.name_words(words)) is found


def test_words_around_a_name_are_ignored():
    assert actions.name_words("in downloads open my resume") == ["resume"] and actions.name_words("in file explorer") == []
