from caret import store
from caret.app import SPARE_KEYS, Api, Hotkeys


def test_shortcuts_leave_everyday_keys_to_other_apps():
    assert Hotkeys.parse("alt+shift+space") == (5, 0x20)
    assert Hotkeys.parse("ctrl+alt+k") == (3, ord("K"))
    assert Hotkeys.parse("ctrl+space") == (2, 0x20)
    assert Hotkeys.parse("f13") == (0, 0x7C)
    for refused in ("f5", "shift+a", "shift+f5", "win+r", "", "space", "ctrl+c", "ctrl+f4", "alt+tab", "alt+f4", "ctrl+shift+escape"):
        assert Hotkeys.parse(refused) is None


def test_every_default_and_spare_shortcut_is_valid():
    for name, spare in SPARE_KEYS.items():
        assert store.DEFAULTS[name] == spare[0]
        assert all(Hotkeys.parse(keys) for keys in spare)


def test_forget_clears_everything_remembered_and_nothing_else(monkeypatch):
    for key, value in {"defaults": {"browser": "Firefox"}, "names": {"journal": "Paint"}, "declined": [["browser", "Microsoft Edge"]], "theme": "dark"}.items():
        store.save(key, value)
    api = Api()
    monkeypatch.setattr(api, "_push", lambda **changes: None)
    api.forget()
    assert store.settings() == {**store.DEFAULTS, "theme": "dark"}
