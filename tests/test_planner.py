import json

import pytest

from caret.planner import split
from caret.runtime import ModelError


class Writer:
    def __init__(self, reply):
        self.reply = reply

    def write(self, messages, shape):
        return self.reply


def test_steps_come_back_in_order():
    steps = ["rename a.pdf to b.pdf", "move b.pdf to Documents"]
    assert split(Writer(json.dumps({"steps": steps})), "rename a.pdf to b.pdf and move it to documents") == steps


@pytest.mark.parametrize("step", ["delete other.pdf", "send to sam@example.com", r"move a.pdf to C:\Windows", "type 99"])
def test_made_up_details_are_refused(step):
    with pytest.raises(ModelError, match="wasn't sure"):
        split(Writer(json.dumps({"steps": ["open a.pdf", step]})), "open a.pdf and tidy up")


@pytest.mark.parametrize("reply", ["not json", "{}", '{"steps": [3]}', '{"steps": []}'])
def test_unusable_replies_are_reported(reply):
    with pytest.raises(ModelError):
        split(Writer(reply), "do two things")
