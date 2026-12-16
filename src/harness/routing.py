"""Pick a window from the words in a request, before the model has to guess."""

from __future__ import annotations

import re


def choose_window(request: str, windows, skip_pid: int | None = None):
    text = request.casefold()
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
            if token in text:
                score = max(score, 20 + len(token))
        if score > best_score:
            best = info
            best_score = score
    return best
