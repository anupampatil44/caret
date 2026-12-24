"""Plans a simple picture as shapes on a 100 by 100 grid, and turns them into pen strokes. Moving the mouse is hands.draw.

Common subjects are drawn from the list below. For anything else the language model names the shapes and this
file checks them. Small models draw badly (benchmarks/drawings.py), so Caret says when a picture is its own attempt.
"""

from __future__ import annotations

import json
import math
import re

from caret.runtime import LocalModel, ModelError

MOST_SHAPES = 24
Point = tuple[int, int]
Area = tuple[int, int, int, int]  # left, top, right, bottom

_RULES = """You draw simple line pictures, like a child's colouring book, on a grid.
x goes from 0 on the left to 100 on the right. y goes from 0 at the TOP to 100 at the BOTTOM, so the ground and feet have big y and the sky and head have small y.

Shapes, each with its numbers:
ellipse: centre x, centre y, half width, half height
line: x1, y1, x2, y2
polygon: x1, y1, x2, y2, x3, y3 and so on. It closes by itself.
curve: x1, y1, x2, y2, x3, y3 and so on. A smooth open line through the points.
rays: centre x, centre y, start distance, end distance, how many. Short lines all around a point.
petals: centre x, centre y, distance, petal size, how many. Small circles all around a point.

Rules:
- First the biggest part, then the parts joined to it, then small details such as eyes.
- Parts that belong together must touch or overlap. Nothing floats.
- Fill the grid: the whole picture should be about 80 wide or 80 tall, and in the middle.
- Animals are easiest from the side, facing right. Give the thing the features people know it by.
- Use 4 to 14 shapes. A plain shape such as a circle needs only one."""

