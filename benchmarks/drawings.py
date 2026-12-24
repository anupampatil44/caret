"""Draws ten subjects as pictures, with the same strokes Caret makes in Paint, so a person can judge them.

    python benchmarks/drawings.py [--out folder] [--only word] [model.gguf ...]
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from caret import drawing  # noqa: E402
from caret.models import FOLDER, PLANNER, ModelError  # noqa: E402
from caret.runtime import LocalModel  # noqa: E402

SUBJECTS = ["a duck", "a cat", "a house", "a tree", "the sun", "a car", "a fish", "a flower", "a smiley", "a boat"]
OTHERS = ["a rabbit", "a penguin", "a bird", "a butterfly", "a train", "an apple", "a robot", "a turtle", "an umbrella", "a bicycle"]
SIZE = 300

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", nargs="*", default=[PLANNER.file])
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--only", default="")
    parser.add_argument("--others", action="store_true", help="ten more subjects, which only the model can draw")
    parser.add_argument("--model-only", action="store_true", help="don't use the pictures Caret knows")
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    subjects = [subject for subject in (OTHERS if options.others else SUBJECTS) if options.only in subject]
    for name in options.models:
        sheet = Image.new("RGB", (SIZE * 5, (SIZE + 24) * ((len(subjects) + 4) // 5)), "white")
        pen = ImageDraw.Draw(sheet)
        with LocalModel(FOLDER / name) as model:
            for number, subject in enumerate(subjects):
                x, y, started = number % 5 * SIZE, number // 5 * (SIZE + 24), time.perf_counter()
                try:
                    shapes = (None if options.model_only else drawing.known(subject)) or drawing.plan(model, subject)
                except ModelError as error:
                    shapes = []
                    print(f"  {subject}: {error}")
                for stroke in drawing.strokes(shapes, (x + 10, y + 24, x + SIZE - 10, y + SIZE + 4)):
                    pen.line(stroke, fill="black", width=3, joint="curve")
                pen.text((x + 10, y + 6), f"{subject}: {len(shapes)} shapes, {time.perf_counter() - started:.1f}s", fill="gray")
        path = options.out / f"drawings-{Path(name).stem}{'-others' if options.others else ''}.png"
        sheet.save(path)
        print(path)
