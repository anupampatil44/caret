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
    run(5, "Open Notepad, write buy milk and save it as groceries", "done", 4.2, "Saved groceries.txt in Documents.", STEPS),
    run(4, "rename invoice.pdf to may.pdf and move it to Documents", "done", 0.9, "Moved may.pdf to Documents.", [{"title": "Renamed invoice.pdf to may.pdf.", "app": "Files", "at": 0.4}]),
    run(3, "delete old-draft.txt", "stopped", 3.1, "Stopped. Nothing more will happen.", []),
    run(2, "turn on dark mode", "done", 0.3, "Windows is now in dark mode.", [{"title": "Windows is now in dark mode.", "app": "Settings", "at": 0.3}]),
]
STATE = {
    "version": __version__, "settings": {**store.DEFAULTS, "ready": True, "defaults": {"browser": "Google Chrome"}, "names": {"journal": "Sticky Notes"}}, "startup": True, "suggestions": SUGGESTIONS, "runs": RUNS, "current": None, "installed": True, "card": CARD, "keyProblems": [],
    "apps": ["Google Chrome", "Microsoft Edge", "Outlook", "Media Player", "Spotify", "Notepad", "Sticky Notes"],
    "choices": [{"kind": "browser", "label": "Web browser", "windows": "Microsoft Edge", "apps": ["Google Chrome", "Microsoft Edge"]}, {"kind": "email", "label": "Email", "windows": "Outlook", "apps": ["Outlook"]},
                {"kind": "music", "label": "Music", "windows": "Media Player", "apps": ["Media Player", "Spotify"]}, {"kind": "notes", "label": "Notes", "windows": "", "apps": ["Notepad", "Sticky Notes"]}],
    "models": [{"id": source.sha256, "job": job, "name": source.repo, "file": source.file, "size": source.size, "license": source.license, "used": source == models.DEFAULT[job], "here": True,
                "kind": "recommended" if source == models.DEFAULT[job] else "smaller"} for job in models.DEFAULT for source in (models.DEFAULT[job], models.SMALLER[job])],
}
CARD_SHOWN = {"text": "unsloth/Qwen3.5-4B-GGUF", "name": "unsloth/Qwen3.5-4B-GGUF", "link": "", "maker": "unsloth", "madeFrom": "Qwen/Qwen3.5-4B", "parameters": 4205751296, "downloads": 2314043, "likes": 680,
              "updated": "2026-03-02", "license": "apache-2.0", "problem": "", "advice": "", "files": [{"id": "1", "file": "Qwen3.5-4B-Q4_K_M.gguf", "size": 2740937888, "room": CARD}]}

FRESH = {**store.DEFAULTS}


def asking(task, title, facts, answers, no="No"):
    return {"current": {"id": "9", "task": task, "status": "asking", "started": time.time() - 2, "steps": [], "message": "", "undo": False, "ask": {"title": title, "facts": facts, "answers": answers, "no": no}}}


# file name, page, width, height, what is different from STATE
SCENES = [
    ("home", "main", 1040, 640, {}),
    ("models", "main", 1040, 1040, {"page": "models", "found": {"write": CARD_SHOWN}}),
    ("settings", "main", 1040, 1190, {"page": "settings"}),
    ("welcome", "main", 1040, 720, {"installed": False, "settings": {**FRESH, "theme": "dark"}}),
    ("defaults", "main", 1040, 720, {"installed": False, "job": {"title": "Downloading Caret's models", "done": 1.62e9, "total": 5.96e9}, "settings": {**FRESH, "theme": "dark"}}),
    ("searching", "float", 500, 60, {"current": {"id": "9", "task": "open obs", "status": "working", "doing": "Searching the web for “obs”", "started": time.time() - 1, "steps": [], "message": "", "ask": None, "undo": False}}),
    ("remember", "float", 500, 190, asking("open youtube in chrome", "Always use Google Chrome for websites?", [["Done", "Opened youtube.com in Chrome."], ["Change it later", "Settings, Memory"]], [["yes", "Always"]])),
    ("bar", "float", 680, 412, {}),
    ("approval", "float", 500, 190, asking("delete old-draft.txt", "Move old-draft.txt to the Recycle Bin?", [["Where", r"In C:\Users\you\Documents"], ["Why ask", "This removes the file."]], [["yes", "Allow"]])),
    ("question", "float", 500, 330, asking("start davinci", "Did you mean DaVinci Resolve?", [["You said", "start davinci"], ["Looked up", "“davinci” with Parallel"]],
                                           [["a", "Search google for DaVinci Resolve"], ["b", "Search youtube for DaVinci Resolve tutorial"], ["c", "Search in my browser"]], "None of these")),
]

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        web = Path(folder) / "web"
        shutil.copytree(DOCS.parent / "src/caret/web", web)
        page = (web / "index.html").read_text(encoding="utf-8")
        for name, view, width, height, changes in SCENES:
            stub = (f"<script>window.pywebview = {{ api: new Proxy({{}}, {{ get: (_, name) => async () => name === 'state' ? {json.dumps(STATE)} : null }}) }};"
                    f"App.start().then(() => {{ App.set({{ settings: {{ ...App.state.settings, theme: 'dark' }} }}); App.set({json.dumps(changes)}); }});</script></body>")
            (web / f"{name}.html").write_text(page.replace("</body>", stub), encoding="utf-8")
            target = DOCS / "images" / f"{name}.png"
            target.parent.mkdir(exist_ok=True)
            subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={folder}/profile", f"--window-size={width},{height}", "--force-device-scale-factor=1.5",
                            "--virtual-time-budget=3000", f"--screenshot={target}", f"{(web / f'{name}.html').as_uri()}#{view}"], check=True, capture_output=True, timeout=60)
            print(target)
