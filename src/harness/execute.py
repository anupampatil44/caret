from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

from harness.actions import Action, literal_sendkeys, to_sendkeys
from harness.errors import ActionError
from harness.observe import Observation, Target, capture, resolve_window, runtime_id, short_role, top_level


class WindowsDesktop:
    """One target window. The first successful capture pins that process id."""

    def __init__(self, target: Target | None = None):
        self.target = target or Target()

    def capture(self) -> Observation:
        observation = capture(self.target)
        if self.target.pid is None:
            self.target.pid = observation.pid
        return observation

    def perform(self, action: Action, observation: Observation) -> str:
        if action.name == "focus_window":
            info = resolve_window(Target(title=action.title, process=action.process))
            activate(info.control)
            self.target = Target(title=info.title, process=info.process, pid=info.pid)
            return f"focused {info.title} ({info.process})"
        return perform(action, observation)


def perform(action: Action, observation: Observation) -> str:
    if action.name == "press":
        activate(observation.control)
        _send(to_sendkeys(action.keys or ""))
        return f"sent {action.keys}"
    element = observation.get(action.id or -1)
    if element is None or element.control is None:
        raise ActionError(f"#{action.id} is not live")
    _ensure_current(element)
    if action.name == "highlight":
        return "highlighted"
    if action.name == "click":
        return click_control(element.control)
    if action.name == "type":
        return type_text(element.control, action.text or "")
    if action.name == "set_value":
        return set_value(element.control, action.text or "")
    if action.name == "scroll":
        return scroll_control(element.control, action.direction or "down", action.amount or 3)
    raise ActionError(f"cannot perform {action.name}")


def click_control(control) -> str:
    auto = _auto()
    invoke = _pattern(control, auto.PatternId.InvokePattern)
    if invoke is not None:
        try:
            if invoke.Invoke(waitTime=0.05):
                return "invoked"
        except Exception:
            pass
    legacy = _pattern(control, auto.PatternId.LegacyIAccessiblePattern)
    if legacy is not None:
        try:
            if legacy.DoDefaultAction(waitTime=0.05):
                return "default action"
        except Exception:
            pass
    try:
        control.Click(simulateMove=False, waitTime=0.05)
    except Exception as exc:
        raise ActionError("could not click that control") from exc
    return "clicked"


def set_value(control, text: str) -> str:
    auto = _auto()
    value_pattern = _pattern(control, auto.PatternId.ValuePattern)
    if value_pattern is not None:
        try:
            read_only = bool(value_pattern.IsReadOnly)
        except Exception:
            read_only = False
        if not read_only:
            try:
                if value_pattern.SetValue(text, waitTime=0.05):
                    return "value pattern"
            except Exception:
                pass
    legacy = _pattern(control, auto.PatternId.LegacyIAccessiblePattern)
    if legacy is not None:
        try:
            if legacy.SetValue(text, waitTime=0.05):
                return "legacy value"
        except Exception:
            pass
    activate(control)
    _send("{Ctrl}a")
    _send(literal_sendkeys(text))
    return "keystrokes"


def type_text(control, text: str) -> str:
    activate(control)
    _send(literal_sendkeys(text))
    return "keystrokes"


def scroll_control(control, direction: str, amount: int) -> str:
    auto = _auto()
    pattern = _pattern(control, auto.PatternId.ScrollPattern)
    if pattern is None:
        raise ActionError("this control cannot scroll")
    horizontal, vertical = _scroll_amounts(auto, direction)
    steps = min(max(amount, 1), 10)
    for _ in range(steps):
        try:
            ok = pattern.Scroll(horizontal, vertical, waitTime=0.02)
        except Exception as exc:
            raise ActionError("scroll failed") from exc
        if not ok:
            raise ActionError("scroll failed")
    return f"scrolled {direction} x{steps}"


def activate(control) -> None:
    if control is None:
        raise ActionError("no window to focus")
    top = top_level(control)
    try:
        if hasattr(top, "SetActive"):
            top.SetActive(waitTime=0.05)
    except Exception:
        pass
    try:
        hwnd = int(top.NativeWindowHandle or 0)
    except Exception:
        hwnd = 0
    force_foreground(hwnd)
    try:
        control.SetFocus()
    except Exception:
        pass
    time.sleep(0.12)


def force_foreground(hwnd: int) -> None:
    if not hwnd:
        return
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
    user32.AllowSetForegroundWindow.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.AttachThreadInput.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.restype = wintypes.BOOL
    try:
        user32.AllowSetForegroundWindow(0xFFFFFFFF)
        foreground = user32.GetForegroundWindow()
        current = kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
        attached = bool(other and other != current and user32.AttachThreadInput(current, other, True))
        user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        if attached:
            user32.AttachThreadInput(current, other, False)
    except Exception:
        return


def _ensure_current(element) -> None:
    control = element.control
    try:
        name = control.Name or ""
        role = short_role(control.ControlTypeName or "")
    except Exception as exc:
        raise ActionError(f"#{element.id} disappeared") from exc
    if name != (element.name or "") or role != element.role:
        raise ActionError(
            f"#{element.id} changed from {element.role} {element.name!r} to {role} {name!r}"
        )
    _ = runtime_id(control)


def _scroll_amounts(auto, direction: str) -> tuple[int, int]:
    none = auto.ScrollAmount.NoAmount
    large_up = auto.ScrollAmount.LargeDecrement
    large_down = auto.ScrollAmount.LargeIncrement
    if direction == "up":
        return none, large_up
    if direction == "down":
        return none, large_down
    if direction == "left":
        return large_up, none
    return large_down, none


def _send(keys: str) -> None:
    if not keys:
        return
    auto = _auto()
    try:
        auto.SendKeys(keys, interval=0.01, waitTime=0.05)
    except Exception as exc:
        raise ActionError("could not send keystrokes") from exc


def _pattern(control, pattern_id: int):
    try:
        return control.GetPattern(pattern_id)
    except Exception:
        return None


def _auto():
    import uiautomation as auto

    return auto
