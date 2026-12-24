"""Makes the moving picture at the top of the README, once in dark and once in light.

    python docs/demo.py

Every frame is Caret's real bar or card, drawn by the app's own pages, with the words the app says for these requests.
Nothing is run, opened or sent, so it is a walkthrough and not a recording. The timing is close to the real thing.
"""

import io
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from screenshots import DOCS, STATE, copy_pages, take

WIDTH, HEIGHT, TICK = 830, 560, 0.15
LOOK = """<style>
  body { background: var(--bg) !important; }
  #root { position: absolute; top: 100px; left: 50%; height: auto; zoom: 1.15; transform: translateX(-50%); overflow: hidden; border: 1px solid var(--line-strong); border-radius: 8px; }
  .view-bar #root { width: 680px; } .view-pill #root { width: 440px; zoom: 1.25; }
  .spinner { animation: none; }
  .says { position: absolute; top: 20px; width: 100%; text-align: center; }
  .says b { display: block; font: 600 25px/1.3 "Segoe UI Variable Display", "Segoe UI", sans-serif; }
  .says span { font-size: 17px; color: var(--muted); }
</style>"""


def scenes():
    """(seconds on screen, title, what it shows, state of the page) for every frame."""
    def typing(says, text, before, at_once):
        for end in range(at_once, len(text) + at_once, at_once):
            yield 0.07, *says, {"typed": text[:end], "runs": before}
        yield 0.7, *says, {"typed": text, "runs": before}

    def pill(task, seconds, status="working", steps=(), **more):
        return {"expanded": False, **{key: more.pop(key) for key in ("expanded", "focus") if key in more},
                "current": {"id": "1", "task": task, "status": status, "seconds": max(seconds, 0.01), "steps": [{"title": step} for step in steps], "message": "", "undo": False, "ask": None, "turn": seconds, **more}}

    def working(says, task, start, end, **more):
        for tick in range(round((end - start) / TICK)):
            yield TICK, *says, pill(task, start + tick * TICK, **more)

    says, task = ("It asks instead of guessing", "A name it doesn't know gets looked up, then you choose"), "open davinci"
    looked, opened = "Searched the web for “davinci” with Parallel", "Opened google.com."
    question = {"title": "Did you mean DaVinci Resolve?", "facts": [["You said", task], ["Looked up", "“davinci” with Parallel"]], "no": "Cancel", "box": True,
                "answers": [["a", "Search google for DaVinci Resolve"], ["b", "Search youtube for DaVinci Resolve tutorial"], ["browser", "Search in my browser"]]}
    yield 0.9, *says, {"typed": "", "runs": []}
    yield from typing(says, task, [], 1)
    yield from working(says, task, 0, 1.2, doing="Searching the web for “davinci”")
    yield from working(says, task, 1.2, 2.25, steps=[looked])
    yield 3.0, *says, pill(task, 3, "asking", [looked], ask=question)
    yield 0.6, *says, pill(task, 5, "asking", [looked], ask=question, focus="answer-0")
    yield 1.6, *says, pill(task, 5, "done", [looked, opened], message=f"{looked}. {opened}")

    says, task, steps = ("It works through several steps", "Open, type and save, in the apps you already have"), "open Notepad, write buy milk and save it as shopping", ["Opened Notepad.", "Typed 8 characters", "Saved shopping.txt in Documents"]
    yield from typing(says, task, ["open davinci"], 3)
    for done, (start, end) in enumerate(((0, 0.45), (0.45, 1.8), (1.8, 3.9))):
        yield from working(says, task, start, end, steps=steps[:done], expanded=True)
    yield 2.2, *says, pill(task, 4, "done", steps, message="Typed 8 characters. Saved shopping.txt in Documents.", expanded=True)

    says, task, moved = ("It waits for your yes", "Deleting, sending, buying and installing always ask first"), "delete old-draft.txt", "Moved old-draft.txt to the Recycle Bin. You can restore it from there."
    question = {"title": "Move old-draft.txt to the Recycle Bin?", "facts": [["Where", r"In C:\Users\you\Documents"], ["Why ask", "This removes the file."]], "answers": [["yes", "Allow"]], "no": "No"}
    yield from typing(says, task, ["open Notepad, write buy milk and save it as shopping", "open davinci"], 2)
    yield 2.6, *says, pill(task, 0, "asking", ask=question)
    yield 0.6, *says, pill(task, 2, "asking", ask=question, focus="answer-0")
    yield 2.4, *says, pill(task, 3, "done", [moved], message=moved)


def page(html: str, theme: str, title: str, detail: str, frame: dict) -> str:
    changes = {**frame, "runs": [{"task": task} for task in frame.get("runs", [])]}
    turn = changes.get("current", {}).get("turn", 0) * 400  # the app's spinner turns once in 0.9 seconds
    then = f"""
      const field = document.querySelector(".bar-input");
      if (field) {{ field.value = {json.dumps(frame.get("typed", ""))}; field.dispatchEvent(new Event("input")); }}
      document.querySelector(".spinner")?.style.setProperty("transform", "rotate({turn}deg)");
      const chosen = document.querySelector('[data-key="{frame.get("focus", "")}"]');
      if (chosen) chosen.style.outline = "2px solid var(--accent)", chosen.style.outlineOffset = "2px";"""
    return html(changes, theme, then, LOOK, f'<div class="says"><b>{title}</b><span>{detail}</span></div>')


def make(folder: Path, theme: str) -> None:
    html, frames = copy_pages(folder), list(scenes())

    def draw(number: int) -> Image.Image:
        _, title, detail, frame = frames[number]
        shot = folder / f"{theme}-{number}.png"
        take(folder, page(html, theme, title, detail, frame), f"{theme}-{number}", "float", WIDTH, HEIGHT, 2, shot)
        return Image.open(io.BytesIO(shot.read_bytes())).convert("RGB")
    with ThreadPoolExecutor(6) as pool:
        shots = list(pool.map(draw, range(len(frames))))
    # One set of colors for every frame, so nothing flickers.
    sheet = Image.new("RGB", (WIDTH, HEIGHT * len(shots[::6])))
    for place, shot in enumerate(shots[::6]):
        sheet.paste(shot.resize((WIDTH, HEIGHT)), (0, place * HEIGHT))
    # The most used colors exactly as they are, then a spread that keeps the small red and amber parts.
    used = [color for _, color in sorted(sheet.getcolors(1 << 24), reverse=True)[:160]]
    spread = sheet.quantize(96, Image.Quantize.MAXCOVERAGE).getpalette()[: 96 * 3]
    colors = Image.new("P", (1, 1))
    colors.putpalette([part for color in used for part in color] + spread)
    flat = [shot.quantize(palette=colors, dither=Image.Dither.NONE) for shot in shots]
    target = DOCS / "images" / f"demo-{theme}.gif"
    flat[0].save(target, save_all=True, append_images=flat[1:], duration=[round(frame[0] * 1000) for frame in frames], loop=0, disposal=1)
    print(f"{target}: {len(frames)} frames, {sum(frame[0] for frame in frames):.1f} s, {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    assert STATE["settings"]["web_help"] == "parallel"  # the story shows a search with it
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        for shade in ("dark", "light"):
            make(Path(name), shade)
