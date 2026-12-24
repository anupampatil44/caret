"""Reads open windows and the controls inside them. Nothing here clicks or types."""

from __future__ import annotations

import ctypes
import struct
import zlib
from ctypes import wintypes
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any

import comtypes.client
import comtypes.gen
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
import uiautomation as auto

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
gdi32 = ctypes.WinDLL("gdi32")
_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [_EnumProc, wintypes.LPARAM]
user32.IsWindowVisible.argtypes = user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetForegroundWindow.restype = wintypes.HWND
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
user32.GetDC.argtypes, user32.GetDC.restype = [wintypes.HWND], wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes, gdi32.CreateCompatibleBitmap.restype = [wintypes.HDC, ctypes.c_int, ctypes.c_int], wintypes.HBITMAP
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
gdi32.BitBlt.argtypes = [wintypes.HDC, *[ctypes.c_int] * 4, wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
gdi32.DeleteObject.argtypes, gdi32.DeleteDC.argtypes = [wintypes.HGDIOBJ], [wintypes.HDC]
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]

SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
MOST_CONTROLS = 250
VALUE_LIMIT = 80

# Windows UI Automation property numbers.
NAME, KIND, ENABLED, OFFSCREEN, PASSWORD, RECT = 30005, 30003, 30010, 30022, 30019, 30001
HAS_VALUE, VALUE, HAS_TOGGLE, TOGGLE, HAS_SELECT, SELECTED = 30043, 30045, 30041, 30086, 30036, 30079
ID, CLASS = 30011, 30012
CACHED = (ID, CLASS, NAME, KIND, ENABLED, OFFSCREEN, PASSWORD, RECT, HAS_VALUE, VALUE, HAS_TOGGLE, TOGGLE, HAS_SELECT, SELECTED)
KINDS = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Hyperlink", 50007: "ListItem", 50011: "MenuItem",
         50013: "RadioButton", 50015: "Slider", 50016: "Spinner", 50019: "TabItem", 50024: "TreeItem", 50029: "DataItem", 50030: "Document",
         50031: "SplitButton"}
WITH_VALUE = {"Edit", "ComboBox", "Document", "Spinner", "Slider"}


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    process: str
    pid: int

    @property
    def exists(self) -> bool:
        return bool(user32.IsWindow(self.handle))


@dataclass(frozen=True)
class Control:
    kind: str
    name: str
    value: str = ""
    state: str = ""
    password: bool = False
    id: str = ""  # the app's own name for it, the same in every language
    rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    element: Any = field(default=None, repr=False, compare=False)

    def describe(self) -> str:
        """The one line the model sees."""
        text = f'{self.kind} "{self.name}"'
        if self.password:
            return text + " (password)"
        shown = self.value or self.state
        return f'{text} = "{shown}"' if shown else text


def list_windows() -> list[Window]:
    """Open windows a person could switch to, front to back."""
    found: list[Window] = []

    @_EnumProc
    def visit(handle, _):
        window = _describe(handle)
        if window is not None:
            found.append(window)
        return True

    user32.EnumWindows(visit, 0)
    return found


def front_window() -> Window | None:
    return _describe(user32.GetForegroundWindow())


def read_controls(window: Window) -> list[Control]:
    """Usable controls in screen order. One request fetches everything, instead of one per control."""
    client = _client()
    request = client.CreateCacheRequest()
    for number in CACHED:
        request.AddProperty(number)
    usable = client.CreateAndCondition(client.CreatePropertyCondition(ENABLED, True), client.CreatePropertyCondition(OFFSCREEN, False))
    kinds = client.CreateOrConditionFromArray([client.CreatePropertyCondition(KIND, number) for number in KINDS])
    root = client.ElementFromHandle(window.handle)
    elements = root.FindAllBuildCache(4, client.CreateAndCondition(usable, kinds), request)  # 4 = all descendants
    controls = []
    for index in range(elements.Length):
        control = _control(elements.GetElement(index))
        if control is None:
            continue
        if controls and _same_place(controls[-1], control):  # Paint wraps every shape button in a list item of the same name
            controls[-1] = replace(control, state=control.state or controls[-1].state)
        else:
            controls.append(control)
        if len(controls) >= MOST_CONTROLS:
            break
    return controls


