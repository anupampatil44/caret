from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass, field
from typing import Any

from harness.actions import looks_secret
from harness.errors import ObserveError, TargetError

MAX_DEPTH = 12
MAX_VISITED = 2000
MAX_ELEMENTS = 120
MAX_LABELS = 40
VALUE_LIMIT = 80

KEEP_ROLES = {
    "Button",
    "Edit",
    "Document",
    "MenuItem",
    "ListItem",
    "CheckBox",
    "RadioButton",
    "ComboBox",
    "Hyperlink",
    "TabItem",
    "TreeItem",
    "SplitButton",
    "Slider",
    "Spinner",
    "MenuBar",
}
LABEL_ROLES = {"Text", "Header", "StatusBar"}
VALUE_ROLES = {"Edit", "Document", "ComboBox", "Spinner"}
TEXT_PATTERN_ROLES = {"Edit", "Document"}
SKIP_CLASS = {
    "Progman",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "WorkerW",
}

_PROCESS_NAMES: dict[int, str] = {}


@dataclass
class Element:
    id: int
    role: str
    name: str
    value: str = ""
    enabled: bool = True
    rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    automation_id: str = ""
    runtime_id: tuple = ()
    secret: bool = False
    control: Any = field(default=None, repr=False, compare=False)


@dataclass
class WindowInfo:
    title: str
    process: str
    pid: int
    class_name: str
    control: Any = field(default=None, repr=False, compare=False)


@dataclass
class Target:
    title: str | None = None
    process: str | None = None
    pid: int | None = None


@dataclass
class Observation:
    window_title: str
    process_name: str
    pid: int
    elements: list[Element]
    control: Any = field(default=None, repr=False, compare=False)

    def get(self, element_id: int) -> Element | None:
        for element in self.elements:
            if element.id == element_id:
                return element
        return None


def require_windows() -> None:
    if sys.platform != "win32":
        raise ObserveError("This harness reads the Windows UI Automation tree and only runs on Windows.")


def list_windows() -> list[WindowInfo]:
    require_windows()
    auto = _auto()
    try:
        children = auto.GetRootControl().GetChildren()
    except Exception as exc:
        raise ObserveError("Could not read the desktop accessibility tree.") from exc
    found = []
    for child in children:
        try:
            info = describe_window(child)
        except Exception:
            continue
        if info is not None:
            found.append(info)
    return found


def capture(target: Target | None = None) -> Observation:
    info = resolve_window(target or Target())
    try:
        elements = collect_elements(info.control)
    except Exception as exc:
        raise ObserveError(f"Could not read controls for {info.title}.") from exc
    return Observation(
        window_title=info.title,
        process_name=info.process,
        pid=info.pid,
        elements=elements,
        control=info.control,
    )


def resolve_window(target: Target) -> WindowInfo:
    title = (target.title or "").strip() or None
    process = (target.process or "").strip() or None
    if target.pid is None and title is None and process is None:
        return foreground_window()
    matches = []
    for info in list_windows():
        if target.pid is not None and info.pid != target.pid:
            continue
        if process is not None and not process_matches(process, info.process):
            continue
        if title is not None and title.casefold() not in info.title.casefold():
            continue
        if target.pid is None and title is None and process is None:
            continue
        matches.append(info)
    if not matches:
        raise TargetError("Couldn't find that window.")
    if len(matches) > 1:
        shown = ", ".join(window_label(item.title, item.process) for item in matches[:4])
        raise TargetError(f"Several windows match. Pick one from the menu. {shown}")
    return matches[0]


def foreground_window() -> WindowInfo:
    require_windows()
    auto = _auto()
    try:
        current = auto.GetForegroundControl()
    except Exception as exc:
        raise TargetError("Could not read the foreground window.") from exc
    if current is None:
        raise TargetError("No foreground window.")
    top = top_level(current)
    info = describe_window(top)
    if info is None:
        raise TargetError("The foreground window is not usable.")
    return info


