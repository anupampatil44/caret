import json
import threading

import pytest

from caret import agent, drawing, hands
from caret.agent import Task, recipe
from caret.runtime import ModelError
from caret.screen import Control, Window

PAINT = Window(1, "Untitled - Paint", "mspaint.exe", 10)
AREA = (100, 200, 700, 600)


def shape(kind, *numbers):
    return {"part": "x", "kind": kind, "numbers": list(numbers)}


def points(lines):
    return [point for line in lines for point in line]


@pytest.mark.parametrize("step, subject", [("draw a duck", "a duck"), ("draw a duck :)", "a duck"), ("sketch me a cat in Paint", "a cat"), ("draw", None), ("paint a wall", None)])
def test_drawing_steps(step, subject):
    assert recipe(step) == (("draw", subject) if subject else None)


def test_common_pictures_need_no_model():
    assert drawing.known("a cute duck") and drawing.known("the sun") and drawing.known("kitten")
    assert drawing.known("a duck in a hat") is None and drawing.known("my boss") is None


@pytest.mark.parametrize("name", drawing.KNOWN)
def test_every_known_picture_is_valid_and_stays_inside(name):
    shapes = drawing.known(name)
    assert all(drawing._fits(item) for item in shapes)
    assert all(100 <= x < 700 and 200 <= y < 600 for x, y in points(drawing.strokes(shapes, AREA)))


def test_shapes_past_the_edge_are_scaled_to_fit():
    lines = drawing.strokes([shape("ellipse", 95, 5, 60, 60), shape("curve", 0, 100, 100, 100, 0, 90)], AREA)
    assert all(100 <= x < 700 and 200 <= y < 600 for x, y in points(lines))


@pytest.mark.parametrize("bad", [shape("line", 0, 0, 5000, 5), shape("line", 1, 2, 3), shape("polygon", 1, 2, 3, 4), shape("ellipse", 50, 50, 0, 9), shape("rays", 50, 50, 5, 9, 99), shape("text", 1, 2, 3, 4), shape("line", 1, 2, 3, True)])
def test_shapes_that_make_no_sense_are_dropped(bad):
    def model(*shapes):
        return type("Writer", (), {"write": lambda *_, **__: json.dumps({"shapes": list(shapes)})})()
    good = shape("line", 0, 0, 50, 50)
    assert drawing.plan(model(good, good, bad), "x") == [good, good]
    with pytest.raises(ModelError):
        drawing.plan(model(good, bad), "x")


class Mouse:
    """A pretend mouse. `during` runs at every move."""

    def __init__(self, monkeypatch, during=lambda count: None):
        self.at, self.down, self.moves, self.front = (0, 0), False, 0, True
        monkeypatch.setattr(hands, "focus", lambda window: None)
        monkeypatch.setattr(hands, "uncovered", lambda window, lines: True)
        monkeypatch.setattr(hands, "_is_front", lambda window: self.front)
        monkeypatch.setattr(hands.time, "sleep", lambda seconds: None)
        self.during = during
        monkeypatch.setattr(hands, "user32", self)

    GetSystemMetrics = staticmethod({23: 0, 76: -1920, 77: 0, 78: 4480, 79: 1440}.get)  # a second screen on the left

    def GetCursorPos(self, pointer):
        pointer._obj.x, pointer._obj.y = self.at

    def mouse_event(self, what, x, y, *_):
        self.down = {2: True, 4: False}.get(what, self.down)
        if what & 1:
            self.at = x * 4480 // 65536 - 1920, y * 1440 // 65536
            self.moves += self.down
            self.during(self.moves)


LINES = [[(0, 0), (300, 0)], [(0, 50), (300, 50)]]


def test_the_button_is_released_after_every_line(monkeypatch):
    mouse = Mouse(monkeypatch)
    hands.draw(PAINT, LINES, lambda: None)
    assert mouse.at == (300, 50) and not mouse.down and mouse.moves == 100


def test_stop_ends_the_drawing_and_lets_go(monkeypatch):
    stop = threading.Event()
    mouse = Mouse(monkeypatch, lambda count: count == 5 and stop.set())
    task = Task("draw a duck", PAINT, None, None, None, None, None, stop)
    with pytest.raises(agent.Stopped):
        hands.draw(PAINT, LINES, task._check)
    assert not mouse.down and mouse.moves == 5


def test_another_window_ends_the_drawing(monkeypatch):
    mouse = Mouse(monkeypatch, lambda count: count == 5 and setattr(mouse, "front", False))
    with pytest.raises(hands.HandsError, match="Another window"):
        hands.draw(PAINT, LINES, lambda: None)
    assert not mouse.down and mouse.moves == 5