KNOWN: dict[str, list[tuple[str, str, list[int]]]] = {
    "duck": [("head, back, tail and belly", "curve", [81, 34, 81, 24, 72, 16, 61, 18, 56, 28, 58, 39, 53, 48, 36, 51, 19, 47, 5, 36, 9, 56, 22, 74, 44, 82, 66, 79, 79, 65, 77, 50, 75, 42, 81, 34]), ("beak", "curve", [81, 26, 90, 28, 97, 33, 90, 36, 80, 35]),
             ("eye", "ellipse", [71, 26, 2, 2]), ("wing", "curve", [28, 58, 40, 71, 56, 68, 64, 56, 46, 57, 28, 58]), ("water", "curve", [1, 86, 13, 90, 25, 86, 37, 90, 49, 86, 61, 90, 73, 86, 85, 90, 97, 86])],
    "cat": [("body", "ellipse", [50, 70, 20, 24]), ("head", "ellipse", [50, 32, 19, 16]), ("left ear", "polygon", [33, 25, 33, 6, 46, 17]), ("right ear", "polygon", [54, 17, 67, 6, 67, 25]), ("left eye", "ellipse", [43, 30, 2, 3]), ("right eye", "ellipse", [57, 30, 2, 3]),
            ("nose", "polygon", [48, 36, 52, 36, 50, 39]), ("mouth", "curve", [44, 41, 47, 43, 50, 39, 53, 43, 56, 41]), ("left whiskers", "line", [40, 38, 22, 36]), ("right whiskers", "line", [60, 38, 78, 36]), ("tail", "curve", [68, 82, 86, 80, 88, 62, 80, 52])],
    "dog": [("body", "ellipse", [42, 56, 28, 15]), ("head", "ellipse", [76, 36, 13, 12]), ("snout", "ellipse", [90, 41, 8, 5]), ("nose", "ellipse", [96, 39, 2, 2]), ("ear", "polygon", [68, 28, 62, 48, 74, 40]), ("eye", "ellipse", [79, 33, 2, 2]),
            ("front leg", "polygon", [58, 69, 66, 64, 66, 90, 58, 90]), ("back leg", "polygon", [20, 65, 28, 69, 28, 90, 20, 90]), ("tail", "curve", [15, 52, 6, 42, 6, 28])],
    "house": [("wall", "polygon", [22, 46, 78, 46, 78, 92, 22, 92]), ("roof", "polygon", [12, 46, 50, 12, 88, 46]), ("chimney", "polygon", [66, 26, 66, 12, 76, 12, 76, 35]), ("door", "polygon", [43, 92, 43, 66, 57, 66, 57, 92]), ("door knob", "ellipse", [54, 80, 1, 1]),
              ("left window", "polygon", [28, 54, 38, 54, 38, 64, 28, 64]), ("right window", "polygon", [62, 54, 72, 54, 72, 64, 62, 64])],
    "tree": [("leaves", "curve", [44, 62, 26, 62, 14, 48, 24, 34, 28, 18, 50, 8, 72, 18, 76, 34, 86, 48, 74, 62, 56, 62, 44, 62]), ("trunk", "polygon", [44, 62, 56, 62, 60, 94, 40, 94]), ("ground", "line", [20, 94, 80, 94]),
             ("apple", "ellipse", [36, 42, 3, 3]), ("second apple", "ellipse", [54, 26, 3, 3]), ("third apple", "ellipse", [66, 46, 3, 3])],
    "sun": [("sun", "ellipse", [50, 50, 24, 24]), ("rays", "rays", [50, 50, 30, 46, 12]), ("left eye", "ellipse", [42, 45, 2, 3]), ("right eye", "ellipse", [58, 45, 2, 3]), ("smile", "curve", [40, 56, 50, 63, 60, 56])],
    "car": [("body", "polygon", [4, 70, 4, 52, 22, 48, 34, 30, 66, 30, 80, 48, 96, 54, 96, 70]), ("back wheel", "ellipse", [26, 72, 10, 10]), ("front wheel", "ellipse", [74, 72, 10, 10]), ("back hub", "ellipse", [26, 72, 4, 4]), ("front hub", "ellipse", [74, 72, 4, 4]),
            ("back window", "polygon", [28, 47, 37, 35, 48, 35, 48, 47]), ("front window", "polygon", [53, 35, 64, 35, 73, 47, 53, 47]), ("headlight", "ellipse", [92, 59, 2, 3]), ("handle", "line", [52, 54, 58, 54])],
    "fish": [("body", "ellipse", [44, 50, 34, 20]), ("tail", "polygon", [76, 50, 96, 32, 96, 68]), ("eye", "ellipse", [24, 45, 3, 3]), ("mouth", "curve", [11, 54, 16, 57, 21, 56]), ("gill", "curve", [34, 38, 39, 50, 34, 62]),
             ("top fin", "curve", [32, 32, 46, 18, 58, 32]), ("bottom fin", "curve", [38, 69, 46, 80, 54, 69])],
    "flower": [("middle", "ellipse", [50, 30, 8, 8]), ("petals", "petals", [50, 30, 15, 7, 8]), ("stem", "line", [50, 52, 50, 95]), ("left leaf", "curve", [50, 80, 36, 76, 28, 64, 42, 66, 50, 80]), ("right leaf", "curve", [50, 72, 64, 68, 72, 56, 58, 58, 50, 72])],
    "smiley": [("face", "ellipse", [50, 50, 42, 42]), ("left eye", "ellipse", [36, 38, 4, 6]), ("right eye", "ellipse", [64, 38, 4, 6]), ("smile", "curve", [28, 60, 37, 72, 50, 77, 63, 72, 72, 60])],
    "boat": [("hull", "polygon", [10, 68, 90, 68, 76, 88, 24, 88]), ("mast", "line", [48, 68, 48, 8]), ("big sail", "polygon", [52, 12, 52, 62, 84, 62]), ("small sail", "polygon", [44, 22, 44, 62, 18, 62]), ("water", "curve", [2, 92, 14, 96, 26, 92, 38, 96, 50, 92, 62, 96, 74, 92, 86, 96, 98, 92])],
    "snowman": [("body", "ellipse", [50, 72, 24, 22]), ("head", "ellipse", [50, 34, 16, 16]), ("hat", "polygon", [38, 20, 38, 4, 62, 4, 62, 20]), ("brim", "line", [30, 20, 70, 20]), ("left eye", "ellipse", [44, 31, 2, 2]), ("right eye", "ellipse", [56, 31, 2, 2]),
                ("carrot", "polygon", [50, 35, 66, 38, 50, 40]), ("buttons", "ellipse", [50, 62, 2, 2]), ("second button", "ellipse", [50, 74, 2, 2]), ("left arm", "line", [28, 64, 8, 48]), ("right arm", "line", [72, 64, 92, 48])],
    "person": [("head", "ellipse", [50, 18, 12, 12]), ("body", "line", [50, 30, 50, 62]), ("arms", "line", [26, 42, 74, 42]), ("left leg", "line", [50, 62, 32, 94]), ("right leg", "line", [50, 62, 68, 94]), ("smile", "curve", [45, 21, 50, 24, 55, 21])],
    "star": [("star", "polygon", [50, 8, 61, 37, 92, 38, 67, 58, 76, 88, 50, 70, 24, 88, 33, 58, 8, 38, 39, 37])],
    "heart": [("heart", "curve", [50, 30, 38, 14, 20, 14, 8, 30, 14, 50, 50, 90, 86, 50, 92, 30, 80, 14, 62, 14, 50, 30])],
    "traffic light": [("pole", "polygon", [46, 58, 54, 58, 54, 98, 46, 98]), ("box", "polygon", [32, 2, 68, 2, 68, 58, 32, 58]), ("red", "ellipse", [50, 12, 7, 7]), ("amber", "ellipse", [50, 30, 7, 7]), ("green", "ellipse", [50, 48, 7, 7])],
    "circle": [("circle", "ellipse", [50, 50, 40, 40])],
    "square": [("square", "polygon", [10, 10, 90, 10, 90, 90, 10, 90])],
    "triangle": [("triangle", "polygon", [50, 12, 92, 88, 8, 88])],
}
_SAME = {"smiley face": "smiley", "smile": "smiley", "happy face": "smiley", "sailboat": "boat", "ship": "boat", "kitty": "cat", "kitten": "cat", "puppy": "dog", "ducky": "duck", "stick figure": "person", "stick man": "person", "love heart": "heart", "home": "house",
         "traffic signal": "traffic light", "traffic lights": "traffic light", "signal": "traffic light", "stoplight": "traffic light", "stop light": "traffic light"}
