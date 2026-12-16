import threading

from harness.actions import parse_action
from harness.chat import ChatSession, chat_turn, extract_reply
from harness.errors import ActionError, ProviderError
from harness.observe import Element, Observation
from harness.routing import choose_window
from harness.settings import Preferences, load_preferences, save_preferences, write_stored_key, read_stored_key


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
    assert session.lines[-1].startswith("Caret:")


class FlakyDesktop(FakeDesktop):
    def perform(self, action, observation):
        self.performed.append(action.name)
        if len(self.performed) == 1:
            raise ActionError("that control moved")
        return "ok"


def test_a_failed_step_gets_another_try():
    desk = FlakyDesktop()
    provider = Scripted(
        [
            '{"say":"Trying the name field.","action":{"action":"set_value","id":2,"text":"Ada"}}',
            '{"say":"Trying again.","action":{"action":"set_value","id":2,"text":"Ada"}}',
            '{"say":"Set.","action":{"action":"done","message":"finished"}}',
        ]
    )
    result = chat_turn("set the name", desk, provider, execute=True, on_event=lambda _event: None)
    assert result.status == "done"
    assert desk.performed == ["set_value", "set_value"]


def test_browser_tab_titled_caret_is_not_the_target():
    windows = [
        type("W", (), {"pid": 3, "process": "chrome.exe", "title": "caret - Google Search - Google Chrome"})(),
    ]
    assert choose_window("open my email", windows, skip_pid=1) is None


def test_calc_alias_selects_calculator():
    windows = [
        type("W", (), {"pid": 4, "process": "Notepad.exe", "title": "Untitled - Notepad"})(),
        type("W", (), {"pid": 9, "process": "CalculatorApp.exe", "title": "Calculator"})(),
    ]
    chosen = choose_window("what's 12 times 4 on calc", windows, skip_pid=1)
    assert chosen.title == "Calculator"


