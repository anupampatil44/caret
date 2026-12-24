from caret import store
from caret.app import SPARE_KEYS, Hotkeys


def test_shortcuts_need_ctrl_or_alt_and_a_known_key():
    assert Hotkeys.parse("alt+shift+space") == (5, 0x20)
    assert Hotkeys.parse("ctrl+alt+k") == (3, ord("K"))
    assert Hotkeys.parse("f5") is None
    assert Hotkeys.parse("shift+a") is None
    assert Hotkeys.parse("win+r") is None
    assert Hotkeys.parse("") is None


def test_every_default_and_spare_shortcut_is_valid():
    for name, spare in SPARE_KEYS.items():
        assert store.DEFAULTS[name] == spare[0]
        assert all(Hotkeys.parse(keys) for keys in spare)
