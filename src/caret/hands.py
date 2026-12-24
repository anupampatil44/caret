"""Clicks and types in another app's window.

Controls are pressed through Windows' accessibility interface where possible, so the pointer
stays still. Real keys and clicks are sent only when the right window is confirmed in front.
"""

from __future__ import annotations

import ctypes
import math
import re
import time
from collections.abc import Callable
from ctypes import wintypes

import uiautomation as auto

from caret.screen import Control, Window, front_window, kernel32, user32

user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
user32.GetAncestor.argtypes, user32.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
user32.SetForegroundWindow.argtypes = user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

INVOKE, TOGGLE, EXPAND, SELECT, VALUE, TEXT = 10000, 10015, 10005, 10010, 10002, 10014
KEYS = {"enter": "{Enter}", "return": "{Enter}", "tab": "{Tab}", "escape": "{Esc}", "esc": "{Esc}", "space": "{Space}", "backspace": "{Back}", "delete": "{Delete}",
        "up": "{Up}", "down": "{Down}", "left": "{Left}", "right": "{Right}", "home": "{Home}", "end": "{End}", "page up": "{PageUp}", "page down": "{PageDown}",
        "plus": "{Add}", "minus": "{Subtract}", **{f"f{n}": f"{{F{n}}}" for n in range(1, 13)}}
HOLD = {"ctrl": "{Ctrl}", "control": "{Ctrl}", "shift": "{Shift}", "alt": "{Alt}"}  # never the Windows key


class HandsError(Exception):
    """The click or typing did not happen. The message is safe to show."""


def focus(window: Window) -> None:
    """Bring the window to the front, and make sure it really is there before anything is typed."""
    if not window.exists:
        raise HandsError(f"{window.title} was closed.")
    if _is_front(window):
        return
    if user32.IsIconic(window.handle):
        user32.ShowWindow(window.handle, 9)
    # Windows only lets the app with the latest input switch windows. Key 0xE8 means nothing to any app.
    user32.keybd_event(0xE8, 0, 0, None)
    user32.keybd_event(0xE8, 0, 2, None)
    user32.SetForegroundWindow(window.handle)
    deadline = time.monotonic() + 1.5
    while not _is_front(window):
        if time.monotonic() > deadline:
            raise HandsError(f"Windows didn't let Caret switch to {window.title}. Click that window, then try again.")
        time.sleep(0.05)


def click(window: Window, control: Control) -> None:
    item = _current(control)
    # In lists and trees "select" is what a click does. Elsewhere it would skip the action.
    order = (SELECT, INVOKE, EXPAND) if control.kind in {"ListItem", "TreeItem", "TabItem", "RadioButton"} else (INVOKE, TOGGLE, EXPAND, SELECT)
    for number in order:
        try:
            pattern = item.GetPattern(number)
            if pattern is None:
                continue
            getattr(pattern, {INVOKE: "Invoke", TOGGLE: "Toggle", EXPAND: "Expand", SELECT: "Select"}[number])(waitTime=0)
            return
        except Exception:  # the app said no, so try the next way
            continue
    focus(window)
    left, top, right, bottom = control.rect
    x, y = (left + right) // 2, (top + bottom) // 2
    under = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2)  # 2 = the top-level window
    if right <= left or under != window.handle:
        raise HandsError(f"Something is covering “{control.name}”.")
    auto.Click(x, y, waitTime=0)


def slide(control: Control, value: float) -> float | None:
    """Moves a slider and returns where it was, or None when it can't be moved."""
    try:
        pattern = _current(control).GetPattern(auto.PatternId.RangeValuePattern)
        before = pattern.Value
        return before if pattern.SetValue(value, waitTime=0) else None
    except Exception:  # the app said no
        return None


def fill(window: Window, control: Control, text: str) -> None:
    """Replace what is in a field, or add to the end of a document.

    Always with real typing. Setting the text directly looks right on screen, but some windows
    never notice: Save As kept its suggested name and would have saved to the wrong file.
    """
    if control.password:
        raise HandsError("Caret doesn't type passwords. Type it yourself, then ask again.")
    item = _current(control)
    focus(window)
    item.SetFocus()
    auto.SendKeys("{Ctrl}{End}" if control.kind == "Document" else "{Ctrl}a{Delete}", waitTime=0.05)
    before = _text(item)
    # Fast typing can garble letters: Notepad once turned "milk" into "iilk". So read it back, and retry slower.
    for pause in (0.01, 0.04):
        write(window, text, pause)
        time.sleep(0.15)
        after = _text(item)
        if before is None or after is None or after.rstrip().endswith(text.rstrip()):
            return
        for _ in range(len(after) - len(before)):
            auto.SendKeys("{Back}", interval=0, waitTime=0.01)
    raise HandsError(f"“{control.name or 'That field'}” didn't accept the text correctly, so Caret took it out again.")


