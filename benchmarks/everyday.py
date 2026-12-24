"""What Caret would do with everyday requests, such as "open my email in chrome". Nothing is carried out.

    python benchmarks/everyday.py [--processor] [--show] [--no-model] [--notes] [model.gguf]

right = it would do what was meant, or ask the one question that settles it.
unsure = it would say it doesn't know, wrong = it would do something else.
The apps are the same fixed list as in vague.py, so results don't depend on the PC.
"""

import argparse
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vague import APPS, use_notes  # noqa: E402

from caret import actions, apps, planner  # noqa: E402
from caret.agent import Confused, Task, recipe  # noqa: E402
from caret.models import FOLDER, PLANNER  # noqa: E402
from caret.runtime import LocalModel, ModelError  # noqa: E402

CHROME, EDGE = r".* in (google )?chrome\b.*", r".* in (microsoft )?edge\b.*"
WHICH_EMAIL, WHICH_CALENDAR, WHICH_MUSIC = r"ask:.*gmail.*outlook", r"ask:.*google calendar.*outlook", r"ask:.*(spotify.*youtube music|youtube music.*spotify)"
MAIL = r"mail\.google\.com|outlook\.live\.com"

# Written on 23 December 2026, before the code they test. Each has a pattern for every step, in order.
# A question counts as right only where people really do use different services.
CASES = [
    # In a named browser
    ("open my email in chrome", [WHICH_EMAIL]),
    ("open email in chrome", [WHICH_EMAIL]),
    ("open mail in edge", [WHICH_EMAIL]),
    ("open chrome and go to my email", [WHICH_EMAIL]),
    ("go to chrome and open my inbox", [WHICH_EMAIL]),
    ("open gmail in chrome", [rf"mail\.google\.com{CHROME}"]),
    ("go to chrome and open gmail", [rf"mail\.google\.com{CHROME}"]),
    ("open outlook in chrome", [rf"outlook\.live\.com{CHROME}"]),
    ("open calendar in chrome", [WHICH_CALENDAR]),
    ("pull up my calendar on chrome", [WHICH_CALENDAR]),
    ("open google calendar in edge", [rf"calendar\.google\.com{EDGE}"]),
    ("open maps in chrome", [rf"google\.com/maps{CHROME}"]),
    ("open music in chrome", [WHICH_MUSIC]),
    ("open spotify in chrome", [rf"open\.spotify\.com{CHROME}"]),
    ("open my drive in chrome", [rf"drive\.google\.com{CHROME}"]),
    ("open google docs using chrome", [rf"docs\.google\.com{CHROME}"]),
    ("open my photos in chrome", [r"ask:.*google photos|photos\.google\.com"]),
    ("open whatsapp in edge", [rf"web\.whatsapp\.com{EDGE}"]),
    ("open my notes in chrome", [r"ask:.*(google keep|onenote)"]),
    ("open chat in chrome", [r"ask:.*whatsapp"]),
    ("open the news in chrome", [rf"news\.google\.com{CHROME}|ask:.*news"]),
    ("use edge to open youtube", [rf"youtube\.com{EDGE}"]),
    ("search for flights to denver in chrome", [rf"google\.com/search\?q=flights.*{CHROME}"]),
    # No browser named
    ("open my email", [rf"open outlook|{MAIL}"]),
    ("check my mail", [rf"open (outlook|mail)|{MAIL}"]),
    ("check my calendar", [r"open calendar|calendar\.google\.com"]),
    ("open maps", [r"google\.com/maps"]),
    ("open my drive", [r"drive\.google\.com"]),
    ("play music", [rf"open (media player|spotify)|{WHICH_MUSIC}|youtube|spotify"]),
    ("open my documents", [r"open documents"]),
    ("directions to the airport", [r"google\.com/maps|google\.com/search"]),
    ("translate hello to spanish", [r"translate\.google\.com|google\.com/search"]),
    # Typos and short forms
    ("opne my emial in chrome", [WHICH_EMAIL]),
    ("open calender in chrome", [WHICH_CALENDAR]),
    ("open gamil", [r"mail\.google\.com|ask:.*gmail"]),
    ("open utube", [r"youtube\.com|ask:.*youtube"]),
    ("gmail chrome", [rf"mail\.google\.com{CHROME}"]),
    ("email", [rf"open outlook|{MAIL}"]),
    ("yt", [r"youtube\.com"]),
    ("open my emails in crome pls", [WHICH_EMAIL]),
    # Files, which must keep working
    ("open my downloads", [r"open downloads"]),
    ("make a folder called mail in documents", [r"create a folder called mail in documents"]),
]

