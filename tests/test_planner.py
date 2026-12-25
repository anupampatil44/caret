import json

import pytest

from caret.planner import changed_meaning, split, think
from caret.runtime import ModelError


class Writer:
    def __init__(self, reply):
        self.reply = reply

    def write(self, messages, shape, most=500, picture=b"", think=False, **options):
        return self.reply


def test_think_reads_a_clear_plan():
    reply = json.dumps({"thought": "Open Paint, then draw.", "goal": "draw a duck", "unclear": False, "question": "", "answers": []})
    assert think(Writer(reply), "draw a duck") == ("Open Paint, then draw.", "draw a duck", False, "", [])


def test_think_falls_back_when_the_model_cannot_think():
    assert think(Writer('{"steps": ["open Paint"]}'), "something to draw with") == ("", "something to draw with", False, "", [])


def test_think_sees_the_window_and_the_other_open_apps():
    seen = []

    class Looking(Writer):
        def write(self, messages, shape, most=500, picture=b"", think=False, **options):
            seen.append(messages[-1]["content"])
            return self.reply

    reply = json.dumps({"thought": "Scroll.", "goal": "scroll down", "unclear": False, "question": "", "answers": []})
    think(Looking(reply), "scroll down more", here="(In front: News. Also open: Inbox - Mail.)\n")
    assert "Also open: Inbox - Mail." in seen[0] and "scroll down more" in seen[0]


def test_a_picture_is_passed_when_the_window_can_be_seen():
    seen = []

    class Looking(Writer):
        def write(self, messages, shape, most=500, picture=b"", think=False, **options):
            seen.append(picture)
            return self.reply

    reply = json.dumps({"thought": "Scroll, then open the first result.", "goal": "scroll down", "unclear": False, "question": "", "answers": []})
    think(Looking(reply), "scroll down", picture=b"png")
    split(Looking(json.dumps({"steps": ["scroll down"]})), "scroll down", picture=b"png")
    assert seen == [b"png", b"png"]


def test_steps_come_back_in_order():
    steps = ["rename a.pdf to b.pdf", "move b.pdf to Documents"]
    assert split(Writer(json.dumps({"steps": steps})), "rename a.pdf to b.pdf and move it to documents") == steps


@pytest.mark.parametrize("step", ["delete other.pdf", "send to sam@example.com", r"move a.pdf to C:\Windows", "type 99"])
def test_made_up_details_are_refused(step):
    with pytest.raises(ModelError, match="not sure"):
        split(Writer(json.dumps({"steps": ["open a.pdf", step]})), "open a.pdf and tidy up")


@pytest.mark.parametrize("reply", ["not json", "{}", '{"steps": [3]}', '{"steps": []}'])
def test_unusable_replies_are_reported(reply):
    with pytest.raises(ModelError):
        split(Writer(reply), "do two things")


@pytest.mark.parametrize("request_, steps", [
    ("after renaming draft.docx to final.docx, open it", ["rename final.docx to draft.docx", "open final.docx"]),  # swapped round
    ("before you delete photo.png copy it to Pictures", ["copy photo.png to Pictures"]),  # left out the delete
    ("move a.pdf to Documents and rename it to b.pdf", ["move a.pdf to Documents", "rename b.pdf"]),  # rename what?
    ("find resume.docx and open it", ["find resume.docx", "send resume.docx"]),  # nobody said send
    ("don't delete a.txt, just open it", ["open a.txt", "delete a.txt"]),
    ("put w2.pdf in Taxes", ["copy w2.pdf to Taxes"]),
    ("open Downloads and Documents", ["open Downloads", "open Documents", "open Downloads"]),
    ("find resume.docx and email it to Priya", ["find resume.docx"]),  # left out the email
    ("write something nice", ["open Notepad", "type WORDS"]),
])
def test_steps_that_change_the_meaning_are_refused(request_, steps):
    assert changed_meaning(request_, steps)


@pytest.mark.parametrize("request_, steps", [
    ("after renaming draft.docx to final.docx, open it", ["rename draft.docx to final.docx", "open final.docx"]),
    ("don't delete anything, just open Downloads", ["open Downloads"]),
    ("open Notepad and write remember to pay rent and delete old emails", ["open Notepad", "write remember to pay rent and delete old emails"]),
    ("take a.pdf from Downloads and put it in Documents", ["move a.pdf to Documents"]),
    ("find a.pdf and email it to Sam", ["find a.pdf", "email a.pdf to Sam"]),
])
def test_faithful_steps_are_kept(request_, steps):
    assert not changed_meaning(request_, steps)