def _text(item: auto.Control) -> str | None:
    """What a field holds now, or None when the app doesn't say."""
    try:
        pattern = item.GetPattern(VALUE)
        return pattern.Value if pattern is not None else item.GetPattern(TEXT).DocumentRange.GetText(-1)
    except Exception:
        return None


def write(window: Window, text: str, pause: float = 0.01) -> None:
    for character in text:
        if not _is_front(window):
            raise HandsError("Another window came to the front, so Caret stopped typing.")
        auto.SendUnicodeChar(character)
        time.sleep(pause)


def press(window: Window, keys: str) -> None:
    focus(window)
    auto.SendKeys(parse_keys(keys), waitTime=0.05)


def uncovered(window: Window, lines: list[list[tuple[int, int]]]) -> bool:
    """Whether every point of a drawing would land on this window, and not on something in front of it."""
    return all(user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2) == window.handle for line in lines for x, y in line)


def draw(window: Window, lines: list[list[tuple[int, int]]], check: Callable[[], None]) -> None:
    """Draws with the mouse button held down. Lets go at once if another window appears, the user takes the mouse, or `check` raises."""
    focus(window)
    if not uncovered(window, lines):
        raise HandsError(f"Something is covering {window.title}, so Caret didn't draw.")
    down, up = (0x0008, 0x0010) if user32.GetSystemMetrics(23) else (0x0002, 0x0004)  # Windows can swap the buttons for left-handed people
    for line in lines:
        check()
        if not _is_front(window):
            raise HandsError("Another window came to the front, so Caret stopped drawing.")
        _move(*line[0])
        time.sleep(0.02)
        user32.mouse_event(down, 0, 0, 0, None)
        try:
            last = line[0]
            for x, y in _close_together(line):
                check()
                if not _is_front(window):
                    raise HandsError("Another window came to the front, so Caret stopped drawing.")
                now = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(now))
                if math.dist((now.x, now.y), last) > 25:
                    raise HandsError("You moved the mouse, so Caret stopped drawing.")
                _move(x, y)
                last = x, y
                time.sleep(0.004)
        finally:
            user32.mouse_event(up, 0, 0, 0, None)
        time.sleep(0.02)


def _move(x: int, y: int) -> None:
    """Real mouse movement. Paint ignores SetCursorPos, so a circle drawn with it came out as a dot."""
    left, top, width, height = (user32.GetSystemMetrics(number) for number in (76, 77, 78, 79))  # all the screens together
    user32.mouse_event(0xE001, math.ceil((x - left) * 65536 / width), math.ceil((y - top) * 65536 / height), 0, None)  # move, absolute, across all screens, without merging


def _close_together(line: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The line with extra points, so a fast pen doesn't leave gaps or cut corners."""
    points = []
    for (x1, y1), (x2, y2) in zip(line, line[1:]):
        parts = max(1, round(math.dist((x1, y1), (x2, y2)) / 6))
        points += [(round(x1 + (x2 - x1) * part / parts), round(y1 + (y2 - y1) * part / parts)) for part in range(1, parts + 1)]
    return points


def close(window: Window) -> None:
    """The same as pressing the X, so the app can still ask about unsaved work."""
    user32.PostMessageW(window.handle, 0x0010, 0, 0)


def parse_keys(keys: str) -> str:
    """"ctrl+shift+s" as uiautomation writes it. Only plain keys and shortcuts are allowed."""
    *held, last = re.split(r"\s*\+\s*", keys.casefold().strip().removesuffix(" key"))
    if any(name not in HOLD for name in held) or not (last in KEYS or re.fullmatch(r"[a-z0-9]", last)):
        raise HandsError(f"Caret can't press “{keys}”.")
    return "".join(HOLD[name] for name in held) + KEYS.get(last, last)


def _current(control: Control) -> auto.Control:
    """The live control, if it is still the one the model was shown."""
    try:
        item = auto.Control.CreateControlFromElement(control.element)
        if " ".join((item.Name or "").split())[:20] == control.name.rstrip("…")[:20] and item.IsEnabled:
            return item
    except Exception:
        pass
    raise HandsError(f"“{control.name}” changed before Caret could use it.")


def _is_front(window: Window) -> bool:
    front = front_window()
    return front is not None and front.handle == window.handle
