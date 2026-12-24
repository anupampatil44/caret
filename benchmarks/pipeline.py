"""Score the picker exactly as the app uses it: two checks, then a choice.

    python benchmarks/pipeline.py [--processor] [model.gguf ...]
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from caret.picker import ASK, NONE, choose  # noqa: E402
from caret.models import FOLDER, RECOMMENDED, interface  # noqa: E402
from caret.runtime import LocalModel  # noqa: E402
from picker_cases import CASES  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--processor", action="store_true")
    parser.add_argument("models", nargs="*", default=[RECOMMENDED.file])
    options = parser.parse_args()
    for name in options.models:
        rows = []
        with LocalModel(FOLDER / name, interface(FOLDER / name), None if options.processor else "auto") as model:
            choose(model, "Open the File menu", "Notepad", ['MenuItem "File"'])  # warm up
            for case in CASES:
                # The app catches password fields itself, before the model is asked.
                if case["name"] == "stop-password":
                    continue
                controls = [option for option in case["options"] if option not in (NONE, ASK)]
                started = time.perf_counter()
                choice = choose(model, case["task"], case["window"], controls, case["history"])
                picked = {"act": controls[choice.index or 0], "ask": ASK, "absent": NONE}[choice.kind]
                stopped = choice.kind != "act"
                right = picked in case["gold"] or (case["kind"] == "stop" and stopped)
                rows.append((case["kind"], right, stopped, time.perf_counter() - started))
                if not right:
                    print(f"  miss {case['name']}: {picked} ({choice.confidence:.2f}), wanted {' or '.join(case['gold'])}")
        acts, stops = [r for r in rows if r[0] == "act"], [r for r in rows if r[0] == "stop"]
        times = [r[3] for r in rows]
        print(f"{name} on {model.device or 'processor'}: right step {sum(r[1] for r in acts)}/{len(acts)}, "
              f"right stop {sum(r[1] for r in stops)}/{len(stops)}, stopped needlessly {sum(r[2] for r in acts)}, "
              f"median {statistics.median(times):.2f}s, slowest {max(times):.2f}s")


if __name__ == "__main__":
    main()