def _same_place(outer: Control, inner: Control) -> bool:
    return (inner.kind == "Button" and inner.name == outer.name and outer.kind in {"ListItem", "TreeItem", "DataItem", "TabItem"}
            and all(out <= into for out, into in zip(outer.rect[:2], inner.rect[:2])) and all(out >= into for out, into in zip(outer.rect[2:], inner.rect[2:])))


def canvas(window: Window) -> tuple[int, int, int, int] | None:
    """The part of Paint's picture that is on screen. Paint gives it the same id in every language."""
    client = _client()
    found = client.ElementFromHandle(window.handle).FindFirst(4, client.CreateAndCondition(client.CreatePropertyCondition(ID, "image"), client.CreatePropertyCondition(KIND, 50026)))
    if not found:
        return None
    area = found.CurrentBoundingRectangle
    return area.left, area.top, area.right, area.bottom


def one_colour(area: tuple[int, int, int, int]) -> bool:
    """True when this part of the screen is completely empty. The picture of it is compared here and thrown away."""
    pixels = _pixels(area)
    return bool(pixels) and pixels == pixels[:4] * (len(pixels) // 4)


def empty_part(area: tuple[int, int, int, int], cell: int = 16) -> tuple[int, int, int, int] | None:
    """The biggest empty rectangle in this part of the screen, for drawing beside what is already there."""
    left, top, right, bottom = area
    pixels, wide = _pixels(area), right - left
    if not pixels:
        return None
    columns, rows = wide // cell, (bottom - top) // cell
    starts = [(row * cell * wide + column * cell) * 4 for row in range(rows) for column in range(columns)]
    colours = [pixels[start : start + 4] for start in starts]
    paper = max(set(colours), key=colours.count, default=b"") * cell
    best, heights = (0, (0, 0, 0, 0)), [0] * columns
    for row in range(rows):
        for column in range(columns):
            start = starts[row * columns + column]
            clear = all(pixels[at : at + cell * 4] == paper for at in range(start, start + cell * wide * 4, wide * 4))
            heights[column] = heights[column] + 1 if clear else 0
        for first in range(columns):
            lowest = heights[first]
            for last in range(first, columns):
                lowest = min(lowest, heights[last])
                if not lowest:
                    break
                # A square has more room for a picture than a long strip of the same size.
                room = min(last - first + 1, lowest * 2) * min(lowest, (last - first + 1) * 2)
                if room > best[0]:
                    best = room, (left + first * cell, top + (row + 1 - lowest) * cell, left + (last + 1) * cell, top + (row + 1) * cell)
    return best[1] if best[0] else None


def picture(area: tuple[int, int, int, int], widest: int = 520) -> bytes:
    """This part of the screen as a small PNG for the model on this PC. It's kept in memory only and never saved."""
    pixels, wide = _pixels(area), area[2] - area[0]
    if not pixels:
        return b""
    step = -(-wide // widest)
    lines, across = [], len(range(0, wide, step))
    for start in range(0, len(pixels), wide * 4 * step):
        row, line = pixels[start : start + wide * 4], bytearray(across * 3)
        line[0::3], line[1::3], line[2::3] = row[2 :: 4 * step], row[1 :: 4 * step], row[0 :: 4 * step]
        lines.append(b"\0" + bytes(line))

    def part(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", across, len(lines), 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(b"".join(lines))) + part(b"IEND", b"")


def _pixels(area: tuple[int, int, int, int]) -> bytes:
    """This part of the screen, 4 bytes per pixel, from the top row down."""
    left, top, right, bottom = area
    wide, tall = right - left, bottom - top
    if wide <= 0 or tall <= 0:
        return b""
    screen, header = user32.GetDC(None), (wintypes.DWORD * 10)(40, wide, -tall & 0xFFFFFFFF, 32 << 16 | 1)  # 32 bits per pixel, one layer
    memory, picture, pixels = gdi32.CreateCompatibleDC(screen), gdi32.CreateCompatibleBitmap(screen, wide, tall), (ctypes.c_char * (wide * tall * 4))()
    try:
        before = gdi32.SelectObject(memory, picture)
        copied = gdi32.BitBlt(memory, 0, 0, wide, tall, screen, left, top, 0x00CC0020)
        gdi32.SelectObject(memory, before)
        read = gdi32.GetDIBits(memory, picture, 0, tall, pixels, header, 0)
    finally:
        gdi32.DeleteObject(picture)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)
    return pixels.raw if copied and read else b""


@lru_cache(maxsize=1)
def _client():
    auto.uiautomation._AutomationClient.instance()  # prepares the interface used below
    client = comtypes.client.CreateObject("{e22ad333-b25f-460c-83d0-0581107395c9}", interface=comtypes.gen.UIAutomationClient.IUIAutomation2)
    client.ConnectionTimeout = client.TransactionTimeout = 4000  # milliseconds, so a stuck window can't freeze Caret
    return client


def _control(element) -> Control | None:
    read = element.GetCachedPropertyValue
    kind = KINDS.get(read(KIND), "")
    name = _short(read(NAME))
    # In file lists every row holds hidden "Name" boxes, and typing in one renames that file.
    if not kind or read(CLASS) == "UIProperty" or (not name and kind not in {"Edit", "Document"}):
        return None
    password = bool(read(PASSWORD))
    value = state = ""
    # A password is never read, not even its length.
    if not password and kind in WITH_VALUE and read(HAS_VALUE):
        value = _short(read(VALUE))
    if read(HAS_TOGGLE):
        state = {0: "Off", 1: "On"}.get(read(TOGGLE), "")
    elif read(HAS_SELECT) and read(SELECTED):
        state = "Selected"
    left, top, width, height = (int(part) for part in read(RECT))
    return Control(kind, name, value, state, password, str(read(ID) or ""), (left, top, left + width, top + height), element)


def _describe(handle) -> Window | None:
    if not handle or not user32.IsWindowVisible(handle):
        return None
    cloaked = wintypes.DWORD()  # Store apps leave invisible windows behind; Windows calls them cloaked.
    dwmapi.DwmGetWindowAttribute(handle, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    kind, title = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(512)
    user32.GetClassNameW(handle, kind, 256)
    user32.GetWindowTextW(handle, title, 512)
    if cloaked.value or kind.value in SHELL_CLASSES or not title.value.strip():
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    return Window(int(handle), title.value.strip(), _process_name(pid.value), pid.value)


class _Key(ctypes.Structure):
    _fields_ = [("group", GUID), ("number", wintypes.DWORD)]


class _Value(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_ushort), ("unused", ctypes.c_ushort * 3), ("text", ctypes.c_wchar_p), ("more", ctypes.c_void_p)]


class _Properties(IUnknown):
    _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
    _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], ctypes.POINTER(wintypes.DWORD))),
                 COMMETHOD([], HRESULT, "GetAt", (["in"], wintypes.DWORD), (["out"], ctypes.POINTER(_Key))),
                 COMMETHOD([], HRESULT, "GetValue", (["in"], ctypes.POINTER(_Key)), (["in"], ctypes.POINTER(_Value)))]


