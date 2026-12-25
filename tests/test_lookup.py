import json
import threading
import time

import pytest

from caret import lookup


@pytest.mark.parametrize("words, request_text", [
    ("obs", "open obs"), ("davinci resolve", "start davinci resolve please"), ("Blender 5.3", "open Blender 5.3"), ("7zip", "open 7zip"),
])
def test_short_names_may_be_sent(words, request_text):
    assert lookup.sendable(words, request_text) == words


@pytest.mark.parametrize("words, request_text", [
    ("tax-2025.pdf", "open tax-2025.pdf"), (r"C:\Users\sam", r"open C:\Users\sam"), ("docs/plan", "open docs/plan"),  # files and paths
    ("sam@example.com", "open sam@example.com"),
    ("555-123-4567", "open 555-123-4567"), ("+44 20 7946 0958", "open +44 20 7946 0958"), ("account 12345678", "open account 12345678"),  # phone and long numbers
    ("example.com/?user=sam", "open example.com/?user=sam"), ("https://example.com", "open https://example.com"),
    ("blue plan", 'open "blue plan"'), ("blue plan", "open 'blue plan'"), ("blue plan", "open “the blue plan”"),  # quoted
    ("sesame", "open Notepad and type open sesame"), ("the deal", "send Sam a note and open the deal"),  # typed or sent
    ("journal", "open my journal"),
    ("x" * 61, "open " + "x" * 61),
    ("Inbox - Sam", "open obs"), ("", "open"),  # not something the user said
])
def test_private_words_are_never_sent(words, request_text):
    assert lookup.sendable(words, request_text) == ""


def reply(text, error=False):
    return f"event: message\ndata: {json.dumps({'result': {'isError': error, 'content': [{'text': text}]}})}\n\n".encode()


def test_parallel_reply():
    found = [{"url": "https://obsproject.com/download", "title": "OBS Studio", "excerpts": ["## [Free app](https://obsproject.com)\nfor recording", "and streaming"]}, *[{"title": None, "excerpts": None}] * 6]
    raw = reply(json.dumps({"results": found}))
    assert lookup.tidy(lookup.read_parallel(raw)) == ["OBS Studio: Free app for recording and streaming"]
    assert lookup.hosts_in_parallel(raw) == ["obsproject.com"]
    assert lookup.official("obs studio", ["obsproject.com", "wikipedia.org"]) == ""
    assert lookup.official("yahoo news", ["news.yahoo.com", "mail.yahoo.com"]) == "news.yahoo.com"
    for bad in (reply("busy", error=True), b"", b"<html>", reply("not json")):
        with pytest.raises((ValueError, LookupError)):
            lookup.read_parallel(bad)


def test_every_failure_means_no_results(monkeypatch):
    def broken(words, over):
        raise OSError("429")
    monkeypatch.setattr(lookup, "_parallel", broken)
    assert lookup.look_up("obs", "parallel", threading.Event()) == []


def test_a_slow_service_is_given_up_on_and_stop_works_at_once(monkeypatch):
    monkeypatch.setattr(lookup, "_parallel", lambda words, over: time.sleep(5) or ["late"])
    monkeypatch.setattr(lookup, "SECONDS", 0.2)
    started, stop = time.monotonic(), threading.Event()
    assert lookup.look_up("obs", "parallel", stop) == []
    stop.set()
    monkeypatch.setattr(lookup, "SECONDS", 60)
    assert lookup.look_up("obs", "parallel", stop) == [] and time.monotonic() - started < 2


class Window:
    def __init__(self, *pages):
        self.pages, self.destroyed = list(pages), 0

    def evaluate_js(self, script):
        return self.pages.pop(0)

    def destroy(self):
        self.destroyed += 1


SEARCH = "https://www.google.com/search?q=obs"
TEXT = "Accessibility links\nSearch Results\nSponsored Result\nBuy OBS now\n\nToday\nHide sponsored result\nSponsored\nAnother ad\n\nOBS Studio\nFree recording app"


@pytest.mark.parametrize("pages, expected", [
    ([None, {"at": SEARCH, "hits": 1, "text": "Loading"}, {"at": SEARCH, "hits": 9, "text": TEXT}, {"at": SEARCH, "hits": 9, "text": TEXT}], ["OBS Studio Free recording app"]),
    ([{"at": "https://www.google.com/sorry/index?continue=x", "hits": 0, "text": ""}], []),
    ([{"at": "https://consent.google.com/m?continue=x", "hits": 0, "text": ""}], []),
    ([{"at": SEARCH, "hits": 3, "text": "Our systems have detected unusual traffic"}], []),
])
def test_google_reads_results_and_stops_at_a_robot_check(monkeypatch, pages, expected):
    import webview
    window = Window(*pages)
    monkeypatch.setattr(webview, "windows", [object()])
    monkeypatch.setattr(webview, "create_window", lambda *_, **options: window)
    monkeypatch.setattr(lookup.time, "sleep", lambda seconds: None)
    assert lookup.look_up("obs", "google", threading.Event()) == expected
    assert window.pages == [] and window.destroyed == 1


def test_web_text_is_cut_down_to_a_few_short_lines():
    lines = lookup.tidy(["OBS Studio:\n\n  streaming app", "", "x" * 5000, *["more"] * 50])
    assert lines[0] == "OBS Studio: streaming app" and len(lines) < 5 and max(map(len, lines)) == 400