# Written after the code, and run once before anything was changed for it, to see how well the first set speaks for new requests.
LATER = [
    ("can you open my inbox in chrome", [WHICH_EMAIL]),
    ("bring up gmail on edge", [rf"mail\.google\.com{EDGE}"]),
    ("i need my calendar in chrome", [WHICH_CALENDAR]),
    ("chrome gmail", [rf"mail\.google\.com{CHROME}"]),
    ("open netflix using edge please", [rf"netflix\.com{EDGE}"]),
    ("open up chrome and look at my photos", [r"ask:.*google photos"]),
    ("see my emails", [rf"open outlook|{MAIL}"]),
    ("whats on my calendar", [r"open calendar|calendar\.google\.com|ask:.*calendar"]),
    ("put on some music", [rf"open (media player|spotify)|{WHICH_MUSIC}|youtube|spotify"]),
    ("open my messages in edge", [r"ask:.*whatsapp"]),
    ("google docs", [r"docs\.google\.com"]),
    ("open spreadsheets in chrome", [r"ask:.*google sheets"]),
    ("lauch spotfy in chrome", [rf"open\.spotify\.com{CHROME}"]),
    ("open youtoube", [r"youtube\.com|ask:.*youtube"]),
    ("get me to my outlook inbox in edge", [rf"outlook\.live\.com{EDGE}"]),
    ("open the translator in chrome", [rf"translate\.google\.com{CHROME}"]),
    ("find pizza places near me on google maps", [r"google\.com/maps|google\.com/search"]),
    ("open my pictures", [r"open pictures"]),
    ("open photos", [r"open photos|ask:.*photos|photos\.google\.com"]),
    ("open chrome", [r"open google chrome"]),
]
WITH_NOTES = [
    *((request, [rf"mail\.google\.com{CHROME}"]) for request in ("open my email", "check my mail", "open email in chrome", "open chrome and go to my email", "opne my emial", "any new emails?")),
    ("open my email in edge", [rf"mail\.google\.com{EDGE}"]),
    ("open outlook", [r"open outlook"]),
    ("play music", [r"open\.spotify\.com"]),
    ("open my journal", [r"open sticky notes"]),
    ("open my downloads", [r"open downloads"]),
    ("open calculator", [r"open calculator"]),
]


def outcome(model, request: str) -> list[str]:
    """What each step would do, in words. Raises ModelError when Caret would say it isn't sure."""
    engine = type("Engine", (), {"write": lambda self: model, "decide": lambda self: None})()
    task, results = Task(request, None, engine, None, None, None, None, threading.Event()), []
    for step in task._steps():
        try:
            job = actions.plan(step)
        except actions.ActionError as error:
            raise ModelError(str(error)) from error
        if job is None:
            if not recipe(step):
                raise ModelError(f"doesn't know how to: {step}")
            results.append(step)
        else:
            results.append(f"{job.summary} {job.detail} {job.summary}" if isinstance(job, actions.Plan) else f"ask: {job.text} {', '.join(job.options)}")
    return results


class NoModel:
    def write(self, *_):
        raise ModelError("needs a model")


def score(model, cases, show: bool) -> tuple[int, int, float]:
    good = unsure = 0
    slowest = 0.0
    for request, wanted in cases:
        started = time.perf_counter()
        try:
            results, sure = outcome(model, request), True
        except (ModelError, Confused) as error:
            results, sure = [str(error)], False
        slowest = max(slowest, time.perf_counter() - started)
        passed = sure and len(results) == len(wanted) and all(re.search(pattern, result, re.IGNORECASE) for pattern, result in zip(wanted, results))
        good, unsure = good + passed, unsure + (not sure)
        if show and not passed:
            print(f"  {'wrong ' if sure else 'unsure'} {request}: {results}")
    return good, unsure, slowest


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", nargs="?", default=PLANNER.file, help="a file in Caret's models folder")
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    parser.add_argument("--no-model", action="store_true", help="only what Caret knows without a model")
    parser.add_argument("--show", action="store_true", help="print everything that was not right")
    parser.add_argument("--notes", action="store_true", help="as if the user had saved ten notes, with the results those should give")
    options = parser.parse_args()
    installed = tuple(apps.App(name, name) for name in APPS)
    apps.load_apps = lambda: installed
    use_notes(options.notes)
    usual = {"browser": "Google Chrome", "email": "Outlook", "music": "Media Player"}
    apps.windows_default = lambda kind: next((app for app in installed if app.name == usual.get(kind)), None)
    actions.plan_with_model = lambda *_: None  # the settings guess has its own benchmark

    def report(model, name: str) -> None:
        for title, cases in [("with notes", WITH_NOTES)] if options.notes else [("first set", CASES), ("second set", LATER)]:
            good, unsure, slowest = score(model, cases, options.show)
            print(f"{name}, {title}: {good} right, {unsure} unsure, {len(cases) - good - unsure} wrong of {len(cases)}; slowest {slowest:.2f}s", flush=True)

    report(NoModel(), "without a model")
    if not options.no_model:
        with LocalModel(FOLDER / options.model, device=None if options.processor else "auto") as model:
            planner.split(model, "open Paint and draw a circle")  # the first answer includes set-up time
            report(model, Path(options.model).name)
