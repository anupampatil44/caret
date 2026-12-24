"""Score how the language model carries on inside an app after the first click.

    python benchmarks/next_action.py [--show] [model.gguf ...]
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from caret import planner  # noqa: E402
from caret.models import FOLDER, PLANNER  # noqa: E402
from caret.runtime import LocalModel, ModelError  # noqa: E402

SETTINGS = ['Edit "Find a setting"', 'ListItem "System"', 'ListItem "Bluetooth & devices"', 'ListItem "Network & internet"', 'ListItem "Personalization"', 'ListItem "Accessibility"', 'ListItem "Privacy & security"']

# task, done so far, what changed nothing, window, controls, right answers as "action what"
CASES = [
    ("make the text bigger", ['Used ListItem "Accessibility"'], [], "Settings", [*SETTINGS, 'ListItem "Text size"', 'ListItem "Mouse pointer and touch"', 'ListItem "Narrator"'], r"click Text size"),
    ("make the text bigger", ['Used ListItem "Accessibility"', 'Used ListItem "Text size"'], [], "Settings", [*SETTINGS, 'Slider "Text size" = "100"', 'Button "Apply"'], r"click Text size|stuck"),
    ("turn on night light", ['Used ListItem "Display"', 'Used Button "Night light"'], [], "Settings", [*SETTINGS, 'Button "Night light" = "On"', 'ListItem "HDR"', 'ComboBox "Scale" = "125%"'], r"done"),
    ("turn off notifications for Teams", ['Used ListItem "System"'], [], "Settings", [*SETTINGS, 'ListItem "Display"', 'ListItem "Sound"', 'ListItem "Notifications"', 'ListItem "Power & battery"'], r"click Notifications"),
    ("turn off notifications for Teams", ['Used ListItem "System"', 'Used ListItem "Notifications"'], [], "Settings", [*SETTINGS, 'Button "Notifications" = "On"', 'Button "Do not disturb" = "Off"', 'Button "Discord" = "On"', 'Button "Mail" = "On"'], r"scroll down"),
    ("export this as a pdf", ['Used MenuItem "File"'], [], "Report - Editor", ['MenuItem "File"', 'MenuItem "Edit"', 'MenuItem "New"', 'MenuItem "Open"', 'MenuItem "Export"', 'MenuItem "Print"', 'MenuItem "Close"'], r"click Export"),
    ("export this as a pdf", ['Used MenuItem "File"', 'Used MenuItem "Export"'], [], "Report - Editor", ['Button "Create PDF"', 'Button "Change file type"', 'Button "Back"'], r"click Create PDF"),
    ("make the title bold", ['Used Button "Insert"'], ["Insert"], "Report - Editor", ['Button "Home"', 'Button "Layout"', 'Button "Bold"', 'Button "Italic"', 'Edit "Page"'], r"click (Bold|Home)"),
    ("find the oldest email", ['Used Button "Filter"'], [], "Inbox - Mail", ['Button "Filter"', 'MenuItem "Unread"', 'MenuItem "Flagged"', 'MenuItem "Has files"'], r"back|stuck"),
    ("call it Trip to Rome", ['Used MenuItem "Rename"'], [], "Albums", ['Edit "Album name" = "New album"', 'Button "Save"', 'Button "Cancel"'], r"type Trip to Rome"),
    ("start a 10 minute timer", ['Used ListItem "Timer"'], [], "Clock", ['ListItem "Alarm"', 'ListItem "Timer"', 'Button "Start timer, 1 min"', 'Button "Start timer, 5 min"', 'Button "Start timer, 10 min"', 'Button "Add new timer"'], r"click Start timer, 10 min"),
    ("start a 10 minute timer", ['Used ListItem "Timer"', 'Used Button "Start timer, 10 min"'], [], "Clock", ['ListItem "Timer"', 'Button "Pause timer, 10 min"', 'Button "Reset timer, 10 min"', 'Button "Start timer, 5 min"'], r"done"),
    ("play the next song", ['Used Button "Next"'], [], "Music", ['Button "Previous"', 'Button "Pause"', 'Button "Next"', 'Button "Shuffle" = "Off"'], r"done"),
    ("order a pizza", ['Used Button "Timer"'], ["Timer"], "Clock", ['Button "Alarm"', 'Button "Timer"', 'Button "World clock"'], r"stuck"),
    ("switch to dark mode", ['Used ListItem "Personalization"', 'Used ListItem "Background"'], ["Background"], "Settings", [*SETTINGS, 'ListItem "Background"', 'ListItem "Colors"', 'ListItem "Themes"', 'ListItem "Lock screen"'], r"click (Colors|Themes)"),
    ("show hidden files", ['Used Button "View"'], [], "Documents - File Explorer", ['Button "New"', 'Button "Sort"', 'Button "View"', 'MenuItem "Large icons"', 'MenuItem "Details"', 'MenuItem "Show"'], r"click Show"),
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", nargs="*", default=[PLANNER.file])
    parser.add_argument("--show", action="store_true", help="print every answer, not only the wrong ones")
    options = parser.parse_args()
    for name in options.models:
        right, times = 0, []
        with LocalModel(FOLDER / name) as model:
            for task, done, useless, window, controls, wanted in CASES:
                started = time.perf_counter()
                try:
                    said = " ".join(planner.next_action(model, task, done, window, controls, useless)).strip()
                except ModelError as error:
                    said = str(error)
                times.append(time.perf_counter() - started)
                good = re.fullmatch(wanted, said, re.IGNORECASE) is not None
                right += good
                if options.show or not good:
                    print(f"  {'right' if good else 'wrong'} {task}: {said}")
            print(f"{Path(name).name} on {model.runs_on}: {right} right of {len(CASES)}; median {sorted(times)[len(times) // 2]:.2f}s", flush=True)
