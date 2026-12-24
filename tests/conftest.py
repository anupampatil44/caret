import pytest

from caret import apps, memory, store


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    """No test reads or changes the real settings, history, notes or Windows defaults of this PC."""
    monkeypatch.setattr(store, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(store, "HISTORY", tmp_path / "history.jsonl")
    monkeypatch.setattr(memory, "FILE", tmp_path / "memory.txt")
    monkeypatch.setattr(apps, "windows_default", lambda kind: None)
