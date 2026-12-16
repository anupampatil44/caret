"""A tiny window the harness can drive without touching any other app.

Run it with ``python -m harness.sample_window``. The process stays up until
the window is closed.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

WS_OVERLAPPEDWINDOW = 0x00CF0000
WS_VISIBLE = 0x10000000
WS_CHILD = 0x40000000
WS_BORDER = 0x00800000
ES_AUTOHSCROLL = 0x0080
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_COMMAND = 0x0111

CLASS_NAME = "CUHarnessTarget"
WINDOW_TITLE = "CU Harness Target"

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.RegisterClassW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.UpdateWindow.argtypes = [wintypes.HWND]
user32.UpdateWindow.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.c_void_p]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
user32.DispatchMessageW.restype = LRESULT
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


_CALLBACK = None


def _wndproc(hwnd, msg, wparam, lparam):
    if msg == WM_CLOSE:
        user32.DestroyWindow(hwnd)
        return 0
    if msg == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0
    if msg == WM_COMMAND:
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def main() -> int:
    global _CALLBACK
    title = sys.argv[1] if len(sys.argv) > 1 else WINDOW_TITLE
    _CALLBACK = WNDPROC(_wndproc)
    instance = kernel32.GetModuleHandleW(None)
    window_class = WNDCLASSW()
    window_class.lpfnWndProc = _CALLBACK
    window_class.hInstance = instance
    window_class.hbrBackground = 6
    window_class.lpszClassName = CLASS_NAME
    if not user32.RegisterClassW(ctypes.byref(window_class)):
        error = ctypes.get_last_error()
        if error != 1410:  # class is already registered in this process
            print(f"Could not register the sample window ({error}).")
            return 1
    hwnd = user32.CreateWindowExW(
        0,
        CLASS_NAME,
        title,
        WS_OVERLAPPEDWINDOW | WS_VISIBLE,
        120,
        120,
        460,
        220,
        None,
        None,
        instance,
        None,
    )
    if not hwnd:
        print(f"Could not create the sample window ({ctypes.get_last_error()}).")
        return 1
    edit_style = WS_CHILD | WS_VISIBLE | WS_BORDER | ES_AUTOHSCROLL
    user32.CreateWindowExW(0, "STATIC", "Name", WS_CHILD | WS_VISIBLE, 16, 16, 80, 20, hwnd, 100, instance, None)
    user32.CreateWindowExW(0, "EDIT", "", edit_style, 16, 40, 400, 28, hwnd, 101, instance, None)
    user32.CreateWindowExW(0, "BUTTON", "Save", WS_CHILD | WS_VISIBLE, 16, 80, 90, 30, hwnd, 102, instance, None)
    user32.ShowWindow(hwnd, 5)
    user32.UpdateWindow(hwnd)
    message = wintypes.MSG()
    while True:
        code = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
        if code <= 0:
            return 0 if code == 0 else 1
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))


if __name__ == "__main__":
    raise SystemExit(main())
