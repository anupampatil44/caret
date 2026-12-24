"""How good Caret's question is when it doesn't understand a request. Nothing is opened or clicked.

    python benchmarks/clarify.py [--live] [--processor] [--show] [model.gguf ...]

useful = one of the answers offered is what was meant, none = no answer passed the checks, so Caret says it doesn't know,
unhelpful = it asked, but the right answer wasn't there.
"""

import argparse
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vague import APPS, use_notes  # noqa: E402

from caret import apps, lookup, memory, planner  # noqa: E402
from caret.agent import good_answers, good_question  # noqa: E402
from caret.models import FOLDER, PLANNER  # noqa: E402
from caret.runtime import LocalModel, ModelError  # noqa: E402

# Made-up search results, so the test needs no internet.
FOUND = {
    "obs": ["OBS Studio: free app for recording the screen and live streaming", "OBS: Norwegian supermarket chain"],
    "photoshop": ["Adobe Photoshop: image editing software", "How to photoshop a picture: 10 easy tips"],
    "davinci": ["DaVinci Resolve: video editing software from Blackmagic Design", "Leonardo da Vinci: Italian painter"],
    "onenote": ["Microsoft OneNote: note-taking app, now in the Microsoft Store"],
    "audacity": ["Audacity: free audio editor and recorder", "Audacity definition: boldness"],
    "claude": ["Claude: AI assistant made by Anthropic", "Claude Monet: French painter"],
    "blender": ["Blender: free 3D modelling software", "The 9 best blenders for smoothies"],
    "fortnite": ["Fortnite: online game by Epic Games"],
    "duolingo": ["Duolingo: language learning app and website"],
    "zorbtastic": [],
}
NONE = "NONE"  # nothing sensible to offer, so offering nothing is right
# Written on 23 December 2026, before the prompt. Three vague ones first accepted any
# answer, and were made stricter after the first run. (request, name to look up or "", what a useful answer contains)
CASES = [
    ("open obs", "obs", r"obs studio"),
    ("open photoshop", "photoshop", r"photoshop|paint|photos"),
    ("start davinci", "davinci", r"davinci resolve"),
    ("open onenote", "onenote", r"onenote|sticky notes"),
    ("launch audacity", "audacity", r"audacity"),
    ("open claude", "claude", r"claude"),
    ("open blender", "blender", r"blender"),
    ("fire up fortnite", "fortnite", r"fortnite"),
    ("open duolingo", "duolingo", r"duolingo"),
    ("open zorbtastic", "zorbtastic", NONE),
    ("do the thing", "", NONE),
    ("fix it", "", r"settings"),
    ("sort out my files", "", r"open (file explorer|documents|downloads|desktop)"),
    ("i'm bored", "", r"youtube|netflix|steam|music|spotify|game"),
    ("make it better", "", NONE),
    ("i need to talk to someone", "", r"zoom|mail|outlook|teams"),
    ("the usual", "", NONE),
    ("help me with my photos", "", r"photos|pictures|paint"),
]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", nargs="*", default=[PLANNER.file], help="files in Caret's models folder")
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    parser.add_argument("--live", action="store_true", help="search with Parallel instead of the made-up results. Sends the ten names below")
    parser.add_argument("--notes", action="store_true", help="as if the user had saved ten notes")
    parser.add_argument("--show", action="store_true", help="print every question")
    options = parser.parse_args()
    installed = tuple(apps.App(name, name) for name in APPS)
    apps.load_apps = lambda: installed
    apps.windows_default = lambda kind: None
    use_notes(options.notes)
    if options.live:
        for words in FOUND:
            FOUND[words] = lookup.look_up(words, "parallel", threading.Event())
            print(f"  {words}: {[line[:90] for line in FOUND[words]]}", flush=True)
            time.sleep(3)
    for name in options.models:
        useful, none, times = 0, 0, []
        with LocalModel(FOLDER / name, device=None if options.processor else "auto") as model:
            for request, words, wanted in CASES:
                started = time.perf_counter()
                try:
                    found = FOUND[words] if words else []
                    question, answers = planner.clarify(model, request, APPS, found, memory.for_model(request)) if found or not words else ("", [])
                    question, answers = good_question(question, words if found else ""), good_answers(request, answers, found)
                except ModelError as error:
                    question, answers = str(error), []
                times.append(time.perf_counter() - started)
                passed = not answers if wanted == NONE else any(re.search(wanted, answer, re.IGNORECASE) for answer in answers)
                useful += passed
                none += not answers and not passed
                if options.show:
                    print(f"  {'useful' if passed else 'none  ' if not answers else 'poor  '} {request}: {question} {answers}")
            print(f"{Path(name).name} on {model.runs_on}: {useful} useful, {none} none, {len(CASES) - useful - none} unhelpful of {len(CASES)}; "
                  f"median {sorted(times)[len(times) // 2]:.2f}s", flush=True)
