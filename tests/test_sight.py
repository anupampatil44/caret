"""Caret looks at the window, in every app it may use, for what names can't tell."""

import json

import pytest
from test_agent import WINDOW, Brain, desk, pc, run  # noqa: F401  (fixtures)

from caret import agent, planner, runtime, sight
from caret.agent import counted
from caret.screen import Control, Window

PAGE = Control("Document", "Shop", rect=(0, 100, 1000, 900))
CONTROLS = [Control("Button", "Back", rect=(0, 0, 40, 40)), PAGE, Control("Button", "Reply", rect=(10, 110, 90, 150)), Control("Button", "Archive", rect=(110, 110, 190, 150)), Control("Button", "", rect=(210, 110, 250, 150))]


class Eyes(Brain):
    """A language model that can look, and answers with the number of the control called `sees`."""

    eyes = "file"
    fits = True

    def __init__(self, sees="", **options):
        super().__init__(**options)
        self.sees, self.pictures = sees, []

    def write(self, *args, **options):
        if not args:
            return self
        if options.get("picture"):
            self.pictures.append(options["picture"])
        messages, shape = args[0], args[1]
        if "number" in shape["properties"]:
            number = next((int(line.split(":")[0]) for line in messages[-1]["content"].splitlines() if line[:1].isdigit() and self.sees and self.sees in line), 0)
            return json.dumps({"number": number})
        if "fits" in shape["properties"]:
            return json.dumps({"fits": self.fits})
        return json.dumps({"icon": "gear"} if "icon" in shape["properties"] else self.reply)


@pytest.fixture(autouse=True)
def photo(desk, monkeypatch):  # noqa: F811
    taken = []
    monkeypatch.setattr(agent.screen, "photo", lambda window, widest=1280, marks=None, part=None: taken.append((window, marks)) or b"png")
    monkeypatch.setattr(agent.screen, "read_controls", lambda window, unnamed=False: [control for control in CONTROLS if unnamed or control.name])
    return taken


def test_what_something_looks_like_is_found_in_any_app(desk, photo):  # noqa: F811
    result, asked = run("click the blue button", Eyes("Archive"), window=WINDOW)
    assert result.status == "done" and desk[0] == "Archive" and asked == [] and photo[0][0] == WINDOW


def test_an_icon_without_a_name_can_be_used(desk):  # noqa: F811
    result, asked = run("click the gear icon", Eyes("without a name"), window=WINDOW)
    assert result.status == "done" and desk[0] == "" and asked == []


def test_a_trash_icon_without_a_name_is_asked_about(desk):  # noqa: F811
    result, asked = run("click the trash icon", Eyes("without a name"), ["no"], window=WINDOW)
    assert "trash icon" in asked[0] and result.status == "stopped" and desk == []


def test_when_it_sees_nothing_like_it_it_asks_instead_of_guessing(desk):  # noqa: F811
    result, asked = run("click the yellow icon", Eyes("", pick="Archive"), ["no"], window=WINDOW)
    assert result.status == "stopped" and len(asked) == 1 and desk == []


def test_an_icon_without_a_name_gets_a_second_look(desk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(Eyes, "fits", False)
    result, asked = run("click the airplane icon", Eyes("without a name"), ["no"], window=WINDOW)
    assert result.status == "stopped" and len(asked) == 1 and desk == []


def test_an_icon_is_found_without_the_word_icon(desk):  # noqa: F811
    result, asked = run("click the gear", Eyes("Archive", pick="Archive"), window=WINDOW)
    assert result.status == "done" and desk == [""] and asked == []


def test_a_click_is_one_click(desk):  # noqa: F811
    class Restless(Eyes):
        def yes(self, state, question):
            return 0.0  # never says it's finished
    assert run("click the blue button", Restless("Archive"), window=WINDOW)[0].status == "done" and desk == ["Archive"]


def test_no_picture_of_an_app_that_is_off_limits(desk, photo):  # noqa: F811
    for window, options in ((Window(1, "Vault", "1Password.exe", 1), {}), (WINDOW, {"permission": "never"})):
        assert run("click the blue button", Eyes("Archive"), window=window, **options)[0].status == "failed"
    assert photo == [] and desk == []


def test_exact_names_and_counting_need_no_picture(desk, photo):  # noqa: F811
    assert run("click Reply", Eyes("Archive"), window=WINDOW)[0].status == "done" and desk == ["Reply"] and photo == []


def test_in_a_browser_only_the_page_gets_numbers():
    chrome = Window(1, "Shop - Google Chrome", "chrome.exe", 1)
    shown = sight.marked([*CONTROLS, Control("Button", "Hidden", rect=(10, 110, 10, 110))], sight.page(chrome, CONTROLS))
    assert [control.name for control in shown.values()] == ["Reply", "Archive", ""] and list(shown) == [1, 2, 3]
    assert sight.page(WINDOW, CONTROLS) is None and len(sight.marked(CONTROLS)) == 4


def test_an_icon_is_only_looked_at_once(monkeypatch):
    asked = []
    model = type("Model", (), {"write": lambda _, messages, shape, most=500, picture=b"", think=False, **options: asked.append(picture) or '{"icon": "gear"}'})()
    monkeypatch.setattr(sight, "_icons", {})
    assert [sight.icon(model, WINDOW, CONTROLS[-1]) for _ in range(2)] == ["gear", "gear"] and len(asked) == 1


@pytest.mark.parametrize("request_text", ["open the video with the car", "play the one about rockets", "click the print button"])
def test_what_is_on_the_page_is_not_mistaken_for_an_app_or_a_setting(desk, monkeypatch, request_text):  # noqa: F811
    monkeypatch.setattr(agent.actions, "plan_with_model", lambda *_: pytest.fail("asked about Windows settings"))
    result, asked = run(request_text, Eyes("Archive", pick="Archive", steps=["open Videos"]), window=WINDOW)
    assert result.status == "done" and desk[0] == "Archive" and asked == []


def test_an_icon_is_matched_by_what_it_shows():
    assert sight._names("click the print button", "printer") and sight._names("click the trash icon", "basket") and sight._names("press the settings icon", "gear")
    assert not sight._names("click the yellow button", "folder") and not sight._names("click the print button", "magnifying glass")


def test_an_answer_uses_the_picture_too():
    class Looking:
        def write(self, messages, shape, most=500, picture=b"", think=False, **options):
            assert picture == b"png" and "The picture shows the same window" in messages[-1]["content"]
            return json.dumps({"answer": "A red car."})
    assert planner.answer(Looking(), "what am i looking at", "Photos", [], b"png") == "A red car."


def test_short_titles_in_a_grid_are_counted():
    grid = [Control("Document", "Tube", rect=(0, 0, 1800, 1000)), Control("Hyperlink", "Home", rect=(0, 0, 70, 60)),
            *(Control("Hyperlink", name, rect=(100 + 300 * place, 200, 380 + 300 * place, 400)) for place, name in enumerate(["Riff", "Cat naps", "Fast car"]))]
    assert [grid[counted(f"open the {place} video", grid)].name for place in ("first", "second", "third")] == ["Riff", "Cat naps", "Fast car"]


@pytest.mark.parametrize("total, free, on_card", [(8188, 8000, True), (6144, 6000, False), (8188, 3000, False)])
def test_looking_uses_the_card_only_when_there_is_room(monkeypatch, total, free, on_card):
    monkeypatch.setattr(runtime, "_cards", lambda: [("CUDA0", "NVIDIA", total, free)])
    assert runtime._room_to_look("CUDA0", 3_000_000_000) is on_card
