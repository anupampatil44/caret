import subprocess
import sys
import time
import uuid

import pytest

pytest.importorskip("uiautomation")

from harness.agent import diagnose
from harness.config import load_settings
from harness.errors import TargetError
from harness.execute import set_value
from harness.observe import Target, capture, list_windows, read_value
from harness.providers import build_provider

TOKEN = "cu-harness-ok"
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows UI Automation only")


@pytest.fixture
def sample_window():
    title = f"CU Harness Target {uuid.uuid4().hex[:8]}"
    proc = subprocess.Popen([sys.executable, "-m", "harness.sample_window", title])
    window_pid = None
    try:
        observation = _wait_for_editor(proc, title)
        window_pid = observation.pid
        yield observation
    finally:
        for pid in {proc.pid, window_pid}:
            if pid:
                subprocess.run(["taskkill", "/F", "/PID", str(pid), "/T"], capture_output=True, check=False)
        proc.wait(timeout=5)


def test_ui_automation_lists_a_window():
    assert list_windows()


def test_set_value_round_trips_in_sample_window(sample_window):
    observation = sample_window
    element = _editor(observation)
    how = set_value(element.control, TOKEN)
    found = _wait_for_token(observation.pid)
    assert TOKEN in found, f"{how} left {found!r}"


def test_gemini_diagnoses_sample_window(sample_window):
    observation = sample_window
    try:
        settings = load_settings()
    except Exception as exc:
        pytest.skip(f"no model settings: {exc}")
    result = diagnose(
        build_provider(settings),
        observation,
        "What is this window, in one sentence?",
    )
    assert result.summary
    assert result.action.name
    print(f"summary={result.summary}")
    print(f"proposed={result.action.line()} guard={result.guard_reason or 'ok'}")


def _wait_for_editor(proc, title: str):
    deadline = time.time() + 12
    last_roles = ""
    while time.time() < deadline:
        if proc.poll() is not None:
            pytest.fail(f"sample window exited with code {proc.returncode}")
        matches = [
            item
            for item in list_windows()
            if item.title == title and item.process.casefold() == "python.exe"
        ]
        if not matches:
            time.sleep(0.2)
            continue
        try:
            observation = capture(Target(pid=matches[0].pid, title=title))
        except TargetError:
            time.sleep(0.2)
            continue
        last_roles = ", ".join(f"{item.id}:{item.role}:{item.name}" for item in observation.elements)
        if _editor(observation, required=False) is not None:
            return observation
        time.sleep(0.2)
    pytest.fail(f"sample editor did not appear. Saw: {last_roles}")


def _editor(observation, required: bool = True):
    for element in observation.elements:
        if element.role == "Edit":
            return element
    if required:
        pytest.fail("no Edit control")
    return None


def _wait_for_token(pid: int) -> str:
    deadline = time.time() + 4
    last = ""
    while time.time() < deadline:
        observation = capture(Target(pid=pid))
        element = _editor(observation, required=False)
        if element is not None:
            last = element.value or read_value(element.control, element.role)
            if TOKEN in last:
                return last
        time.sleep(0.2)
    return last
