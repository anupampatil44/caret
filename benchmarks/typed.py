"""What Caret would do with an answer typed in the user's own words. Nothing is opened or clicked.

    python benchmarks/typed.py [--processor] [--show] [model.gguf ...]

right = it would do what was meant, or after a description of a name, ask once more with the right thing among the suggestions.
again = it would ask once more, wrong = it would do something else.
Caret's own question and suggestions are used, so this covers the whole exchange. The apps are a fixed list.
"""

import argparse
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clarify import FOUND  # noqa: E402
from vague import APPS  # noqa: E402

from caret import actions, apps, lookup, store  # noqa: E402
from caret.agent import _OPENING, CannotDo, Confused, Stopped, Task, Typed  # noqa: E402
from caret.models import FOLDER, PLANNER  # noqa: E402
from caret.runtime import LocalModel, ModelError  # noqa: E402

# Made-up results for the second search, which has the description in it too.
DESCRIBED = {
    "davinci video editor": ["DaVinci Resolve: professional video editing software", "The 10 best video editors for beginners"],
    "claude ai chat website": ["Claude: chat with Anthropic's AI assistant at claude.ai", "The best AI chat websites compared"],
    "photoshop free photo editor": ["Photopea: free online photo editor", "Adobe Photoshop: image editing software", "GIMP: free and open source image editor"],
}
# Written on 23 December 2026, before the first run. (request, answer, what each step should do, or AGAIN or STOP).
# Three wanted a Google search in the browser until a description was looked up in the background instead. A set holds what the second question should offer.
AGAIN, STOP = "again", "stopped"
CASES = [
    ("open my email in chrome", "gmail", [r"mail\.google\.com in chrome"]),
    ("open my email in chrome", "just open chrome", [r"open google chrome"]),
    ("open obs", "obs studio", [r"google\.com|obs"]),
    ("open davinci", "the video editor", {r"resolve"}),
    ("open blender", "never mind", STOP),
    ("open claude", "the ai chat website", {r"claude"}),
    ("do the thing", "make the screen darker", [r"dark mode|display|night light"]),
    ("do the thing", "you know", AGAIN),
    ("fix it", "the wifi", [r"wi-fi"]),
    ("fix it", "my headphones won't connect", [r"bluetooth|sound"]),
    ("fix it", "printer", [r"printer"]),
    ("i'm bored", "funny cat videos", [r"youtube"]),
    ("i'm bored", "a game", [r"steam|microsoft store|google\.com|youtube"]),
    ("make it better", "the sound is too quiet", [r"volume up|sound"]),
    ("the usual", "open spotify and youtube", [r"spotify", r"youtube"]),
    ("help me with my photos", "i want to crop one", [r"photos|paint"]),
    ("the usual", "notepad, then type buy milk", [r"notepad", r"type buy milk"]),
    ("make me rich", "stock prices on google", [r"google\.com"]),
    ("tell priya i'm late", "by email", [r"outlook|mail"]),
    ("put it back", "move report.pdf to documents", [r"report\.pdf"]),
    # Added after the first run, which led to two changes. Two cases where Caret never asked were taken out.
    ("open my journal", "sticky notes", [r"sticky notes"]),
    ("turn it off", "bluetooth", [r"bluetooth"]),
    ("open photoshop", "a free photo editor", {r"photopea|gimp|photos|paint"}),
    ("sort everything out", "my desktop is full of files", [r"desktop|file explorer|storage"]),
    ("the usual", "check the weather", [r"weather"]),
    ("make it better", "bigger text", [r"display|accessibility"]),
]


def outcome(model, request: str, answer: str) -> tuple[list[str], str]:
    """What each step would do after the answer, or [AGAIN] or [STOP], and the question it answered."""
    engine = type("Engine", (), {"write": lambda self: model, "decide": lambda self: None})()
    questions = []

    def ask(question):
        questions.append(f"{question.title} {[label for _, label in question.answers]}")
        if len(questions) > 1:
            raise AskedAgain(*(label for _, label in question.answers))
        return Typed(answer)
    task = Task(request, None, engine, lambda *_: None, ask, None, None, threading.Event(), web_help="parallel")
    try:
        steps, results = task._understand(), []
        while steps:
            step, *rest = steps
            try:
                job = task._built_in(step)
                if job is None and task.in_app:
                    results.append(step)
                elif job is None:
                    raise Confused("", name[1], name=True) if (name := _OPENING.fullmatch(step)) else CannotDo(step)
                else:
                    results.append(job.summary)
                    task.in_app = task.in_app or bool(job.opens)
                steps = rest
            except Confused as error:
                steps = [*task._understand(error, step), *([] if task.replaced else rest)]
    except AskedAgain as error:
        results = [AGAIN, *error.args]
    except Stopped:
        results = [STOP]
    except (actions.ActionError, CannotDo, ModelError) as error:
        results = [str(error)]
    return results, questions[0] if questions else "(didn't ask)"


class AskedAgain(Exception):
    pass


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", nargs="*", default=[PLANNER.file], help="files in Caret's models folder")
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    parser.add_argument("--show", action="store_true", help="print every exchange")
    options = parser.parse_args()
    installed = tuple(apps.App(name, name) for name in APPS)
    apps.load_apps = lambda: installed
    store.SETTINGS = Path("no saved settings")
    usual = {"browser": "Google Chrome", "email": "Outlook", "music": "Media Player"}
    apps.windows_default = lambda kind: next((app for app in installed if app.name == usual.get(kind)), None)
    actions.plan_with_model = lambda *_: None  # the settings guess has its own benchmark
    lookup.look_up = lambda words, *_: {**FOUND, **DESCRIBED}.get(words.casefold(), [])
    actions._start = None  # nothing may open, even by mistake
    for name in options.models:
        right, again, times = 0, 0, []
        with LocalModel(FOLDER / name, device=None if options.processor else "auto") as model:
            for request, answer, wanted in CASES:
                started = time.perf_counter()
                results, question = outcome(model, request, answer)
                times.append(time.perf_counter() - started)
                asked = results[0] == AGAIN
                if isinstance(wanted, set):
                    passed = asked and any(re.search(pattern, result, re.IGNORECASE) for pattern in wanted for result in results[1:])
                elif isinstance(wanted, str):
                    passed = results[0] == wanted
                else:
                    passed = not asked and len(results) == len(wanted) and all(re.search(pattern, result, re.IGNORECASE) for pattern, result in zip(wanted, results))
                right += passed
                again += not passed and asked
                if options.show:
                    print(f"  {'right' if passed else 'again' if asked else 'WRONG'} {request} / {question} / {answer} -> {results}", flush=True)
            print(f"{Path(name).name} on {model.runs_on}: {right} right, {again} asked again, {len(CASES) - right - again} wrong of {len(CASES)}; "
                  f"median {sorted(times)[len(times) // 2]:.2f}s", flush=True)
