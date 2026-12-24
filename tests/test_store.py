import json

import pytest

from caret import runtime, store
from caret.runtime import PROCESSOR, LocalModel, ModelError


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(store, "HISTORY", tmp_path / "history.jsonl")


def test_settings_survive_damage():
    assert store.settings() == store.DEFAULTS
    store.save("theme", "dark")
    assert store.settings()["theme"] == "dark"
    store.SETTINGS.write_text('{"theme": 5, "gpu": false, "extra": 1}')
    assert store.settings() == {**store.DEFAULTS, "gpu": False}
    store.SETTINGS.write_text("not json")
    assert store.settings() == store.DEFAULTS
    with pytest.raises(ValueError):
        store.save("extra", 1)


def test_new_apps_are_asked_about():
    assert store.permission("Notepad") == "ask"
    store.set_permission("Notepad", "never")
    assert store.permission("Notepad") == "never"


def test_edited_history_shows(tmp_path):
    for task in ("one", "two", "three"):
        store.add_run({"task": task})
    assert store.unchanged(store.history())
    first, second = store.export(tmp_path), store.export(tmp_path)
    assert first != second and json.loads(first.read_text(encoding="utf-8"))["unchanged"] is True
    lines = store.HISTORY.read_text().splitlines()
    store.HISTORY.write_text("\n".join([lines[0], lines[2]]))
    assert not store.unchanged(store.history())
    store.delete_history()
    assert store.history() == []


LISTING = """Available devices:
  Vulkan0: Intel(R) RaptorLake-S Mobile Graphics Controller (8034 MiB, 7376 MiB free)
  Vulkan1: NVIDIA GeForce RTX 4060 Laptop GPU (7956 MiB, 7188 MiB free)
"""


@pytest.mark.parametrize("listing, size, expected", [
    (LISTING, 2_700_000_000, ("Vulkan1", "NVIDIA GeForce RTX 4060 Laptop GPU")),
    (LISTING, 8_000_000_000, None),  # doesn't fit
    (LISTING.replace("7188", "900"), 2_700_000_000, None),  # another app is using the card
    (LISTING.splitlines()[1], 1, None),  # built-in graphics only
    ("Available devices:\n", 1, None),
])
def test_graphics_card_is_used_only_when_it_helps(monkeypatch, listing, size, expected):
    monkeypatch.setattr(runtime.subprocess, "run", lambda *a, **k: type("Done", (), {"stdout": listing}))
    assert runtime.find_gpu(size) == expected


@pytest.fixture
def card(tmp_path, monkeypatch):
    """A model on a graphics card. The card's behaviour is up to the test."""
    file = tmp_path / "m.gguf"
    file.write_bytes(b"x")
    monkeypatch.setattr(runtime, "SERVER", file)
    monkeypatch.setattr(runtime, "find_gpu", lambda size: ("Vulkan1", "Card"))
    return LocalModel(file)


def test_a_card_that_fails_to_start_falls_back_to_the_processor(card, monkeypatch):
    tried = []

    def launch(gpu, timeout):
        tried.append(gpu)
        card.runs_on = gpu[1] if gpu else PROCESSOR
        if gpu:
            raise ModelError("card failed")
    monkeypatch.setattr(card, "_launch", launch)
    card.start()
    assert tried == [("Vulkan1", "Card"), None]


def test_a_card_that_fails_mid_task_repeats_the_question_on_the_processor(card, monkeypatch):
    class Process:
        ended = None

        def poll(self):
            return self.ended

    def launch(gpu, timeout):
        card.runs_on, card._process = gpu[1] if gpu else PROCESSOR, Process()

    def urlopen(request, timeout):
        if card.runs_on != PROCESSOR:
            card._process.ended = 1
            raise ConnectionResetError
        return __import__("io").BytesIO(b'{"ok": true}')
    monkeypatch.setattr(card, "_launch", launch)
    monkeypatch.setattr(runtime.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(card, "_url", "http://127.0.0.1:1")
    assert card._post("/x", {}) == {"ok": True}
    assert card.runs_on == PROCESSOR
