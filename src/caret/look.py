"""Show what Caret would do next in an open window, without doing it.

    python -m caret.look --window Settings "Turn on dark mode"
"""

from __future__ import annotations

import argparse
import sys
import time

from caret.picker import choose
from caret.models import load
from caret.runtime import ModelError
from caret.screen import list_windows, read_controls


def main() -> int:
    parser = argparse.ArgumentParser(description="Show what Caret would do next, without doing it.")
    parser.add_argument("--window", required=True, help="part of the window title")
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    parser.add_argument("tasks", nargs="+")
    options = parser.parse_args()
    window = next((item for item in list_windows() if options.window.casefold() in item.title.casefold()), None)
    if window is None:
        print(f"No open window has {options.window!r} in its title.")
        return 1
    started = time.perf_counter()
    controls = read_controls(window)
    print(f"{window.title} ({window.process}): {len(controls)} controls read in {time.perf_counter() - started:.2f}s")
    described = [control.describe() for control in controls]
    try:
        with load(device=None if options.processor else "auto") as model:
            print(f"{model.model.name} on {model.device or 'the processor'}")
            for task in options.tasks:
                started = time.perf_counter()
                choice = choose(model, task, window.title, described)
                answer = described[choice.index] if choice.index is not None else {"ask": "ask you first", "absent": "say it isn't on this screen"}[choice.kind]
                print(f"  {task!r} -> {answer}  ({choice.confidence:.0%}, {time.perf_counter() - started:.2f}s)")
    except ModelError as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