_PROCESS_NAMES = {
    "chrome.exe": "Chrome",
    "msedge.exe": "Edge",
    "firefox.exe": "Firefox",
    "notepad.exe": "Notepad",
    "windowsterminal.exe": "Terminal",
    "explorer.exe": "File Explorer",
    "applicationframehost.exe": "Windows app",
    "store.exe": "Microsoft Store",
    "calculatorapp.exe": "Calculator",
    "winword.exe": "Word",
    "excel.exe": "Excel",
    "outlook.exe": "Outlook",
}


def window_label(title: str, process: str = "") -> str:
    """A name a person can read. File paths never become the label."""
    title = " ".join((title or "").split())
    process = (process or "").strip()
    pretty = _PROCESS_NAMES.get(process.casefold(), "")
    if not pretty and process:
        pretty = process.removesuffix(".exe").removesuffix(".EXE")
    path_like = (":\\" in title) or title.startswith("\\\\") or title.count("\\") >= 2
    if path_like or not title:
        return pretty or "Window"
    if len(title) > 42:
        title = title[:39].rstrip() + "…"
    if pretty and pretty.casefold() not in title.casefold():
        return f"{pretty} — {title}"
    return title


def other_window_lines(skip_pid: int | None, limit: int = 20) -> list[str]:
    lines = []
    for info in list_windows():
        if skip_pid is not None and info.pid == skip_pid:
            continue
        lines.append(window_label(info.title, info.process))
        if len(lines) >= limit:
            break
    return lines


def process_matches(wanted: str, actual: str) -> bool:
    want = wanted.casefold().strip()
    got = actual.casefold().strip()
    if not want:
        return False
    if want == got:
        return True
    if want.endswith(".exe"):
        return False
    return f"{want}.exe" == got


def top_level(control):
    auto = _auto()
    root_id = runtime_id(auto.GetRootControl())
    current = control
    seen: set[tuple] = set()
    while current is not None:
        ident = runtime_id(current)
        if ident and ident in seen:
            break
        if ident:
            seen.add(ident)
        try:
            if current.IsTopLevel():
                return current
        except Exception:
            pass
        try:
            parent = current.GetParentControl()
        except Exception:
            return current
        if parent is None:
            return current
        parent_id = runtime_id(parent)
        if root_id and parent_id == root_id:
            return current
        current = parent
    return control


def short_role(control_type_name: str) -> str:
    name = (control_type_name or "Unknown").strip()
    if name.endswith("Control"):
        name = name[: -len("Control")]
    return name or "Unknown"


def collect_elements(root) -> list[Element]:
    elements = [make_element(root, force=True)]
    budget = [MAX_LABELS]
    seen = {runtime_id(root)}
    visited = 0

    def walk(control, depth: int) -> None:
        nonlocal visited
        if depth > MAX_DEPTH or visited >= MAX_VISITED or len(elements) >= MAX_ELEMENTS:
            return
        try:
            children = control.GetChildren()
        except Exception:
            return
        for child in children:
            visited += 1
            ident = runtime_id(child)
            if ident and ident in seen:
                continue
            if ident:
                seen.add(ident)
            try:
                item = consider(child, budget)
            except Exception:
                item = None
            if item is not None:
                elements.append(item)
            if len(elements) >= MAX_ELEMENTS or visited >= MAX_VISITED:
                return
            walk(child, depth + 1)

    walk(root, 1)
    for index, element in enumerate(elements, start=1):
        element.id = index
    return elements


def consider(control, budget: list[int]) -> Element | None:
    role = short_role(_text(lambda: control.ControlTypeName))
    name = _text(lambda: control.Name).strip()
    automation_id = _text(lambda: control.AutomationId).strip()
    offscreen = _flag(lambda: control.IsOffscreen, False)
    keep = False
    if role in KEEP_ROLES and (name or automation_id or role in {"Edit", "Document"}):
        keep = True
    elif role in LABEL_ROLES and name and budget[0] > 0 and not offscreen:
        keep = True
        budget[0] -= 1
    elif role == "Window" and name:
        keep = True
    if not keep:
        return None
    if offscreen and role not in {"Edit", "Document"}:
        return None
    return make_element(control, role=role, name=name, automation_id=automation_id)


