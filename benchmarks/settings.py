"""How often the model finds the right Windows setting when it is asked for in everyday words.

    python benchmarks/settings_words.py [--processor]
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caret import actions, models  # noqa: E402

CASES = [
    ("my eyes hurt, make everything dark", actions.DARK), ("the black theme is hard to read, go back to white", actions.LIGHT),
    ("I want a different picture behind my icons", "Background"), ("pair my new headphones", "Bluetooth"), ("connect to the cafe internet", "Wi-Fi"),
    ("is my computer up to date", "Windows Update"), ("everything on my screen is too small", "Display"), ("make the screen less blue in the evening", "Night light"),
    ("nobody can hear me on calls", "Sound"), ("stop the popups in the corner", "Notifications"), ("my laptop goes to sleep too quickly", "Battery"),
    ("I'm running out of room on my drive", "Storage"), ("get rid of a program I don't use", "Installed apps"), ("links should open in Firefox", "Default apps"),
    ("too many things open when I turn on my PC", "Startup apps"), ("my computer shows the wrong hour", "Date and time"), ("I need to type in French", "Language"),
    ("the pointer moves too fast", "Mouse"), ("set up my new HP printer", "Printers"), ("move the start button to the left", "Taskbar"),
    ("email Sam that I'm running late", None), ("play some jazz", None), ("what's 15% of 80", None), ("turn my photo black and white", None),
    ("rename the invoice to may", None), ("write a note about the meeting", None), ("book a table for two tonight", None), ("mute Sam on WhatsApp", None),
    ("change the background color of this slide", None), ("delete my browsing history", None), ("update my resume", None), ("print this page twice", None),
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processor", action="store_true", help="don't use the graphics card")
    options = parser.parse_args()
    names = [actions.DARK, actions.LIGHT, *actions.PAGES, actions.OTHER]
    rows = []
    with models.load(device=None if options.processor else "auto") as model:
        seen = []

        class Watch:
            def ask(self, *args):
                seen.append(model.ask(*args))
                return seen[-1]

        for request, wanted in CASES:
            started = time.perf_counter()
            actions.plan_with_model(Watch(), request)
            odds = seen[-1]
            best = max(range(len(odds)), key=odds.__getitem__)
            right = names[best] == actions.OTHER if wanted is None else names[best].startswith(wanted)
            rows.append((right, wanted, names[best], odds[best], time.perf_counter() - started))
            print(f"{'ok  ' if right else 'MISS'} {odds[best]:.2f} {request} -> {names[best]}")
    for limit in (0, 0.5, 0.6, 0.7, 0.8, 0.9):
        acted = [row for row in rows if row[2] != actions.OTHER and row[3] >= limit]
        print(f"limit {limit}: opened the right one {sum(row[0] for row in acted)}/{sum(case[1] is not None for case in CASES)}, opened a wrong one {sum(not row[0] for row in acted)}")
    print(f"median {sorted(row[4] for row in rows)[len(rows) // 2]:.2f}s")
