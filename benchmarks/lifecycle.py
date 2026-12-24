"""Starts a separate, hidden copy of the real app and checks that nothing is left behind.

    python benchmarks/lifecycle.py [--cycles 3] [--searches 5]

It measures idle rest, Quit and a crash: model servers, WebView2 processes and graphics memory. The copy keeps its settings
in a temporary folder, registers no shortcuts and shows no window, so it can run beside an installed Caret.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))


def copy(folder: Path, searches: int) -> None:
    """The app itself, told what to do by lines on its input."""
    from resources import usage

    from caret import app, lookup, models, runtime, store
    store.SETTINGS, store.HISTORY, runtime.HOME = folder / "settings.json", folder / "history.jsonl", folder
    app.kernel32.CreateEventW = lambda *_, make=app.kernel32.CreateEventW: make(None, False, False, None)  # not the installed app's name
    app.Hotkeys.set = lambda self, wanted: None
    app.Api._tray = lambda self: None
    made = []
    build = app.Api.__init__
    app.Api.__init__ = lambda self: (build(self), made.append(self))[0]
    models.Engine.REST = 8

    def listen():
        while not made or not made[0]._shape or not getattr(made[0], "_float", None):
            time.sleep(0.2)
        api = made[0]
        for window in (api._main, api._float):
            window.events.loaded.wait(60)
        time.sleep(3)
        print("ready", flush=True)
        for line in sys.stdin:
            match line.strip():
                case "warm":
                    api._engine.warm(["Notepad"])
                case "idle":
                    before = usage(-1)
                    time.sleep(10)
                    print(f"{usage(-1)[0] - before[0]:.2f} processor seconds in 10 s", flush=True)
                    continue
                case "search":
                    for _ in range(searches):
                        lookup.look_up("obs studio", "google", threading.Event())
                case "size":
                    from System import GC  # .NET tidies up late, which would look like a leak
                    GC.Collect()
                    GC.WaitForPendingFinalizers()
                    _, memory, handles = usage(-1)
                    print(f"{memory:.0f} MB, {handles} handles, {threading.active_count()} threads, {len(app.webview.windows)} windows", flush=True)
                    continue
                case "quit":
                    print("quitting", flush=True)
                    api.quit()
                    return
            print("ok", flush=True)
    threading.Thread(target=listen, daemon=True).start()
    app.start(hidden=True)


def family(root: int) -> dict[int, str]:
    """Every process started by this one, however deep."""
    listing = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, Name | ConvertTo-Json -Compress"], capture_output=True, text=True).stdout
    everything, found, fresh = json.loads(listing), {}, {root}
    while fresh:
        fresh = {item["ProcessId"] for item in everything if item["ParentProcessId"] in fresh and item["ProcessId"] not in found}
        found.update({item["ProcessId"]: item["Name"] for item in everything if item["ProcessId"] in fresh})
    return found


def alive(processes: dict[int, str]) -> list[str]:
    listing = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    running = {int(row.split('","')[1]): row.split('","')[0].strip('"') for row in listing.splitlines() if '","' in row}
    return [name for number, name in processes.items() if running.get(number, "").casefold() == name.casefold()]


def card() -> int:
    """Graphics memory in use on the whole PC, in MiB."""
    try:
        return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])
    except (OSError, IndexError):
        return 0


def count(processes: dict[int, str]) -> str:
    names = [name for name in processes.values() if name in {"llama-server.exe", "msedgewebview2.exe"}]
    return f"{names.count('llama-server.exe')} model servers, {names.count('msedgewebview2.exe')} WebView2"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--searches", type=int, default=0, help="hidden Google searches per copy. These use the internet")
    parser.add_argument("--copy", type=Path, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.copy:
        copy(options.copy, options.searches)
    for number in range(options.cycles):
        for ending in ("quit", "crash"):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                before = card()
                process = subprocess.Popen([sys._base_executable, __file__, "--copy", folder, "--searches", str(options.searches)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                           env={**os.environ, "PYTHONPATH": ";".join(sys.path)}, creationflags=subprocess.CREATE_NO_WINDOW)

                def tell(word: str) -> str:
                    process.stdin.write(word + "\n")
                    process.stdin.flush()
                    return process.stdout.readline().strip()
                process.stdout.readline()
                print(f"{ending} {number + 1}: started, {tell('size')}; idle: {tell('idle')}")
                for again in range(2):
                    tell("warm")
                    loaded = family(process.pid)
                    print(f"  models loaded: {count(loaded)}, graphics memory {card() - before:+} MiB")
                    time.sleep(26)  # longer than the shortened rest and the app's 15 s check
                    print(f"  after resting: {count(family(process.pid))}, graphics memory {card() - before:+} MiB, {tell('size')}")
                if options.searches:
                    tell("search")
                    time.sleep(2)
                    print(f"  after {options.searches} searches: {count(family(process.pid))}, {tell('size')}")
                tell("warm")
                everything = {process.pid: "python.exe", **family(process.pid)}
                if ending == "quit":
                    tell("quit")
                else:
                    process.kill()
                started = time.monotonic()
                while (left := alive(everything)) and time.monotonic() - started < 20:
                    time.sleep(0.2)
                print(f"  after {ending}: {len(left)} of {len(everything)} processes left after {time.monotonic() - started:.1f}s {left or ''}, graphics memory {card() - before:+} MiB", flush=True)
                process.kill()