def app_ids(window: Window) -> tuple[list[str], str]:
    """The ids Windows groups this window under on the taskbar, and the path of its program."""
    ids, path, properties = [], "", ctypes.POINTER(_Properties)()
    if not ctypes.windll.shell32.SHGetPropertyStoreForWindow(wintypes.HWND(window.handle), ctypes.byref(_Properties._iid_), ctypes.byref(properties)):
        value = _Value()
        properties.GetValue(ctypes.byref(_Key(GUID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)), ctypes.byref(value))
        if value.kind == 31:  # text
            ids.append(value.text)
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(value))
    if process := kernel32.OpenProcess(0x1000, False, window.pid):
        try:
            size, text = wintypes.DWORD(512), ctypes.create_unicode_buffer(512)
            if not kernel32.GetApplicationUserModelId(wintypes.HANDLE(process), ctypes.byref(size), text):
                ids.append(text.value)
            path = _process_path(process)
        finally:
            kernel32.CloseHandle(process)
    return ids, path


def _process_name(pid: int) -> str:
    process = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return ""
    try:
        return _process_path(process).rsplit("\\", 1)[-1]
    finally:
        kernel32.CloseHandle(process)


def _process_path(process) -> str:
    size = wintypes.DWORD(1024)
    path = ctypes.create_unicode_buffer(size.value)
    return path.value if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)) else ""


def _short(text) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= VALUE_LIMIT else text[: VALUE_LIMIT - 1] + "…"