_TALL = {"house": 100, "tree": 95, "traffic light": 90, "boat": 80, "snowman": 65, "person": 60, "car": 45, "dog": 38, "sun": 35, "flower": 35, "cat": 32, "duck": 28, "fish": 25}  # next to each other
_EXAMPLES = ("cat", "fish", "flower", "house", "car", "snowman", "person", "circle")

_SHAPE = {"type": "object", "additionalProperties": False, "required": ["shapes"], "properties": {"shapes": {"type": "array", "minItems": 1, "maxItems": MOST_SHAPES, "items": {
    "type": "object", "additionalProperties": False, "required": ["part", "kind", "numbers"], "properties": {
        "part": {"type": "string", "maxLength": 30}, "kind": {"enum": ["ellipse", "line", "polygon", "curve", "rays", "petals"]},
        "numbers": {"type": "array", "minItems": 4, "maxItems": 24, "items": {"type": "integer"}}}}}}}


def known(subject: str) -> list[dict] | None:
    """The picture for "a cute duck". Anything more, such as "a duck in a hat", is for the model."""
    name = re.sub(r"^(?:(?:a|an|the|my|me|some|one|little|small|big|cute|simple|nice|basic) )+", "", " ".join(re.findall(r"[\w'-]+", subject.casefold())))
    shapes = KNOWN.get(_SAME.get(name, name))
    return _shapes(shapes) if shapes else _side_by_side(subject)


def _side_by_side(subject: str) -> list[dict] | None:
    """"a car at a traffic signal" as two known pictures on the same ground. Anything inside or on top of something is for the model."""
    parts = re.split(r",? (?:and|with|at|by|near|beside|next to|in front of|waiting at|stopped at|on(?= (?:a|an|the) (?:traffic|stop|signal))) |, ", " ".join(subject.casefold().split()))
    names = [re.sub(r"^(?:(?:a|an|the|my|some|one|little|small|big|cute) )+", "", part.strip(" .!")) for part in parts]
    names = [_SAME.get(name, name) for name in names]
    if len(names) < 2 or not all(name in KNOWN for name in names):
        return None
    shapes, across, highest = [], 0.0, max(_TALL.get(name, 60) for name in names)
    for name in names:
        points = [point for shape in _shapes(KNOWN[name]) for line in _outlines(shape["kind"], shape["numbers"]) for point in line]
        left, right = min(x for x, _ in points), max(x for x, _ in points)
        top, bottom = min(y for _, y in points), max(y for _, y in points)
        size = _TALL.get(name, 60) / (bottom - top)
        down = -top * size if name == "sun" else highest - bottom * size
        shapes += [_moved(shape, size, across - left * size, down) for shape in _shapes(KNOWN[name])]
        across += (right - left) * size + 12
    return shapes


def _moved(shape: dict, size: float, across: float, down: float) -> dict:
    numbers = [number * size for number in shape["numbers"]]
    points = 2 if shape["kind"] in {"ellipse", "rays", "petals"} else len(numbers)  # after these come sizes, not places
    numbers[:points] = [number + (down if index % 2 else across) for index, number in enumerate(numbers[:points])]
    if shape["kind"] in {"rays", "petals"}:
        numbers[4] = shape["numbers"][4]
    return {**shape, "numbers": numbers}


def _shapes(parts: list[tuple[str, str, list[int]]]) -> list[dict]:
    return [{"part": part, "kind": kind, "numbers": numbers} for part, kind, numbers in parts]


_THINGS = [name for name in KNOWN if name not in {"circle", "square", "triangle", "star", "heart", "smiley"}]
_MORE_SHAPE = {"type": "object", "additionalProperties": False, "required": ["there", "add"], "properties": {
    "there": {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 30}}, "add": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "string", "enum": _THINGS}}}}


