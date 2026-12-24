import uuid

import pytest

from caret import account, apps, store


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    """No test reads or changes the real settings, history or Windows defaults of this PC."""
    monkeypatch.setattr(store, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(store, "HISTORY", tmp_path / "history.jsonl")
    monkeypatch.setattr(apps, "windows_default", lambda kind: None)
    monkeypatch.setattr(account, "NAME", f"CaretTest/{uuid.uuid4().hex}")  # a throwaway entry in Credential Manager
    yield
    account.disconnect()
