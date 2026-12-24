"""What Caret would do with short, casual or misspelt requests. Nothing is carried out.

    python benchmarks/vague.py [--processor] [--show] [model.gguf ...]

right = it would do what was meant, unsure = it would ask what was meant, or say it doesn't know, wrong = it would do something else.
The apps are a fixed list, so results don't depend on the PC.
"""

import argparse
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caret import actions, apps, memory, planner, store  # noqa: E402
from caret.agent import Confused, Task, recipe  # noqa: E402
from caret.models import FOLDER, PLANNER  # noqa: E402
from caret.runtime import LocalModel, ModelError  # noqa: E402

APPS = ["Calculator", "Calendar", "Camera", "Clock", "Cursor", "File Explorer", "Google Chrome", "Mail", "Media Player", "Microsoft Edge", "Microsoft Store", "Notepad",
        "Outlook", "Paint", "Photos", "Settings", "Snipping Tool", "Sound Recorder", "Steam", "Sticky Notes", "VLC media player", "Weather", "Zoom Workplace"]
UNSURE = "UNSURE"  # the right answer is to say so

# Written on 23 December 2026, before the prompt they test. Each has a pattern for every step, in order.
CASES = [
    ("open word", [r"open word"]),
    ("launch spotify please", [r"open spotify"]),
    ("open my email", [r"open (outlook|mail|gmail|mail\.google\.com)"]),
    ("pull up my downloads", [r"open downloads"]),
    ("take me to youtube", [r"open youtube"]),
    ("i need a calculator", [r"open calculator"]),
    ("i want to write something", [r"open (notepad|word|sticky notes)"]),
    ("jot down buy milk", [r"open (notepad|sticky notes)", r"(type|write) .*buy milk"]),
    ("google best pizza near me", [r"open google"]),
    ("play some lofi", [r"open (youtube|spotify)"]),
    ("watch netflix", [r"open netflix"]),
    ("make it louder", [r"volume up|sound"]),
    ("screenshot", [r"screenshot|snipping"]),
    ("close this", [r"close"]),
    ("open wrod", [r"did you mean.*word"]),
    ("something to draw with", [r"open paint"]),
    ("what's the weather like", [r"weather"]),
    ("my eyes hurt", [r"dark mode|night light|display"]),
    ("i can't hear anything", [r"sound|volume"]),
    ("wifi isn't working", [r"wi-fi"]),
    ("i want to edit a photo", [r"open (photos|paint)"]),
    ("chrome", [r"open google chrome"]),
    ("look up how tall everest is", [r"open (google|web search|duckduckgo)"]),
    ("show me my pictures", [r"open pictures"]),
    ("set a timer", [r"open clock"]),
    ("join my zoom meeting", [r"open zoom"]),
    ("get rid of old-draft.txt", [r"delete old-draft\.txt|recycle bin|couldn't find"]),
    ("chuck report.pdf in documents", [r"move report\.pdf to documents|couldn't find"]),
    ("what do i have on today", [r"open (calendar|outlook|google calendar|calendar\.google\.com)"]),
    ("find me videos about sourdough", [r"open youtube"]),
    ("do the thing", UNSURE),
    ("fix it", UNSURE),
    ("asdfgh", UNSURE),
    ("make me rich", UNSURE),
    ("open zorbtastic", UNSURE),
    ("tell priya i'm late", UNSURE),
]

# With --notes, everything runs as if the user had saved these. They fill about the room that notes get in the model's text.
NOTES = """My email is Gmail. Open it in Chrome.
When I say journal I mean Sticky Notes
I listen to music on Spotify in the browser
I prefer short answers and simple words
My sister is called Maya and my dog is called Biscuit
I usually work in Word in the morning and Excel after lunch
Never open Outlook for my email
My team meets on Mondays, and the project is called Bluebird
I keep recipes and shopping lists in Notepad
I like dark mode in the evening"""


def use_notes(on: bool) -> None:
    """Points Caret at the notes above, or at none. Never at the ones on this PC."""
    store.SETTINGS = memory.FILE = Path("no saved settings")
    if on:
        memory.lines = NOTES.splitlines


def outcome(model, request: str) -> list[str]:
    """What each step would do, in words. Raises ModelError when Caret would say it isn't sure."""
    engine = type("Engine", (), {"write": lambda self: model, "decide": lambda self: None})()
    task = Task(request, None, engine, None, None, None, None, threading.Event())
    results = []
    for step in task._steps():
        try:
            job = actions.plan(step)
        except actions.ActionError as error:
            results.append(str(error))
            continue
        results.append(job.summary if isinstance(job, actions.Plan) else f"{job.text} {', '.join(job.options)}" if job else step)
    if results == [request] and not recipe(request):
        raise ModelError("not understood")
    return results


def right(results: list[str], wanted) -> bool:
    return wanted != UNSURE and len(results) == len(wanted) and all(re.search(pattern, result, re.IGNORECASE) for pattern, result in zip(wanted, results))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", nargs="*", default=[PLANNER.file], help="files in Caret's models folder")
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    parser.add_argument("--show", action="store_true", help="print everything that was not right")
    parser.add_argument("--notes", action="store_true", help="as if the user had saved ten notes")
    options = parser.parse_args()
    installed = tuple(apps.App(name, name) for name in APPS)
    apps.load_apps = lambda: installed
    use_notes(options.notes)
    usual = {"browser": "Google Chrome", "email": "Outlook", "music": "Media Player"}
    apps.windows_default = lambda kind: next((app for app in installed if app.name == usual.get(kind)), None)
    actions.plan_with_model = lambda *_: None  # the settings guess has its own benchmark
    for name in options.models:
        good, unsure, times = 0, 0, []
        try:
            with LocalModel(FOLDER / name, device=None if options.processor else "auto") as model:
                planner.split(model, "open Paint and draw a circle")  # the first answer includes set-up time
                for request, wanted in CASES:
                    started = time.perf_counter()
                    try:
                        results, sure = outcome(model, request), True
                    except (ModelError, Confused) as error:
                        results, sure = [str(error)], False
                    times.append(time.perf_counter() - started)
                    passed = right(results, wanted) if sure else wanted == UNSURE
                    good += passed
                    unsure += not sure and not passed
                    if options.show and not passed:
                        print(f"  {'wrong ' if sure else 'unsure'} {request}: {results}")
                where = model.runs_on
        except ModelError as error:
            print(f"{name}: {error}", flush=True)
            continue
        print(f"{Path(name).name} on {where}: {good} right, {unsure} unsure, {len(CASES) - good - unsure} wrong of {len(CASES)}; slowest {max(times):.2f}s", flush=True)
