import subprocess
import sys
import time
import uuid

import pytest

pytest.importorskip("uiautomation")

from harness.chat import chat_turn
from harness.config import load_settings
from harness.errors import TargetError
from harness.execute import WindowsDesktop
from harness.observe import Target, capture, list_windows, read_value
from harness.providers import build_provider

TOKEN = "cu-hello"
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows UI Automation only")


def test_chat_window_smoke():
    from harness.app import main

    assert main(["--smoke"]) == 0


def test_chat_sets_the_sample_name():
    try:
        settings = load_settings()
    except Exception as exc:
        pytest.skip(str(exc))
    title = f"CU Harness Target {uuid.uuid4().hex[:8]}"
    proc = subprocess.Popen([sys.executable, "-m", "harness.sample_window", title])
    window_pid = None
    try:
        observation = _wait(proc, title)
        window_pid = observation.pid
        events = []
        result = chat_turn(
            f"Replace the Edit field with the exact text {TOKEN}. Then finish.",
            WindowsDesktop(Target(pid=window_pid, title=title)),
            build_provider(settings),
            execute=True,
            on_event=events.append,
            max_steps=4,
        )
        found = _read(window_pid)
        spoken = " | ".join(event.text for event in events if event.kind in {"say", "action", "error", "done"})
        assert TOKEN in found, f"status={result.status} value={found!r} events={spoken}"
    finally:
        for pid in {proc.pid, window_pid}:
            if pid:
                subprocess.run(["taskkill", "/F", "/PID", str(pid), "/T"], capture_output=True, check=False)


def _wait(proc, title: str):
    deadline = time.time() + 12
    while time.time() < deadline:
        if proc.poll() is not None:
            pytest.fail(f"sample window exited with {proc.returncode}")
        matches = [
            item
            for item in list_windows()
            if item.title == title and item.process.casefold() == "python.exe"
        ]
        if matches:
            try:
                observation = capture(Target(pid=matches[0].pid, title=title))
            except TargetError:
                time.sleep(0.2)
                continue
            if any(element.role == "Edit" for element in observation.elements):
                return observation
        time.sleep(0.2)
    pytest.fail("sample window did not appear")


def _read(pid: int) -> str:
    deadline = time.time() + 3
    last = ""
    while time.time() < deadline:
        observation = capture(Target(pid=pid))
        for element in observation.elements:
            if element.role == "Edit":
                last = element.value or read_value(element.control, element.role)
                if TOKEN in last:
                    return last
        time.sleep(0.2)
    return last
