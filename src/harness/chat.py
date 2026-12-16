"""One chat turn: tell the user what is happening, then take at most one action per model call."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from harness.actions import ACTIONS, Action, parse_action, parse_json_object
from harness.errors import HarnessError, ParseError
from harness.guard import guard
from harness.prompt import CHAT_SYSTEM, chat_prompt


@dataclass
class ChatEvent:
    kind: str
    text: str = ""
    rect: tuple[int, int, int, int] | None = None


@dataclass
class ChatResult:
    status: str
    said: list[str] = field(default_factory=list)


def chat_turn(
    request: str,
    desktop,
    provider,
    *,
    execute: bool,
    on_event,
    max_steps: int = 8,
    others_provider=None,
    conversation: list[str] | None = None,
    cancel: threading.Event | None = None,
) -> ChatResult:
    cancel = cancel or threading.Event()
    history: list[str] = []
    said: list[str] = []
    errors = 0
    limit = min(max(max_steps, 1), 12)
    for _ in range(limit):
        if cancel.is_set():
            on_event(ChatEvent("done", "Stopped."))
            return ChatResult("stopped", said)
        on_event(ChatEvent("status", "Reading the window"))
        observation = desktop.capture()
        from harness.observe import window_label

        on_event(ChatEvent("status", window_label(observation.window_title, observation.process_name)))
        others = others_provider() if others_provider else []
        raw = provider.complete(
            CHAT_SYSTEM,
            chat_prompt(request, observation, history, others, conversation),
        )
        try:
            say, action = extract_reply(raw)
        except ParseError as exc:
            on_event(ChatEvent("error", str(exc)))
            return ChatResult("refused", said)
        if say:
            said.append(say)
            on_event(ChatEvent("say", say))
        verdict = guard(action, observation)
        if not verdict.ok:
            errors += 1
            history.append(f"{action.line()} -> refused: {verdict.reason}")
            on_event(ChatEvent("error", verdict.reason))
            if errors >= 2:
                return ChatResult("refused", said)
            continue
        if action.name in {"done", "fail", "noop"}:
            on_event(ChatEvent("done", action.message or say or action.name))
            return ChatResult(action.name, said)
        element = observation.get(action.id) if action.id is not None else None
        if element is not None and any(element.rect):
            on_event(ChatEvent("highlight", element.name or element.role, element.rect))
        if not execute and action.name != "highlight":
            on_event(ChatEvent("action", f"Would {action.line()}"))
            on_event(ChatEvent("done", "Nothing was changed."))
            return ChatResult("planned", said)
        if cancel.is_set():
            on_event(ChatEvent("done", "Stopped."))
            return ChatResult("stopped", said)
        if action.name == "highlight":
            history.append(f"{action.line()} -> highlighted")
            on_event(ChatEvent("action", action.line()))
            continue
        try:
            result = desktop.perform(action, observation)
        except HarnessError as exc:
            errors += 1
            history.append(f"{action.line()} -> failed: {exc}")
            on_event(ChatEvent("error", str(exc)))
            if errors >= 2:
                return ChatResult("error", said)
            continue
        errors = 0
        history.append(f"{action.line()} -> {result.replace(chr(10), ' ')}")
        on_event(ChatEvent("action", f"{action.line()} — {result}"))
    on_event(ChatEvent("done", f"Stopped after {limit} steps."))
    return ChatResult("max_steps", said)


def extract_reply(raw: str) -> tuple[str, Action]:
    data = parse_json_object(raw)
    say = str(data.get("say") or "").strip()
    action_value = data.get("action")
    if isinstance(action_value, dict):
        return say, parse_action(action_value)
    if isinstance(action_value, str) and action_value.strip().startswith("{"):
        return say, parse_action(action_value)
    if isinstance(action_value, str) and action_value.strip().casefold() in ACTIONS:
        payload = {key: value for key, value in data.items() if key != "say"}
        payload["action"] = action_value.strip()
        return say, parse_action(payload)
    if action_value is None and any(key in data for key in ("id", "keys", "text")):
        return say, parse_action({key: value for key, value in data.items() if key != "say"})
    return say, Action("done", message=say or "Done.")


class ChatSession:
    """Remembers what was said so the next message is a follow-up."""

    def __init__(self):
        self.lines: list[str] = []

    def send(self, request: str, desktop, provider, **kwargs) -> ChatResult:
        prior = list(self.lines)
        self.lines.append(f"User: {request}")
        result = chat_turn(
            request,
            desktop,
            provider,
            conversation=prior,
            **kwargs,
        )
        if result.said:
            self.lines.append("Caret: " + " ".join(result.said))
        return result
