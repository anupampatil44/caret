import threading

from harness.actions import parse_action
from harness.chat import ChatSession, chat_turn, extract_reply
from harness.errors import ProviderError
from harness.observe import Element, Observation


class Scripted:
    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.model = "scripted"

    def complete(self, system: str, user: str) -> str:
        if not self.replies:
            raise ProviderError("no scripted reply left")
        return self.replies.pop(0)


class FakeDesktop:
    def __init__(self):
        self.performed = []
        self.observation = Observation(
            "Practice",
            "practice.exe",
            20,
            [
                Element(1, "Window", "Practice", rect=(0, 0, 10, 10)),
                Element(2, "Edit", "Name", enabled=True, rect=(20, 40, 200, 70)),
                Element(3, "Button", "Save", enabled=True, rect=(20, 80, 100, 110)),
            ],
        )

    def capture(self):
        return self.observation

    def perform(self, action, observation):
        self.performed.append(action.name)
        return "ok"


def test_extracts_nested_action():
    say, action = extract_reply('{"say":"Replacing the name.","action":{"action":"set_value","id":2,"text":"Ada"}}')
    assert say == "Replacing the name."
    assert action.name == "set_value"
    assert action.text == "Ada"


def test_extracts_flat_done():
    _say, action = extract_reply('{"say":"Done.","action":"done","message":"saved"}')
    assert action.name == "done"
    assert action.message == "saved"


def test_chat_types_then_finishes():
    desk = FakeDesktop()
    provider = Scripted(
        [
            '{"say":"Setting the name.","action":{"action":"set_value","id":2,"text":"Ada"}}',
            '{"say":"The name is Ada.","action":{"action":"done","message":"finished"}}',
        ]
    )
    events = []
    result = chat_turn("set the name to Ada", desk, provider, execute=True, on_event=events.append)
    assert result.status == "done"
    assert desk.performed == ["set_value"]
    assert [event.text for event in events if event.kind == "say"] == ["Setting the name.", "The name is Ada."]
    assert any(event.kind == "highlight" and event.rect == (20, 40, 200, 70) for event in events)


def test_plan_mode_does_not_change_the_window():
    desk = FakeDesktop()
    provider = Scripted(['{"say":"I would click Save.","action":{"action":"click","id":3}}'])
    result = chat_turn("click save", desk, provider, execute=False, on_event=lambda _event: None)
    assert result.status == "planned"
    assert desk.performed == []


def test_stop_prevents_another_step():
    desk = FakeDesktop()
    provider = Scripted(
        [
            '{"say":"Clicking Save.","action":{"action":"click","id":3}}',
            '{"say":"Done.","action":{"action":"done","message":"finished"}}',
        ]
    )
    cancel = threading.Event()

    def on_event(event):
        if event.kind == "action":
            cancel.set()

    result = chat_turn("click save", desk, provider, execute=True, on_event=on_event, cancel=cancel)
    assert result.status == "stopped"
    assert desk.performed == ["click"]


def test_session_keeps_the_conversation():
    desk = FakeDesktop()
    provider = Scripted(['{"say":"Nothing to change.","action":{"action":"done","message":"ok"}}'])
    session = ChatSession()
    session.lines.append("User: earlier")
    session.send("now what", desk, provider, execute=True, on_event=lambda _event: None)
    assert session.lines[0] == "User: earlier"
    assert session.lines[-1].startswith("CU:")


def test_highlight_action_parses():
    action = parse_action('{"action":"highlight","id":3}')
    assert action.line() == "highlight #3"
