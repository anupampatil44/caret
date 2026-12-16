from pathlib import Path

import pytest

from harness.actions import parse_action, to_sendkeys
from harness.errors import ParseError
from harness.guard import guard
from harness.observe import Element, Observation
from harness.prompt import format_observation


def observation(*elements: Element) -> Observation:
    return Observation("Demo", "demo.exe", 1, list(elements))


def test_parse_fenced_action():
    action = parse_action('```json\n{"action":"click","id":"3"}\n```')
    assert action.name == "click"
    assert action.id == 3


def test_parse_action_with_preamble():
    action = parse_action('Next step:\n{"action":"done","message":"saved"}')
    assert action.name == "done"
    assert action.message == "saved"


def test_sendkeys_modifiers_are_stable():
    assert to_sendkeys("shift+ctrl+a") == "{Ctrl}{Shift}a"
    assert to_sendkeys("ctrl+enter") == "{Ctrl}{Enter}"
    assert to_sendkeys("f5") == "{F5}"


def test_windows_key_is_rejected():
    with pytest.raises(ParseError):
        to_sendkeys("win+e")


def test_password_field_is_hidden_and_refused():
    element = Element(1, "Edit", "Password", "hunter2", secret=True, enabled=True)
    text = format_observation(observation(element))
    assert "hunter2" not in text
    assert "(hidden)" in text
    verdict = guard(parse_action('{"action":"type","id":1,"text":"nope"}'), observation(element))
    assert not verdict.ok


def test_type_requires_an_editable_control():
    button = Element(2, "Button", "Save", enabled=True)
    verdict = guard(parse_action('{"action":"set_value","id":2,"text":"x"}'), observation(button))
    assert not verdict.ok


def test_missing_id_is_refused():
    button = Element(2, "Button", "Save", enabled=True)
    verdict = guard(parse_action('{"action":"click","id":9}'), observation(button))
    assert not verdict.ok


def test_disabled_control_is_refused():
    button = Element(2, "Button", "Save", enabled=False)
    verdict = guard(parse_action('{"action":"click","id":2}'), observation(button))
    assert not verdict.ok


def test_done_ignores_a_stale_id():
    button = Element(2, "Button", "Save", enabled=True)
    verdict = guard(parse_action('{"action":"done","message":"ok","id":99}'), observation(button))
    assert verdict.ok


def test_table_strips_pipes_and_newlines():
    element = Element(1, "Text", "A|B", "x\ny")
    line = format_observation(observation(element)).splitlines()[-1]
    assert "A/B" in line
    assert "x y" in line
    assert "\n" not in line


def test_repo_does_not_contain_a_real_key():
    root = Path(__file__).resolve().parents[1]
    skip = {".venv", ".git", "__pycache__", ".pytest_cache", "build", "dist"}
    for path in root.rglob("*"):
        if any(part in skip for part in path.parts) or not path.is_file():
            continue
        if path.name == ".env":
            continue
        if path.stat().st_size > 1_000_000:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        assert "AI" + "zaSy" not in text, path
