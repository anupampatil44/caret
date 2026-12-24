"""How well a language model splits bigger requests into steps.

    python benchmarks/steps.py [--processor] [--show] [model.gguf ...]

A wrong step is worse than no answer, so the two are counted apart:
right = every step as wanted, refused = Caret noticed and did nothing, wrong = it would have carried on.
"""

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vague import APPS, use_notes  # noqa: E402

from caret import apps, memory  # noqa: E402
from caret.models import FOLDER, PLANNER  # noqa: E402
from caret.planner import split  # noqa: E402
from caret.runtime import LocalModel, ModelError  # noqa: E402

# Each request with a pattern for every step it should become, in order. Some have a second right answer.
CASES = [
    ("rename invoice-may.pdf to may.pdf and move it to Documents", [r"rename invoice-may\.pdf to may\.pdf", r"(move|put) may\.pdf (in)?to .*documents"]),
    ("make a folder called Taxes in documents and put w2.pdf and 1099.pdf in it", [r"folder called taxes", r"(move|put) w2\.pdf (to|in|into) .*taxes", r"(move|put) 1099\.pdf (to|in|into) .*taxes"]),
    ("turn on dark mode then open spotify", [r"dark mode", r"open spotify"]),
    ("copy budget.xlsx to the desktop, then delete old-budget.xlsx", [r"copy budget\.xlsx to .*desktop", r"delete old-budget\.xlsx"]),
    ("open Calculator and work out 45 times 12", [r"open calculator", r"45.*12"]),
    ("open Notepad, write buy milk and save it as groceries", [r"open notepad", r"buy milk", r"save.*groceries"]),
    ("delete notes.txt", [r"delete notes\.txt"]),
    ("write a note that says meet Sam and Alex at noon", [r"meet sam and alex at noon"], [r"open notepad", r"meet sam and alex at noon"]),
    ("find resume.docx and email it to Priya", [r"resume\.docx", r"email.*priya"]),
    ("open Settings, go to Bluetooth and turn it off", [r"open settings", r"bluetooth", r"turn.*bluetooth.*off|turn off.*bluetooth"]),
    ("before you delete photo.png make a copy of it in Pictures", [r"copy photo\.png to .*pictures", r"delete photo\.png"]),
    ("create folders called Work and Home on the desktop", [r"folders? called work.*desktop", r"folders? called home.*desktop"]),
    ("go to wikipedia.org and search for black holes", [r"wikipedia\.org", r"search.*black holes"], [r"search wikipedia(\.org)? for black holes"]),
    ("open Spotify and play some jazz", [r"open spotify", r"jazz"]),
    # Added on 23 December 2026, before comparing models with them.
    ("open youtube and search for lofi beats", [r"youtube", r"search.*lofi beats"]),
    ("open chrome, go to github.com and click Sign in", [r"open (google )?chrome", r"github\.com", r"click.*sign in"]),
    ("after renaming draft.docx to final.docx, open it", [r"rename draft\.docx to final\.docx", r"open final\.docx"]),
    ("move report.pdf to Documents and then rename it to q3.pdf", [r"move report\.pdf to .*documents", r"rename report\.pdf to q3\.pdf"]),
    ("copy a.txt and b.txt to Pictures", [r"copy a\.txt to .*pictures", r"copy b\.txt to .*pictures"]),
    ("delete temp1.log, temp2.log and temp3.log", [r"delete temp1\.log", r"delete temp2\.log", r"delete temp3\.log"]),
    ("open Notepad and write remember to call the bank and pay rent", [r"open notepad", r"remember to call the bank and pay rent"]),
    ("turn off dark mode and then check for updates", [r"turn off dark mode|light mode", r"updates"]),
    ("open Paint then close it", [r"open paint", r"close.*(paint|this window)"]),
    ("open Word, type Dear Ms Lee and press enter", [r"open (microsoft )?word", r"dear ms lee", r"press enter"]),
    ("make a folder called Trip on the desktop then open it", [r"folder called trip.*desktop", r"open .*trip"]),
    ("open Outlook, click New mail and type Lunch on Friday? in the subject field", [r"open outlook", r"click.*new mail", r"lunch on friday\?.*subject"]),
    ("open File Explorer and go to Downloads", [r"open file explorer", r"downloads"]),
    ("open Calculator, work out 12 plus 30, then divide it by 6", [r"open calculator", r"12.*30", r"divide.*6"]),
    ("don't delete anything, just open Downloads and Documents", [r"open .*downloads", r"open .*documents"]),
    ("rename a.txt to b.txt but don't move it, then open it", [r"rename a\.txt to b\.txt", r"open b\.txt"]),
    ("open Teams and message Priya saying I'm running late", [r"open (microsoft )?teams", r"priya.*running late"]),
    ("search for flights to Denver on google.com, then open Calendar", [r"flights to denver", r"open calendar"]),
    ("open Settings, search for printers and click Add device", [r"open settings", r"search.*printers", r"click.*add device"], [r"open printers settings", r"click.*add device"]),
    ("take slides.pptx from Downloads, put it in Documents, and rename it to talk.pptx", [r"(move|put|take) .*slides\.pptx.*documents", r"rename slides\.pptx to talk\.pptx"]),
]


def right(steps: list[str], wanted: list[str]) -> bool:
    return len(steps) == len(wanted) and all(re.search(pattern, step, re.IGNORECASE) for pattern, step in zip(wanted, steps))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", nargs="*", default=[PLANNER.file], help="files in Caret's models folder")
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    parser.add_argument("--notes", action="store_true", help="as if the user had saved ten notes")
    parser.add_argument("--show", action="store_true", help="print the steps that were refused or wrong")
    options = parser.parse_args()
    use_notes(options.notes)
    apps.load_apps = lambda: tuple(apps.App(name, name) for name in APPS)
    for name in options.models:
        good, refused, times = 0, 0, []
        try:
            with LocalModel(FOLDER / name, device=None if options.processor else "auto") as model:
                split(model, "open Paint and draw a circle")  # the first answer includes set-up time
                for request, *answers in CASES:
                    started = time.perf_counter()
                    try:
                        steps, sure = split(model, request, notes=memory.for_model(request)), True
                    except ModelError as error:
                        steps, sure = [str(error)], False
                    times.append(time.perf_counter() - started)
                    good += (passed := any(right(steps, wanted) for wanted in answers))
                    refused += not sure
                    if options.show and not passed:
                        print(f"  {'wrong  ' if sure else 'refused'} {request}\n          {steps}")
                where = model.runs_on
        except ModelError as error:
            print(f"{name}: {error}", flush=True)
            continue
        print(f"{Path(name).name} on {where}: {good} right, {refused} refused, {len(CASES) - good - refused} wrong of {len(CASES)}; "
              f"median {sorted(times)[len(times) // 2]:.2f}s, slowest {max(times):.2f}s", flush=True)
