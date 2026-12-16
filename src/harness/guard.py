from __future__ import annotations

from dataclasses import dataclass

from harness.actions import TYPABLE, Action, looks_secret
from harness.observe import Observation
from harness.apps import resolve_app
from harness.routing import canonical_app


@dataclass
class GuardResult:
    ok: bool
    reason: str = ""


def guard(action: Action, observation: Observation) -> GuardResult:
    if action.name == "open_app":
        title = action.title or ""
        if canonical_app(title) or resolve_app(title):
            return GuardResult(True)
        return GuardResult(False, "that app is not installed, or it is a shell Caret will not open")
    if action.name in {"done", "fail", "noop", "press", "focus_window"}:
        return GuardResult(True)
    if action.id is None:
        return GuardResult(False, f"{action.name} needs an element id from the current table")
    element = observation.get(action.id)
    if element is None:
        return GuardResult(False, f"#{action.id} is not in the current table")
    if action.name in {"click", "type", "set_value"} and not element.enabled:
        return GuardResult(False, f"#{action.id} is disabled")
    secret = element.secret or looks_secret(element.name, element.automation_id)
    if action.name in {"type", "set_value"} and secret:
        return GuardResult(False, f"#{action.id} looks like a password field")
    if action.name in {"type", "set_value"} and element.role not in TYPABLE:
        return GuardResult(
            False,
            f"#{action.id} is a {element.role}, not an editable control",
        )
    return GuardResult(True)
