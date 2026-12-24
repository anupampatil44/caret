"""The user's Hugging Face token, for models whose maker asks people to accept terms first.

It is kept in Windows Credential Manager, and sent only to huggingface.co. Never put it in a message, a log or a file.
"""

from __future__ import annotations

import ctypes
import json
import re
import urllib.error
import urllib.request
from ctypes import wintypes

from caret.runtime import ModelError

SITE = "https://huggingface.co"
NAME = "Caret/huggingface"  # the uninstaller removes this name too
OFFLINE = "Couldn't reach Hugging Face. Check your internet connection."
BUSY = "Hugging Face isn't answering right now."
# What stands between the user and a model. "ready" means nothing does.
SAY = {
    "ready": "You have access to this model.",
    "no_token": "Caret needs a Hugging Face token to download this model.",
    "bad_token": "Hugging Face didn't accept your token. It may be wrong, expired or deleted. Create a new one.",
    "terms": "Your account hasn't accepted this model's terms yet. Open its page, accept them, then check again.",
    "waiting": "You've asked for access, and the model's maker hasn't approved it yet. Check again later.",
    "refused": "The model's maker turned down your request, so Caret can't download it.",
    "scope": "Your token isn't allowed to read models with terms. Create a Read token instead, or turn on access to public gated repositories for this one.",
    "unknown": "Hugging Face hasn't given your account access to this model. Open its page to see what it needs.",
    "missing": "This model isn't on Hugging Face any more, or it's private.",
}


class _Credential(ctypes.Structure):
    _fields_ = [("flags", wintypes.DWORD), ("kind", wintypes.DWORD), ("name", wintypes.LPWSTR), ("comment", wintypes.LPWSTR), ("written", wintypes.FILETIME),
                ("size", wintypes.DWORD), ("blob", ctypes.c_void_p), ("keep", wintypes.DWORD), ("count", wintypes.DWORD), ("attributes", ctypes.c_void_p),
                ("alias", wintypes.LPWSTR), ("user", wintypes.LPWSTR)]


_windows = ctypes.WinDLL("advapi32", use_last_error=True)
_windows.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_Credential))]
_windows.CredWriteW.argtypes = [ctypes.POINTER(_Credential), wintypes.DWORD]
_windows.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
_windows.CredFree.argtypes, _windows.CredFree.restype = [ctypes.c_void_p], None


def token() -> str:
    found = ctypes.POINTER(_Credential)()
    if not _windows.CredReadW(NAME, 1, 0, ctypes.byref(found)):
        return ""
    try:
        return ctypes.string_at(found.contents.blob, found.contents.size).decode("utf-8", "replace")
    finally:
        _windows.CredFree(found)


def connect(text: str) -> None:
    """Checks a pasted token with Hugging Face, then saves it. Raises ModelError with the reason when it can't."""
    text = text.strip()
    if not re.fullmatch(r"hf_[A-Za-z0-9_]{10,200}", text):
        raise ModelError("That doesn't look like a Hugging Face token. It starts with hf_.")
    status, answer = _get("/api/whoami-v2", text)
    if status != 200:
        raise ModelError(SAY["bad_token"] if status in (401, 403) else BUSY)
    role = ((answer.get("auth") or {}).get("accessToken") or {}).get("role")
    if role == "write":
        raise ModelError("That token can also change your Hugging Face account. Caret only needs to read, so create a Read token instead.")
    data = text.encode()
    blob = ctypes.create_string_buffer(data, len(data))
    # Kind 1 is a plain saved password. Keep 2 means it stays on this PC and survives a restart.
    entry = _Credential(kind=1, name=NAME, size=len(data), blob=ctypes.cast(blob, ctypes.c_void_p), keep=2, user="Hugging Face")
    if not _windows.CredWriteW(ctypes.byref(entry), 0):
        raise ModelError("Windows couldn't save the token.")


def disconnect() -> None:
    if not _windows.CredDeleteW(NAME, 1, 0) and ctypes.get_last_error() != 1168:  # 1168: there was none
        raise ModelError("Windows couldn't remove the token.")


def access(repo: str) -> str:
    """Whether the user can download a model that has terms. One of the keys of SAY."""
    secret = token()
    if not secret:
        return "no_token"
    status, answer = _get(f"/api/models/{repo}/auth-check", secret)
    if status == 403:
        said = str(answer.get("error") or "").lower()
        return next((state for state, words in (("scope", "fine-grained"), ("waiting", "awaiting"), ("refused", "rejected"), ("terms", "authorized list")) if words in said), "unknown")
    if status not in (200, 401, 404):
        raise ModelError(BUSY)
    return {200: "ready", 401: "bad_token", 404: "missing"}[status]


def sign(request: urllib.request.Request, secret: str) -> urllib.request.Request:
    """Adds the token. Downloads continue on another host, and an unredirected header isn't passed on to it."""
    if not request.full_url.startswith(SITE + "/"):
        raise ValueError("the token is only for Hugging Face")
    request.add_unredirected_header("Authorization", f"Bearer {secret}")
    return request


def _get(path: str, secret: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(sign(urllib.request.Request(SITE + path), secret), timeout=30) as reply:
            status, body = reply.status, reply.read(1 << 20)
    except urllib.error.HTTPError as error:
        with error:
            status, body = error.code, error.read(1 << 16)
    except OSError as error:
        raise ModelError(OFFLINE) from error
    try:
        answer = json.loads(body)
    except ValueError:
        answer = {}
    return status, answer if isinstance(answer, dict) else {}