def make_element(control, force: bool = False, role: str | None = None, name: str | None = None, automation_id: str | None = None) -> Element:
    role = role if role is not None else short_role(_text(lambda: control.ControlTypeName))
    name = name if name is not None else _text(lambda: control.Name).strip()
    automation_id = automation_id if automation_id is not None else _text(lambda: control.AutomationId).strip()
    secret = looks_secret(name, automation_id)
    value = ""
    if not secret and (force or role in VALUE_ROLES):
        value = read_value(control, role if role in VALUE_ROLES else "")
    return Element(
        id=0,
        role=role or "Unknown",
        name=name,
        value=value,
        enabled=_flag(lambda: control.IsEnabled, True),
        rect=read_rect(control),
        automation_id=automation_id,
        runtime_id=runtime_id(control),
        secret=secret,
        control=control,
    )


def read_value(control, role: str = "") -> str:
    if role and role not in VALUE_ROLES:
        return ""
    auto = _auto()
    value_pattern = _pattern(control, auto.PatternId.ValuePattern)
    if value_pattern is not None:
        try:
            value = _clip_value(value_pattern.Value or "")
            if value:
                return value
        except Exception:
            pass
    if not role or role in TEXT_PATTERN_ROLES:
        text_pattern = _pattern(control, auto.PatternId.TextPattern)
        if text_pattern is not None:
            try:
                return _clip_value(text_pattern.DocumentRange.GetText(VALUE_LIMIT) or "")
            except Exception:
                pass
    legacy = _pattern(control, auto.PatternId.LegacyIAccessiblePattern)
    if legacy is not None:
        try:
            return _clip_value(legacy.Value or "")
        except Exception:
            pass
    return ""


def describe_window(control) -> WindowInfo | None:
    class_name = _text(lambda: control.ClassName)
    if class_name in SKIP_CLASS:
        return None
    title = _text(lambda: control.Name).strip()
    if not title or title == "Program Manager":
        return None
    if _flag(lambda: control.IsOffscreen, False):
        return None
    try:
        pid = int(control.ProcessId or 0)
    except Exception:
        return None
    if pid <= 0:
        return None
    try:
        hwnd = int(control.NativeWindowHandle or 0)
    except Exception:
        hwnd = 0
    if hwnd <= 0:
        return None
    return WindowInfo(
        title=title,
        process=process_name(pid),
        pid=pid,
        class_name=class_name,
        control=control,
    )


def process_name(pid: int) -> str:
    if pid in _PROCESS_NAMES:
        return _PROCESS_NAMES[pid]
    name = _query_process_name(pid)
    _PROCESS_NAMES[pid] = name
    return name


def runtime_id(control) -> tuple:
    try:
        value = control.GetRuntimeId()
    except Exception:
        return ()
    try:
        return tuple(int(part) for part in value)
    except Exception:
        return ()


def read_rect(control) -> tuple[int, int, int, int]:
    try:
        rect = control.BoundingRectangle
        return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
    except Exception:
        return (0, 0, 0, 0)


def _pattern(control, pattern_id: int):
    try:
        return control.GetPattern(pattern_id)
    except Exception:
        return None


def _auto():
    require_windows()
    import uiautomation as auto

    auto.SetGlobalSearchTimeout(1)
    return auto


def _query_process_name(pid: int) -> str:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return buffer.value.rsplit("\\", 1)[-1]
    finally:
        kernel32.CloseHandle(handle)


def _target_detail(title: str | None, process: str | None, pid: int | None) -> str:
    bits = []
    if title:
        bits.append(f"title {title!r}")
    if process:
        bits.append(f"process {process!r}")
    if pid is not None:
        bits.append(f"pid {pid}")
    return ", ".join(bits) or "the foreground window"


def _clip_value(text: str) -> str:
    return " ".join(str(text).split())[:VALUE_LIMIT]


def _text(reader) -> str:
    try:
        return str(reader() or "")
    except Exception:
        return ""


def _flag(reader, default: bool) -> bool:
    try:
        return bool(reader())
    except Exception:
        return default
