from __future__ import annotations

import json
import re
from dataclasses import dataclass

from harness.errors import ParseError

SECRET_RE = re.compile(r"password|passcode|passphrase", re.IGNORECASE)
ACTIONS = {
    "click",
    "type",
    "set_value",
    "press",
    "scroll",
    "focus_window",
    "open_app",
    "highlight",
    "done",
    "fail",
    "noop",
}
NEEDS_ID = {"click", "type", "set_value", "scroll", "highlight"}
TYPABLE = {"Edit", "Document", "ComboBox", "Spinner"}
TEXT_MAX = 400

_MODIFIERS = {
    "ctrl": "{Ctrl}",
    "control": "{Ctrl}",
    "alt": "{Alt}",
    "shift": "{Shift}",
}
_MODIFIER_ORDER = ("{Ctrl}", "{Alt}", "{Shift}")
_NAMED_KEYS = {
    "enter": "{Enter}",
    "return": "{Enter}",
    "tab": "{Tab}",
    "escape": "{Esc}",
    "esc": "{Esc}",
    "backspace": "{Back}",
    "delete": "{Delete}",
    "space": "{Space}",
    "up": "{Up}",
    "down": "{Down}",
    "left": "{Left}",
    "right": "{Right}",
    "home": "{Home}",
    "end": "{End}",
    "pageup": "{PageUp}",
    "pagedown": "{PageDown}",
}
_BLOCKED_KEYS = {"win", "windows", "meta", "super", "cmd"}


@dataclass
class Action:
    name: str
    id: int | None = None
    text: str | None = None
    keys: str | None = None
    direction: str | None = None
    amount: int | None = None
    title: str | None = None
    process: str | None = None
    message: str | None = None

    def line(self) -> str:
        if self.name in {"click", "highlight"}:
            return f"{self.name} #{self.id}"
        if self.name in {"type", "set_value"}:
            return f"{self.name} #{self.id} text={self.text!r}"
        if self.name == "press":
            return f"press {self.keys}"
        if self.name == "scroll":
            return f"scroll #{self.id} {self.direction} x{self.amount or 3}"
        if self.name == "open_app":
            return f"open {self.title}"
        if self.name == "focus_window":
            bits = []
            if self.title:
                bits.append(f"title={self.title!r}")
            if self.process:
                bits.append(f"process={self.process}")
            return "focus_window " + " ".join(bits)
        if self.message:
            return f"{self.name}: {self.message}"
        return self.name

    def to_dict(self) -> dict:
        data = {"action": self.name}
        if self.id is not None:
            data["id"] = self.id
        if self.text is not None:
            data["text"] = self.text
        if self.keys is not None:
            data["keys"] = self.keys
        if self.direction is not None:
            data["direction"] = self.direction
        if self.amount is not None:
            data["amount"] = self.amount
        if self.title is not None:
            data["title"] = self.title
        if self.process is not None:
            data["process"] = self.process
        if self.message is not None:
            data["message"] = self.message
        return data


def looks_secret(name: str, automation_id: str = "") -> bool:
    return bool(SECRET_RE.search(f"{name} {automation_id}"))


def to_sendkeys(spec: str) -> str:
    parts = [part.strip().casefold() for part in spec.split("+") if part.strip()]
    if not parts or len(parts) > 4:
        raise ParseError("press needs one key, optionally with ctrl, alt, or shift")
    modifiers: set[str] = set()
    key = None
    for part in parts:
        if part in _BLOCKED_KEYS:
            raise ParseError("the Windows key is not allowed")
        if part in _MODIFIERS:
            modifiers.add(_MODIFIERS[part])
            continue
        if key is not None:
            raise ParseError("press accepts one key plus ctrl, alt, or shift")
        key = part
    if key is None:
        raise ParseError("press needs a key, not only modifiers")
    if key in _NAMED_KEYS:
        token = _NAMED_KEYS[key]
    elif re.fullmatch(r"f([1-9]|1[0-2])", key):
        token = "{F" + key[1:] + "}"
    elif len(key) == 1 and key.isalnum():
        token = key
    else:
        raise ParseError(f"unsupported key {key}")
    return "".join(item for item in _MODIFIER_ORDER if item in modifiers) + token


def literal_sendkeys(text: str) -> str:
    pieces = []
    for char in text:
        if char == "{":
            pieces.append("{{}")
        elif char == "}":
            pieces.append("{}}")
        elif char == "\n":
            pieces.append("{Enter}")
        elif char == "\t":
            pieces.append("{Tab}")
        else:
            pieces.append(char)
    return "".join(pieces)


def parse_json_object(raw: str) -> dict:
    text = raw.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ParseError("model did not return a JSON object")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ParseError("model did not return a JSON object") from exc
    if not isinstance(data, dict):
        raise ParseError("model JSON was not an object")
    return data


def parse_action(raw: str | dict) -> Action:
    data = parse_json_object(raw) if isinstance(raw, str) else raw
    if not isinstance(data, dict):
        raise ParseError("action JSON was not an object")
    name = str(data.get("action") or "").strip().casefold()
    if name not in ACTIONS:
        raise ParseError(f"unknown action {name or '(missing)'}")
    element_id = _optional_id(data.get("id")) if "id" in data and data.get("id") is not None else None
    if name in NEEDS_ID:
        if element_id is None:
            element_id = _optional_id(data.get("id"))
        if element_id is None:
            raise ParseError(f"{name} needs an element id")
    text = None
    if name in {"type", "set_value"}:
        if "text" not in data or data.get("text") is None:
            raise ParseError(f"{name} needs text")
        text = str(data["text"])
        if len(text) > TEXT_MAX:
            raise ParseError(f"text is longer than {TEXT_MAX} characters")
        if name == "type" and text == "":
            raise ParseError("type needs text")
    keys = None
    if name == "press":
        keys = str(data.get("keys") or "").strip()
        to_sendkeys(keys)
    direction = None
    amount = None
    if name == "scroll":
        direction = str(data.get("direction") or "").strip().casefold()
        if direction not in {"up", "down", "left", "right"}:
            raise ParseError("scroll direction must be up, down, left, or right")
        amount = _amount(data.get("amount", 3))
    title = _optional_text(data.get("title"))
    process = _optional_text(data.get("process"))
    if name == "focus_window" and not title and not process:
        raise ParseError("focus_window needs a title or a process")
    if name == "open_app" and not title:
        raise ParseError("open_app needs an app name")
    message = _optional_text(data.get("message"))
    if message and len(message) > 300:
        message = message[:300]
    return Action(
        name=name,
        id=element_id,
        text=text,
        keys=keys,
        direction=direction,
        amount=amount,
        title=title,
        process=process,
        message=message,
    )


def _optional_id(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise ParseError("element id must be an integer")
    if isinstance(value, int):
        if value <= 0:
            raise ParseError("element id must be positive")
        return value
    if isinstance(value, str) and value.strip().isdigit():
        parsed = int(value.strip())
        if parsed <= 0:
            raise ParseError("element id must be positive")
        return parsed
    raise ParseError("element id must be an integer")


def _amount(value) -> int:
    if isinstance(value, bool) or value is None:
        raise ParseError("scroll amount must be an integer from 1 to 10")
    try:
        amount = int(value)
    except (TypeError, ValueError) as exc:
        raise ParseError("scroll amount must be an integer from 1 to 10") from exc
    if amount < 1 or amount > 10:
        raise ParseError("scroll amount must be an integer from 1 to 10")
    return amount


def _optional_text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