def test_the_user_can_take_the_mouse_back(monkeypatch):
    mouse = Mouse(monkeypatch, lambda count: count == 5 and setattr(mouse, "at", (900, 900)))
    with pytest.raises(hands.HandsError, match="moved the mouse"):
        hands.draw(PAINT, LINES, lambda: None)
    assert not mouse.down


@pytest.fixture
def paint(monkeypatch):
    """Paint with an empty picture. `drawn` holds what was drawn."""
    drawn = []
    monkeypatch.setattr(Window, "exists", True)
    monkeypatch.setattr(agent.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: [Control("Button", "Pencil", id="PencilTool")])
    monkeypatch.setattr(agent.screen, "canvas", lambda window: AREA)
    monkeypatch.setattr(agent.screen, "one_colour", lambda area: not drawn)
    monkeypatch.setattr(agent.hands, "focus", lambda window: None)
    monkeypatch.setattr(agent.hands, "click", lambda window, control: None)
    monkeypatch.setattr(agent.hands, "uncovered", lambda window, lines: True)
    monkeypatch.setattr(agent.hands, "draw", lambda window, lines, check: drawn.append(lines))
    return drawn


def ask_for(request, **options):
    return Task(request, PAINT, None, lambda *_: None, lambda question: "no", lambda app: "allow", lambda *_: None, threading.Event(), **options).run()


def test_drawing_a_duck(paint):
    result = ask_for("draw a duck")
    assert (result.status, result.message, len(paint)) == ("done", "Drew a duck.", 1)
    assert all(100 <= x < 700 and 200 <= y < 600 for x, y in points(paint[0]))


@pytest.mark.parametrize("fails", [False, True])
def test_the_pencil_is_thicker_only_while_drawing(paint, monkeypatch, fails):
    sizes = [0.0]
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: [Control("Button", "Pencil", id="PencilTool"), Control("Slider", "Size"), Control("Slider", "Opacity")])
    monkeypatch.setattr(agent.hands, "slide", lambda control, value: control.name == "Size" and (sizes.append(value), sizes[-2])[1])

    def draw(window, lines, check):
        assert sizes == [0.0, 4]
        if fails:
            raise hands.HandsError("You moved the mouse, so Caret stopped drawing.")
        paint.append(lines)
    monkeypatch.setattr(agent.hands, "draw", draw)
    assert ask_for("draw a duck").status == ("failed" if fails else "done") and sizes == [0.0, 4, 0.0]


def test_never_over_existing_work(paint, monkeypatch):
    monkeypatch.setattr(agent.screen, "one_colour", lambda area: False)
    assert "empty picture" in ask_for("draw a duck").message
    monkeypatch.setattr(agent.screen, "one_colour", lambda area: True)
    monkeypatch.setattr(agent.screen, "read_controls", lambda window: [Control("Button", "Undo")])
    assert "don't draw over your work" in ask_for("draw a duck").message and paint == []


def test_nothing_on_the_page_is_not_called_done(paint, monkeypatch):
    monkeypatch.setattr(agent.screen, "one_colour", lambda area: True)
    assert ask_for("draw a duck").status == "failed"


def test_a_missing_line_is_not_called_done(paint, monkeypatch):
    """Paint once showed only a cat's whiskers, and Caret said it drew a cat."""
    def one_colour(area):
        return not paint or (area[2] - area[0] < 20 and area[0] < 300)  # nothing arrived on the left
    monkeypatch.setattr(agent.screen, "one_colour", one_colour)
    result = ask_for("draw a cat")
    assert result.status == "failed" and "missed part" in result.message


def test_a_duck_needs_no_model_at_all(paint, monkeypatch):
    """The request that failed: it took 52 s of thinking before Paint even opened."""
    monkeypatch.setattr(agent.actions, "plan", lambda step, part=False: agent.actions.Plan("Open Paint", lambda: None, opens="Paint") if step.casefold() == "open paint" else None)
    for request, steps in {"open paint and draw a duck :)": ["open paint", "draw a duck :)"], "draw a duck": ["open Paint", "draw a duck"]}.items():
        task = Task(request, None, None, None, None, None, None, threading.Event())  # no models to ask
        assert task._steps() == steps


def test_a_new_paint_window_is_used_and_not_an_old_one(paint, monkeypatch):
    old, new, shown = Window(5, "Holiday - Paint", "mspaint.exe", 9), Window(6, "Untitled - Paint", "mspaint.exe", 11), []
    monkeypatch.setattr(agent.screen, "list_windows", lambda: shown.append(1) or [old, *([new] if len(shown) > 3 else [])])
    monkeypatch.setattr(agent.screen, "front_window", lambda: None)
    task = Task("x", None, None, None, None, lambda *_: "allow", None, threading.Event())
    assert task._wait_for("Paint", {5}) == new
