from caret import lookup


def test_nothing_is_looked_up_until_there_is_a_source():
    assert lookup.SOURCE or lookup.look_up("obs") == []


def test_web_text_is_cut_down_to_a_few_short_lines():
    lines = lookup.tidy(["OBS Studio:\n\n  streaming app", "", "x" * 5000, *["more"] * 50])
    assert lines[0] == "OBS Studio: streaming app" and len(lines) < 6 and max(map(len, lines)) == 200
