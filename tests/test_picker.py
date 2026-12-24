from caret.picker import ASK, CLEAR, GROUP, NONE, choose, missing_file


class Fake:
    """A stand-in model. `pick` is the option it prefers."""

    def __init__(self, pick=None, clear=0.9, present=0.9):
        self.pick, self.clear, self.present, self.calls = pick, clear, present, 0

    def yes(self, state, question):
        self.calls += 1
        return self.clear if question == CLEAR else self.present

    def ask(self, state, question, options):
        self.calls += 1
        return [1.0 if option == self.pick else 0.0 for option in options]


def test_picks_the_control_the_model_prefers():
    choice = choose(Fake('Button "Save"'), "Save this", "Notepad", ['Button "Open"', 'Button "Save"'])
    assert (choice.kind, choice.index) == ("act", 1)


def test_vague_request_asks_before_choosing():
    model = Fake(clear=0.1)
    assert choose(model, "Delete the old one", "Files", ['Button "Delete"']).kind == "ask"
    assert model.calls == 1


def test_wrong_screen_is_reported():
    assert choose(Fake(present=0.1), "Play a song", "Calculator", ['Button "Seven"']).kind == "absent"
    assert choose(Fake(), "Play a song", "Calculator", []).kind == "absent"


def test_none_and_ask_stay_available_in_the_list():
    assert choose(Fake(NONE), "Save", "A", ['Button "B"']).kind == "absent"
    assert choose(Fake(ASK), "Save", "A", ['Button "B"']).kind == "ask"


def test_control_deep_in_a_long_list_is_still_found():
    controls = [f'ListItem "Row {number}"' for number in range(GROUP * 3)]
    choice = choose(Fake(controls[57]), "Choose one", "List", controls)
    assert (choice.kind, choice.index) == ("act", 57)


def test_named_file_must_be_on_screen():
    files = ['Button "Rename"', 'Edit "Search Downloads"', 'ListItem "budget-2025"']
    assert missing_file("Rename budget.xlsx to old.xlsx", "Downloads", files, [])
    assert not missing_file("Rename budget.xlsx to old.xlsx", "Downloads", [*files, 'ListItem "budget"'], [])
    assert not missing_file("Rename budget.xlsx to old.xlsx", "Downloads", files, ["Selected budget.xlsx"])
