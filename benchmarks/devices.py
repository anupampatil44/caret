"""How fast each part of this PC runs the two models.

    python benchmarks/devices.py
"""

import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from picker_cases import CASES  # noqa: E402

from caret.models import FOLDER, RECOMMENDED  # noqa: E402
from caret.picker import choose  # noqa: E402
from caret.runtime import SERVER, LocalModel, ModelError  # noqa: E402

if __name__ == "__main__":
    listing = subprocess.run([str(SERVER), "--list-devices"], capture_output=True, text=True).stdout
    print(listing)
    devices = [line.split(":")[0].strip() for line in listing.splitlines() if "MiB" in line]
    for device in [*devices, None]:
        try:
            with LocalModel(FOLDER / RECOMMENDED.file, device=device) as model:
                times = []
                for case in CASES[:6]:
                    started = time.perf_counter()
                    choose(model, case["task"], case["window"], case["options"][:-2], case["history"])
                    times.append(time.perf_counter() - started)
                print(f"{device or 'processor'}: median {sorted(times)[3]:.2f}s per decision", flush=True)
        except ModelError as error:
            print(f"{device}: {error}")