def test_retired_lite_model_is_replaced(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.settings.app_dir", lambda: tmp_path)
    (tmp_path / "settings.json").write_text(
        '{"provider":"gemini","model":"gemini-3.5-flash-lite"}',
        encoding="utf-8",
    )
    assert load_preferences().model == "gemini-3.8-flash"


def test_open_app_rejects_unknown_programs(monkeypatch):
    from harness.apps import InstalledApp, resolve_app
    from harness.guard import guard

    catalog = [
        InstalledApp("Google Chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe", "uninstall"),
        InstalledApp("Microsoft Outlook", r"C:\Outlook\OUTLOOK.EXE", "shortcut"),
        InstalledApp("Windows PowerShell", r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "shortcut"),
        InstalledApp("Mail", r"C:\Mail\Mail.lnk", "shortcut"),
    ]
    monkeypatch.setattr("harness.guard.resolve_app", lambda query: resolve_app(query, catalog))
    desktop = Observation("Demo", "demo.exe", 1, [])
    allowed = guard(parse_action('{"action":"open_app","title":"Calculator"}'), desktop)
    chrome = guard(parse_action('{"action":"open_app","title":"Chrome"}'), desktop)
    blocked = guard(parse_action('{"action":"open_app","title":"powershell"}'), desktop)
    missing = guard(parse_action('{"action":"open_app","title":"Not A Real Program"}'), desktop)
    assert allowed.ok
    assert chrome.ok
    assert not blocked.ok
    assert not missing.ok


def test_email_request_searches_installed_apps():
    from harness.apps import InstalledApp, app_from_request

    catalog = [
        InstalledApp("Google Chrome", r"C:\chrome\chrome.exe", "uninstall"),
        InstalledApp("Microsoft Outlook", r"C:\Outlook\OUTLOOK.EXE", "shortcut"),
    ]
    assert app_from_request("open my email", catalog).name == "Microsoft Outlook"
    assert app_from_request("check my email", catalog).name == "Microsoft Outlook"
    assert app_from_request("what's 12 times 4 on calc", catalog) is None


def test_shortcut_and_exe_for_the_same_app_are_one_match():
    from harness.apps import InstalledApp, resolve_app

    catalog = [
        InstalledApp("chrome", r"C:\chrome\chrome.exe", "app_path"),
        InstalledApp("Google Chrome", r"C:\menu\Google Chrome.lnk", "shortcut"),
    ]
    hit = resolve_app("chrome", catalog)
    assert hit is not None
    assert "chrome" in hit.name.casefold()


def test_shell_is_never_an_installed_match():
    from harness.apps import InstalledApp, resolve_app

    catalog = [
        InstalledApp("Windows PowerShell", r"C:\Windows\System32\powershell.exe", "shortcut"),
        InstalledApp("Command Prompt", r"C:\Windows\System32\cmd.exe", "app_path"),
    ]
    assert resolve_app("powershell", catalog) is None
    assert resolve_app("command prompt", catalog) is None


def test_request_names_the_window():
    windows = [
        Element(1, "Window", "Notes"),
        type("W", (), {"pid": 4, "process": "Notepad.exe", "title": "Untitled - Notepad"})(),
        type("W", (), {"pid": 9, "process": "CalculatorApp.exe", "title": "Calculator"})(),
    ]
    # Element is not a window. Use only the window stand-ins.
    chosen = choose_window("add 2 and 2 in calculator", windows[1:], skip_pid=4)
    assert chosen.title == "Calculator"


def test_preferences_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.settings.app_dir", lambda: tmp_path)
    save_preferences(Preferences(provider="openai", model="gpt-test", onboarding_completed=True))
    loaded = load_preferences()
    assert loaded.provider == "openai"
    assert loaded.model == "gpt-test"
    write_stored_key("stored-key")
    assert read_stored_key() == "stored-key"
    assert "stored-key" not in (tmp_path / "settings.json").read_text(encoding="utf-8")


def test_listen_stays_inside_the_app():
    import sys

    import pytest

    from harness.voice import VoiceError, listen_once

    if sys.platform != "win32":
        pytest.skip("Windows SAPI only")
    try:
        listen_once(timeout=1.0)
    except VoiceError:
        return


def test_session_desktop_exposes_its_target():
    from harness.execute import SessionDesktop

    desktop = SessionDesktop(None, 5)
    assert desktop.target.pid is None


def test_window_menu_hides_file_paths():
    from harness.observe import window_label

    label = window_label(
        r"C:\Program Files\WindowsApps\Microsoft.WindowsStore_226\store.exe",
        "WindowsTerminal.exe",
    )
    assert "\\" not in label
    assert label == "Terminal"


def test_missing_window_does_not_dump_a_path():
    from harness.errors import TargetError
    from harness.observe import Target, resolve_window

    try:
        resolve_window(Target(title=r"C:\no\such\window", process="missing.exe"))
    except TargetError as exc:
        assert "\\" not in str(exc)
        assert "pid" not in str(exc).casefold()
    else:
        raise AssertionError("expected a miss")


def test_store_request_finds_microsoft_store():
    from harness.apps import InstalledApp, app_from_request

    catalog = [
        InstalledApp("Microsoft Store", r"C:\Store\Store.exe", "shortcut"),
        InstalledApp("Google Chrome", r"C:\chrome\chrome.exe", "uninstall"),
    ]
    assert app_from_request("open msft store", catalog).name == "Microsoft Store"
    assert app_from_request("open chrome", catalog).name == "Google Chrome"


def test_parakeet_model_is_outside_the_repo():
    from harness.parakeet import model_dir

    path = model_dir()
    assert "Caret" in path.parts
    assert "models" in path.parts
    assert "computer_use_model_playground" not in path.parts


def test_pcm_becomes_a_wav():
    import wave
    from io import BytesIO

    from harness.voice import pcm_to_wav

    wav = pcm_to_wav(b"\x00\x00" * 160)
    with wave.open(BytesIO(wav), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getframerate() == 16000
        assert handle.getnframes() == 160


def test_voice_does_not_open_powershell():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1].joinpath("src", "harness", "voice.py").read_text(encoding="utf-8")
    assert "subprocess" not in source
    assert "powershell.exe" not in source.casefold()


def test_highlight_action_parses():
    action = parse_action('{"action":"highlight","id":3}')
    assert action.line() == "highlight #3"
