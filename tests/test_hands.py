from caret import hands
from caret.screen import Window

WINDOW = Window(10, "Inbox - Chrome", "chrome.exe", 4)


def test_focus_gives_the_page_the_keyboard_when_the_window_is_already_in_front(monkeypatch):
    given = []
    monkeypatch.setattr(Window, "exists", True)
    monkeypatch.setattr(hands.user32, "IsIconic", lambda handle: 0)
    monkeypatch.setattr(hands, "_is_front", lambda window: True)
    monkeypatch.setattr(hands, "_has_keys", lambda window: False)
    monkeypatch.setattr(hands, "_focus_page", given.append)
    hands.focus(WINDOW)
    assert given == [WINDOW]


def test_focus_leaves_the_keyboard_where_it_is_when_the_page_already_has_it(monkeypatch):
    given = []
    monkeypatch.setattr(Window, "exists", True)
    monkeypatch.setattr(hands.user32, "IsIconic", lambda handle: 0)
    monkeypatch.setattr(hands, "_is_front", lambda window: True)
    monkeypatch.setattr(hands, "_has_keys", lambda window: True)
    monkeypatch.setattr(hands, "_focus_page", given.append)
    hands.focus(WINDOW)
    assert given == []


def test_focus_brings_a_background_window_forward_then_gives_it_the_keys(monkeypatch):
    front, given, switched = {"now": False}, [], []
    monkeypatch.setattr(Window, "exists", True)
    monkeypatch.setattr(hands.user32, "IsIconic", lambda handle: 0)
    monkeypatch.setattr(hands.user32, "keybd_event", lambda *args: None)
    monkeypatch.setattr(hands, "_is_front", lambda window: front["now"])
    monkeypatch.setattr(hands, "_activate", lambda handle: (switched.append(handle), front.update(now=True)))
    monkeypatch.setattr(hands, "_has_keys", lambda window: False)
    monkeypatch.setattr(hands, "_focus_page", given.append)
    hands.focus(WINDOW)
    assert switched == [WINDOW.handle] and given == [WINDOW]


def test_scroll_keys_focus_the_page_before_they_are_sent(monkeypatch):
    sent, pages = [], []
    monkeypatch.setattr(hands, "focus", lambda window: None)
    monkeypatch.setattr(hands, "_focus_page", pages.append)
    monkeypatch.setattr(hands.auto, "SendKeys", lambda keys, waitTime=0: sent.append(keys))
    hands.press(WINDOW, "page down")
    hands.press(WINDOW, "enter")
    assert pages == [WINDOW] and sent == ["{PageDown}", "{Enter}"]
