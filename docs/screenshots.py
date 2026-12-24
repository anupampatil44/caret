"""Takes the README's pictures: Caret's real pages with sample data, in a hidden Edge window.

    python docs/screenshots.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DOCS = Path(__file__).parent
sys.path.insert(0, str(DOCS.parent / "src"))

from caret import __version__, models, store  # noqa: E402
from caret.app import SUGGESTIONS  # noqa: E402

EDGE = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
CARD = "NVIDIA GeForce RTX 4060 Laptop GPU"
STEPS = [{"title": "Opened Notepad.", "app": "Notepad", "at": 0.6}, {"title": "Typed 8 characters", "app": "Notepad", "at": 2.1}, {"title": "Saved groceries.txt in Documents", "app": "Notepad", "at": 4.0}]


def run(number, task, status, seconds, message, steps):
    return {"id": str(number), "at": f"2026-12-23T1{number}:2{number}:00-06:00", "task": task, "status": status, "seconds": seconds, "message": message, "device": CARD, "steps": steps}


RUNS = [
    run(5, "Open Notepad, write buy milk and save it as groceries", "done", 4.2, "Typed 8 characters. Saved groceries.txt in Documents.", STEPS),
    run(4, "rename invoice.pdf to may.pdf and move it to Documents", "done", 0.9, "Renamed invoice.pdf to may.pdf. Moved may.pdf to Documents.", [{"title": "Renamed invoice.pdf to may.pdf.", "app": "Files", "at": 0.8}, {"title": "Moved may.pdf to Documents.", "app": "Files", "at": 0.9}]),
    run(3, "delete old-draft.txt", "stopped", 3.1, "Stopped. Nothing more will happen.", []),
    run(2, "turn on dark mode", "done", 0.3, "Windows is now in dark mode.", [{"title": "Windows is now in dark mode.", "app": "Settings", "at": 0.3}]),
]
NOTES = [("My email is Gmail. Open it in Chrome.", "email → Gmail in Chrome", ""), ("When I say journal I mean Sticky Notes.", "journal → Sticky Notes", ""),
         ("I listen to music on Spotify in the browser.", "music → Spotify in your browser", ""), ("I like short answers.", "", "")]
STATE = {
    "version": __version__, "settings": {**store.DEFAULTS, "ready": True}, "startup": True, "suggestions": SUGGESTIONS, "runs": RUNS, "current": None, "installed": True, "card": CARD, "keyProblems": [],
    "keyDefaults": {name: store.DEFAULTS[name] for name in ("open_keys", "stop_keys")}, "loaded": None, "connected": False,
    "apps": ["Google Chrome", "Microsoft Edge", "Outlook", "Media Player", "Spotify", "Notepad", "Sticky Notes"],
    "notes": {"text": "\n".join(text for text, *_ in NOTES), "file": "", "lines": [{"text": text, "means": means, "problem": problem, "replaced": False} for text, means, problem in NOTES]},
    "models": [{"id": source.sha256, "job": job, "name": source.repo, "file": source.file, "size": source.size, "license": source.license, "used": source == models.DEFAULT[job], "here": True,
                "kind": "recommended" if source == models.DEFAULT[job] else "smaller"} for job in models.DEFAULT for source in (models.DEFAULT[job], models.SMALLER[job])],
}
CARD_SHOWN = {"text": "unsloth/Qwen3.5-4B-GGUF", "name": "unsloth/Qwen3.5-4B-GGUF", "link": "", "maker": "unsloth", "madeFrom": "Qwen/Qwen3.5-4B", "parameters": 4205751296, "downloads": 2314043, "likes": 680,
              "updated": "2026-03-02", "license": "apache-2.0", "problem": "", "advice": "", "files": [{"id": "1", "file": "Qwen3.5-4B-Q4_K_M.gguf", "size": 2740937888, "room": CARD}]}

FRESH = {**store.DEFAULTS}
EMPTY = {"text": "", "file": "", "lines": []}


def asking(task, title, facts, answers, no="No", box=False):
    return {"current": {"id": "9", "task": task, "status": "asking", "steps": [], "message": "", "undo": False, "ask": {"title": title, "facts": facts, "answers": answers, "no": no, "box": box}}}


# file name, page, width, height, what is different from STATE
SCENES = [
    ("home", "main", 1040, 640, {}),
    ("models", "main", 1040, 1040, {"page": "models", "found": {"write": CARD_SHOWN}}),
    ("settings", "main", 1040, 1370, {"page": "settings"}),
    ("memory", "main", 1040, 640, {"page": "settings"}),
    ("welcome", "main", 1040, 720, {"installed": False, "settings": {**FRESH, "theme": "dark"}}),
    ("notes", "main", 1040, 720, {"installed": False, "notes": EMPTY, "job": {"title": "Downloading Caret's models", "done": 1.62e9, "total": 5.96e9}, "settings": {**FRESH, "theme": "dark"}}),
    ("searching", "float", 500, 60, {"current": {"id": "9", "task": "open obs", "status": "working", "doing": "Searching the web for “obs”", "steps": [], "message": "", "ask": None, "undo": False}}),
    ("remember", "float", 500, 216, asking("open my email in chrome", "Always open Gmail in Chrome for “email”?", [["Done", "Opened Gmail in Chrome."], ["Saves this note", "My email is Gmail. Open it in Chrome."], ["Change it later", "Settings, Memory"]], [["yes", "Always"]])),
    ("bar", "float", 680, 412, {}),
    ("approval", "float", 500, 190, asking("delete old-draft.txt", "Move old-draft.txt to the Recycle Bin?", [["Where", r"In C:\Users\you\Documents"], ["Why ask", "This removes the file."]], [["yes", "Allow"]])),
    ("question", "float", 500, 372, asking("open davinci", "Did you mean DaVinci Resolve?", [["You said", "open davinci"], ["Looked up", "“davinci” with Parallel"]],
                                           [["a", "Search google for DaVinci Resolve"], ["b", "Search youtube for DaVinci Resolve tutorial"], ["c", "Search in my browser"]], "Cancel", True)),
]

BOTH = {"home"}  # also taken in light


def copy_pages(folder: Path):
    """Copies the app's pages, and returns a function that makes one of them show a given state."""
    web = folder / "web"
    if not web.exists():
        shutil.copytree(DOCS.parent / "src/caret/web", web)
    index = (web / "index.html").read_text(encoding="utf-8")

    def html(changes: dict, theme: str, then: str = "", head: str = "", body: str = "") -> str:
        state = {**STATE, "settings": {**STATE["settings"], **changes.get("settings", {}), "theme": theme}}
        stub = (f"{body}<script>window.pywebview = {{ api: new Proxy({{}}, {{ get: (_, name) => async () => name === 'state' ? {json.dumps(state)} : null }}) }};"
                f"App.tick = () => {{}}; App.start().then(() => {{ App.set({json.dumps({key: value for key, value in changes.items() if key != 'settings'})}); {then} }});</script></body>")
        return index.replace("</head>", head + "</head>").replace("</body>", stub)
    return html


def take(folder: Path, html: str, name: str, view: str, width: int, height: int, scale: float, target: Path) -> None:
    source = folder / "web" / f"{name}.html"
    source.write_text(html, encoding="utf-8")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={folder}/{name}", f"--window-size={width},{height}", f"--force-device-scale-factor={scale}",
                    "--virtual-time-budget=1500", f"--screenshot={target}", f"{source.as_uri()}#{view}"], check=True, capture_output=True, timeout=120)
    shutil.rmtree(folder / name, ignore_errors=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        temporary = Path(name)
        page = copy_pages(temporary)
        for name, view, width, height, changes in SCENES:
            if "current" in changes:
                changes["current"]["started"] = time.time()  # so the clock shows only a second or two
            for theme in ("dark", "light") if name in BOTH else ("dark",):
                target = DOCS / "images" / f"{name}{'-light' if theme == 'light' else ''}.png"
                then = "[...document.querySelectorAll('h2')].find((title) => title.textContent === 'Memory').scrollIntoView();" if name == "memory" else ""
                take(temporary, page(changes, theme, then), name, view, width, height, 1.5, target)
                print(target)
