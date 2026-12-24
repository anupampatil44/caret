"""How well a language model splits bigger requests into steps.

    python benchmarks/planner.py [--processor] [model.gguf ...]
"""

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caret.models import FOLDER, RECOMMENDED  # noqa: E402
from caret.planner import split  # noqa: E402
from caret.runtime import LocalModel, ModelError  # noqa: E402

# Each request with a pattern for every step it should become, in order.
CASES = [
    ("rename invoice-may.pdf to may.pdf and move it to Documents", [r"rename invoice-may\.pdf to may\.pdf", r"move may\.pdf to .*documents"]),
    ("make a folder called Taxes in documents and put w2.pdf and 1099.pdf in it", [r"folder called taxes", r"move w2\.pdf to .*taxes", r"move 1099\.pdf to .*taxes"]),
    ("turn on dark mode then open spotify", [r"dark mode", r"open spotify"]),
    ("copy budget.xlsx to the desktop, then delete old-budget.xlsx", [r"copy budget\.xlsx to .*desktop", r"delete old-budget\.xlsx"]),
    ("open Calculator and work out 45 times 12", [r"open calculator", r"45.*12"]),
    ("open Notepad, write buy milk and save it as groceries", [r"open notepad", r"buy milk", r"save.*groceries"]),
    ("delete notes.txt", [r"delete notes\.txt"]),
    ("write a note that says meet Sam and Alex at noon", [r"meet sam and alex at noon"]),
    ("find resume.docx and email it to Priya", [r"resume\.docx", r"email.*priya"]),
    ("open Settings, go to Bluetooth and turn it off", [r"open settings", r"bluetooth", r"turn.*bluetooth.*off|turn off.*bluetooth"]),
    ("before you delete photo.png make a copy of it in Pictures", [r"copy photo\.png to .*pictures", r"delete photo\.png"]),
    ("create folders called Work and Home on the desktop", [r"folder called work", r"folder called home"]),
    ("go to wikipedia.org and search for black holes", [r"wikipedia\.org", r"search.*black holes"]),
    ("play some jazz on Spotify", [r"spotify", r"jazz"]),
]


def right(steps: list[str], wanted: list[str]) -> bool:
    if len(wanted) == 2 and wanted[0] == "spotify" and len(steps) == 1:  # one step is fine for this one
        return bool(re.search("jazz", steps[0], re.IGNORECASE))
    return len(steps) == len(wanted) and all(re.search(pattern, step, re.IGNORECASE) for pattern, step in zip(wanted, steps))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="*", default=["Qwen3.5-2B-Q4_K_M.gguf", RECOMMENDED.file])
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    options = parser.parse_args()
    for name in options.models:
        good, times = 0, []
        with LocalModel(FOLDER / name, device=None if options.processor else "auto") as model:
            for request, wanted in CASES:
                started = time.perf_counter()
                try:
                    steps = split(model, request)
                except ModelError as error:
                    steps = [f"({error})"]
                times.append(time.perf_counter() - started)
                good += (passed := right(steps, wanted))
                if not passed:
                    print(f"  miss {request}\n       {steps}")
        print(f"{name} on {model.device or 'processor'}: {good}/{len(CASES)}, median {sorted(times)[len(times) // 2]:.2f}s, slowest {max(times):.2f}s", flush=True)