def what_to_add(model: LocalModel, picture: bytes) -> str:
    """Looks at the picture and names one or two things that would suit it, such as "a tree and a sun"."""
    question = ("This is a picture someone is drawing. First list what is there. Then choose one or two things to add that belong in the same scene and are not there yet. "
                f'You can add: {", ".join(_THINGS)}. Reply as JSON: {{"there": ["name"], "add": ["name"]}}')
    try:
        reply = json.loads(model.write([{"role": "user", "content": question}], _MORE_SHAPE, picture=picture))
        there = " ".join(reply["there"]).casefold()
        new = [name for name in dict.fromkeys(reply["add"]) if name in _THINGS and name not in there and not any(also in there for also, known in _SAME.items() if known == name)]
    except (ValueError, KeyError, TypeError, AttributeError):
        new = []
    if not new:
        raise ModelError("I couldn't think of anything that fits this picture. Tell me what to add, for example “add a tree”.")
    return " and ".join(f"a {name}" for name in new[:2])


def plan(model: LocalModel, subject: str) -> list[dict]:
    messages = [{"role": "system", "content": _RULES}]
    for name in _EXAMPLES:
        messages += [{"role": "user", "content": f"Draw a {name}"}, {"role": "assistant", "content": json.dumps({"shapes": _shapes(KNOWN[name])})}]
    try:
        shapes = json.loads(model.write([*messages, {"role": "user", "content": f"Draw {subject}"}], _SHAPE, most=1200))["shapes"]
    except (ValueError, KeyError, TypeError) as error:
        raise ModelError("I couldn't work out how to draw that. Try something simpler.") from error
    good = [shape for shape in shapes[:MOST_SHAPES] if _fits(shape)]
    if len(good) * 2 <= len(shapes):
        raise ModelError("I couldn't work out how to draw that. Try something simpler.")
    return good


def _fits(shape: dict) -> bool:
    """Whether the shape makes sense and stays near the grid. `strokes` then fits the whole picture into the space there is."""
    kind, numbers = shape.get("kind"), shape.get("numbers")
    if not isinstance(numbers, list) or not all(type(number) is int and 0 <= number <= 100 for number in numbers):
        return False
    if kind == "ellipse":
        return len(numbers) == 4 and min(numbers[2:]) > 0
    if kind in {"rays", "petals"}:
        return len(numbers) == 5 and min(numbers[2:]) > 0 and 3 <= numbers[4] <= 24
    enough = {"line": len(numbers) == 4, "polygon": len(numbers) >= 6, "curve": len(numbers) >= 6}
    return len(numbers) % 2 == 0 and enough.get(kind, False)


def strokes(shapes: list[dict], area: Area) -> list[list[Point]]:
    """The pen strokes, in screen pixels. The picture is made as big as fits in `area`, and never leaves it."""
    lines = [line for shape in shapes for line in _outlines(shape["kind"], shape["numbers"])]
    if not lines:
        return []
    xs, ys = [x for line in lines for x, _ in line], [y for line in lines for _, y in line]
    left, top, right, bottom = area
    wide, tall = right - left - 1, bottom - top - 1
    size = min(wide / max(max(xs) - min(xs), 20), tall / max(max(ys) - min(ys), 20))  # a tiny picture stays small
    x0, y0 = left + (wide - (min(xs) + max(xs)) * size) / 2, top + (tall - (min(ys) + max(ys)) * size) / 2
    return [[(round(x0 + x * size), round(y0 + y * size)) for x, y in line] for line in lines]


def _outlines(kind: str, numbers: list[int]) -> list[list[tuple[float, float]]]:
    if kind == "ellipse":
        return [_round(*numbers)]
    if kind in {"rays", "petals"}:
        x, y, near, far, count = numbers
        around = [(math.cos(2 * math.pi * step / count), math.sin(2 * math.pi * step / count)) for step in range(count)]
        if kind == "petals":
            return [_round(x + near * across, y + near * down, far, far) for across, down in around]
        return [[(x + near * across, y + near * down), (x + far * across, y + far * down)] for across, down in around]
    points = list(zip(numbers[::2], numbers[1::2]))
    if kind == "polygon":
        return [[*points, points[0]]]
    return [_smooth(points) if kind == "curve" else points]


def _round(x: float, y: float, wide: float, tall: float) -> list[tuple[float, float]]:
    turns = 48 if max(wide, tall) > 4 else 12
    return [(x + wide * math.cos(2 * math.pi * step / turns), y + tall * math.sin(2 * math.pi * step / turns)) for step in range(turns + 1)]


def _smooth(points: list[tuple[int, int]]) -> list[tuple[float, float]]:
    """A Catmull-Rom curve, which passes through every point."""
    ends, line = [points[0], *points, points[-1]], [tuple(map(float, points[0]))]
    for a, b, c, d in zip(ends, ends[1:], ends[2:], ends[3:]):
        for step in range(1, 9):
            t = step / 8
            line.append(tuple((2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t**2 + (3 * q - p - 3 * r + s) * t**3) / 2 for p, q, r, s in zip(a, b, c, d)))
    return line
