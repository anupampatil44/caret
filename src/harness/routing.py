"""Match a request to an open window, or to an app Caret is allowed to launch."""

from __future__ import annotations

import re

STOPWORDS = {
    "caret",
    "google",
    "search",
    "chrome",
    "window",
    "https",
    "http",
    "file",
    "open",
    "with",
    "from",
    "that",
    "this",
    "your",
    "mail",
    "email",
}

APP_CATALOG = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "snipping tool": "snippingtool.exe",
    "terminal": "wt.exe",
    "task manager": "taskmgr.exe",
}
ALIASES = {
    "calc": "calculator",
    "notes": "notepad",
    "note": "notepad",
    "files": "explorer",
    "file explorer": "explorer",
    "snip": "snipping tool",
    "taskmgr": "task manager",
}


def canonical_app(name: str) -> str | None:
    text = " ".join(name.casefold().replace(".exe", "").split())
    if text in APP_CATALOG:
        return text
    if text in ALIASES:
        return ALIASES[text]
    for alias, canonical in ALIASES.items():
        if alias in text:
            return canonical
    for canonical in APP_CATALOG:
        if canonical in text:
            return canonical
    return None


def choose_window(request: str, windows, skip_pid: int | None = None):
    text = request.casefold()
    named = _named_apps(text)
    best = None
    best_score = 0
    for info in windows:
        pid = getattr(info, "pid", None)
        if skip_pid is not None and pid == skip_pid:
            continue
        process = str(getattr(info, "process", "") or "").casefold().removesuffix(".exe")
        title = str(getattr(info, "title", "") or "").casefold()
        score = 0
        if len(process) >= 3 and process in text:
            score = 50 + len(process)
        for token in re.findall(r"[a-z0-9]{4,}", title):
            if token in STOPWORDS or token not in text:
                continue
            if token in APP_CATALOG or token in _named_apps(text):
                score = max(score, 40 + len(token))
        for app in named:
            if app in title or app in process or (app == "calculator" and "calc" in process):
                score = max(score, 80 + len(app))
        if score > best_score:
            best = info
            best_score = score
    return best


def _named_apps(text: str) -> list[str]:
    found = []
    for alias, canonical in sorted(ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if alias in text and canonical not in found:
            found.append(canonical)
    for canonical in APP_CATALOG:
        if canonical in text and canonical not in found:
            found.append(canonical)
    return found
