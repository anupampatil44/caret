"""What Caret's models cost this PC: time per click, memory, and processor use while working and while idle.

    python benchmarks/resources.py [--clicks 8] [--cycles 0]

`--cycles` also starts, uses and closes both models that many times, looking for anything left behind.
"""

from __future__ import annotations

import argparse
import ctypes
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

if __name__ == "__main__" and "caret" not in sys.modules:
    sys.path.append(str(Path(__file__).parents[1] / "src"))  # PYTHONPATH wins, so an older copy can be measured too

from caret import models, picker, planner  # noqa: E402
from caret.agent import FINISHED  # noqa: E402

# What Paint shows on Windows 11, the busiest window in our tests.
SHAPES = "Line, Curve, Oval, Rectangle, Rounded rectangle, Polygon, Triangle, Right triangle, Diamond, Pentagon, Hexagon, Right arrow, Left arrow, Up arrow, Down arrow, Four-point star, Five-point star, Six-point star, Oval callout, Cloud callout, Heart, Lightning".split(", ")
COLOURS = "Black, Gray, Dark red, Red, Orange, Yellow, Green, Turquoise, Indigo, Purple, White, Light gray, Brown, Rose, Gold, Light yellow, Lime, Light turquoise, Blue-gray, Lavender".split(", ")
PAINT = ['MenuItem "File"', 'MenuItem "Edit"', 'MenuItem "View"', *(f'Button "{name}"' for name in "Save, Share, Rotate, Flip, Resize and skew, Pencil, Fill, Text, Eraser, Color picker, Magnifier".split(", ")),
         *(f'{kind} "{name}"' for name in SHAPES for kind in ("ListItem", "Button")), *(f'ListItem "{name}"' for name in COLOURS), 'Button "Edit colors"', 'Slider "Size" = "3 pixels"', 'Button "Zoom in"', 'Button "Close"']


class _Memory(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD), *((name, ctypes.c_size_t) for name in ("peak_set", "set", "a", "b", "c", "d", "page", "peak_page", "private"))]


def usage(handle: int) -> tuple[float, float, int]:
    """Processor seconds, private memory in MB, and open handles of one process."""
    times, memory, handles = [wintypes.FILETIME() for _ in range(4)], _Memory(), wintypes.DWORD()
    memory.size = ctypes.sizeof(memory)
    ctypes.windll.kernel32.GetProcessTimes(wintypes.HANDLE(handle), *map(ctypes.byref, times))
    ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(handle), ctypes.byref(memory), memory.size)
    ctypes.windll.kernel32.GetProcessHandleCount(wintypes.HANDLE(handle), ctypes.byref(handles))
    return sum(part.dwHighDateTime << 32 | part.dwLowDateTime for part in times[2:]) / 1e7, memory.private / 2**20, handles.value


def servers() -> int:
    listing = subprocess.run(["tasklist", "/fi", "imagename eq llama-server.exe", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    return listing.count("llama-server")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clicks", type=int, default=8)
    parser.add_argument("--cycles", type=int, default=0)
    options = parser.parse_args()
    engine, others = models.Engine(), servers()
    print(f"{Path(models.__file__).parent}, {others} other model servers running, {len(PAINT)} controls")
    started = time.perf_counter()
    engine.warm(["Calculator", "Notepad", "Paint"])
    print(f"both models ready in {time.perf_counter() - started:.1f}s on {engine.runs_on()}")
    running = {job: int(model._process._handle) for job, model in engine._running.items()}

    def show(label: str, seconds: float, before: dict) -> None:
        now = {job: usage(handle) for job, handle in running.items()}
        print(f"{label:>10}: {seconds:4.1f}s, " + ", ".join(f"{job} {now[job][1]:,.0f} MB and {now[job][0] - before[job][0]:.1f} processor seconds" for job in now), flush=True)

    done: list[str] = []
    for number in range(1, options.clicks + 1):
        before, started = {job: usage(handle) for job, handle in running.items()}, time.perf_counter()
        picker.choose(engine.decide(), "draw a duck", "Untitled - Paint", PAINT, done)
        done = [*done, f'Used Button "{SHAPES[number]}"'][-4:]
        engine.decide().yes({"task": "draw a duck", "window": "Untitled - Paint", "done so far": done}, FINISHED)
        show(f"click {number}", time.perf_counter() - started, before)
    for request in ("i need to jot something down", "my screen is too bright"):
        before, started = {job: usage(handle) for job, handle in running.items()}, time.perf_counter()
        planner.split(engine.write(), request, ["Notepad", "Paint"])
        show("steps", time.perf_counter() - started, before)
    before = {job: usage(handle) for job, handle in running.items()}
    time.sleep(10)
    show("idle", 10, before)
    engine.close()
    print(f"closed, {servers() - others} of our model servers left")

    own = ctypes.windll.kernel32.GetCurrentProcess()
    for number in range(1, options.cycles + 1):
        engine.warm(["Notepad"])
        engine.decide().yes({"task": "print this"}, FINISHED)
        engine.close()
        _, memory, handles = usage(own)
        print(f"  cycle {number}: this process {memory:.0f} MB, {handles} handles, {threading.active_count()} threads, {servers() - others} servers left", flush=True)
