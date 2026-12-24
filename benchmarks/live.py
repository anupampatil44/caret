"""Real tasks in real apps on this PC, each checked by looking at the result. It moves windows and types.

    python benchmarks/live.py [--processor] [--only word]
"""

import argparse
import contextlib
import os
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caret import actions, hands, models, screen  # noqa: E402
from caret.agent import Task  # noqa: E402

FOLDERS = actions.personal_folders()
DOCUMENTS, DOWNLOADS = FOLDERS["documents"], FOLDERS["downloads"]
NOTE, OLD, NEW, FOLDER = DOCUMENTS / "caret-live-check.txt", DOWNLOADS / "caret-live-old.txt", DOWNLOADS / "caret-live-new.txt", DOCUMENTS / "Caret live folder"


def shows(title: str, text: str = "") -> bool:
    """A window with this title is open, with this text in one of its controls."""
    return any(title.casefold() in window.title.casefold() and (not text or any(text in control.describe() for control in screen.read_controls(window)))
               for window in screen.list_windows())


def drew() -> bool:
    """Something is on the page of a Paint window. Keeps a picture of it, because only a person can say if it's a good duck."""
    from PIL import ImageGrab
    window = next((window for window in screen.list_windows() if window.process.casefold() == "mspaint.exe"), None)
    area = window and screen.canvas(window)
    if not area:
        return False
    path = Path(tempfile.gettempdir()) / f"caret-drawing-{time.strftime('%H%M%S')}.png"
    ImageGrab.grab(area, all_screens=True).save(path)
    print(f"             {path}")
    return not screen.one_colour(area)


# request, set-up, what must be true afterwards
TASKS = [
    ("open Calculator and work out 45 times 12", None, lambda said: "540" in said),
    ("open Notepad, write buy milk and save it as caret-live-check", None, lambda said: NOTE.read_text().strip() == "buy milk"),
    ("rename caret-live-old.txt to caret-live-new.txt and move it to Documents", lambda: OLD.write_text("x"), lambda said: (DOCUMENTS / NEW.name).exists() and not OLD.exists()),
    ("create a folder called Caret live folder in documents and copy caret-live-old.txt to it", lambda: OLD.write_text("x"), lambda said: (FOLDER / OLD.name).exists() and OLD.exists()),
    ("delete caret-live-old.txt", lambda: OLD.write_text("x"), lambda said: not OLD.exists()),
    ("open Settings and click Bluetooth & devices", None, lambda said: shows("Settings", '"Bluetooth & devices" = "Selected"')),
    ("open Calculator and switch to standard mode", None, lambda said: shows("Calculator") and not shows("Calculator", "Trigonometry")),
    ("open Calculator and switch to scientific mode", None, lambda said: shows("Calculator", "Trigonometry")),
    ("check for windows updates", None, lambda said: shows("Settings", "updates")),
    ("open paint and draw a duck :)", None, lambda said: "Drew a duck" in said and drew()),
    ("draw a cat", None, lambda said: "Drew a cat" in said and drew()),
    ("draw a rabbit", None, lambda said: "Drew a rabbit" in said and drew()),
    ("nobody can hear me on calls", None, lambda said: shows("Settings", "olume")),
]


def tidy(keep: set[int]) -> None:
    for window in screen.list_windows():
        if window.handle not in keep and window.process.casefold() in {"notepad.exe", "applicationframehost.exe", "mspaint.exe"}:
            if window.process.casefold() == "mspaint.exe" and window.pid not in {kept.pid for kept in screen.list_windows() if kept.handle in keep}:
                os.kill(window.pid, signal.SIGTERM)  # it stays open with an unsaved drawing in it. Each Paint window is its own program
                time.sleep(1)
                continue
            screen.user32.PostMessageW(window.handle, 0x0010, 0, 0)  # WM_CLOSE
            time.sleep(0.5)
            if window.exists:  # a note that failed to save asks first
                for control in screen.read_controls(window):
                    if control.name == "Don't save":
                        hands.click(window, control)
    for path in (NOTE, OLD, NEW, DOCUMENTS / NEW.name, FOLDER / OLD.name):
        path.unlink(missing_ok=True)
    with contextlib.suppress(FileNotFoundError):
        FOLDER.rmdir()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    parser.add_argument("--only", default="", help="run tasks containing this word")
    options = parser.parse_args()
    keep = {window.handle for window in screen.list_windows()}
    tidy(keep)
    engine, passed, tasks = models.Engine(use_gpu=not options.processor), 0, [task for task in TASKS if options.only.casefold() in task[0].casefold()]
    engine.decide(), engine.write()  # load first, so the times below are for the tasks
    print(f"Running on {engine.runs_on()}")
    try:
        for request, prepare, check in tasks:
            if prepare:
                prepare()
            said, started = [], time.perf_counter()
            result = Task(request, None, engine, lambda message, app, _: said.append(message), lambda question: "no" if not question.answers or question.answers[0][0] in {"search", "again"} else question.answers[0][0],
                          lambda *_: "allow", lambda *_: None, threading.Event()).run()
            took = time.perf_counter() - started
            time.sleep(1)
            try:
                good = result.status == "done" and check(" ".join(said))
            except OSError:
                good = False
            passed += good
            print(f"{'ok  ' if good else 'MISS'} {took:5.1f}s  {request}\n             {' > '.join(said)}{'' if good else f' [{result.status}: {result.message}]'}", flush=True)
            tidy(keep)
            time.sleep(1)
    finally:
        engine.close()
        tidy(keep)
    print(f"{passed} of {len(tasks)} passed")
