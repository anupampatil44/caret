import pytest

from harness.actions import parse_action
from harness.agent import run_task
from harness.config import load_settings
from harness.errors import ConfigError, ProviderError
from harness.observe import Element, Observation


class Scripted:
    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.model = "scripted"
        self.prompts = []

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(user)
        if not self.replies:
            raise ProviderError("no scripted reply left")
        return self.replies.pop(0)


class FakeDesktop:
    def __init__(self, observation: Observation):
        self.observation = observation
        self.performed = []

    def capture(self):
        return self.observation

    def perform(self, action, observation):
        self.performed.append(action)
        return "invoked"


def desktop() -> FakeDesktop:
    observation = Observation(
        "Demo",
        "demo.exe",
        1,
        [
            Element(1, "Window", "Demo"),
            Element(2, "Button", "Save", enabled=True),
        ],
    )
    return FakeDesktop(observation)


def test_plan_does_not_perform():
    desk = desktop()
    provider = Scripted(['{"action":"click","id":2}'])
    result = run_task("save", desk, provider, execute=False)
    assert result.status == "planned"
    assert desk.performed == []
    assert "Notepad" not in provider.prompts[0]


def test_execute_then_done():
    desk = desktop()
    provider = Scripted(['{"action":"click","id":2}', '{"action":"done","message":"saved"}'])
    result = run_task("save", desk, provider, execute=True)
    assert result.status == "done"
    assert [step.action.name for step in result.steps] == ["click", "done"]
    assert len(desk.performed) == 1


def test_missing_element_does_not_perform():
    desk = desktop()
    provider = Scripted(['{"action":"click","id":9}'])
    result = run_task("save", desk, provider, execute=True)
    assert result.status == "refused"
    assert desk.performed == []


def test_max_steps():
    desk = desktop()
    provider = Scripted(['{"action":"click","id":2}'] * 5)
    result = run_task("save", desk, provider, execute=True, max_steps=2)
    assert result.status == "max_steps"
    assert len(result.steps) == 2


def test_settings_use_explicit_provider(monkeypatch):
    monkeypatch.setattr("harness.config.load_dotenv_files", lambda: None)
    monkeypatch.setenv("CU_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("CU_MODEL", "gpt-test")
    settings = load_settings()
    assert settings.provider == "openai"
    assert settings.model == "gpt-test"
    assert settings.api_key == "sk-test"


def test_compatible_provider_requires_a_base_url(monkeypatch):
    monkeypatch.setattr("harness.config.load_dotenv_files", lambda: None)
    monkeypatch.delenv("CU_BASE_URL", raising=False)
    monkeypatch.setenv("CU_API_KEY", "test-key")
    monkeypatch.setenv("CU_MODEL", "local")
    with pytest.raises(ConfigError):
        load_settings(provider="openai-compatible")


def test_scripted_action_parses():
    assert parse_action('{"action":"press","keys":"ctrl+a"}').keys == "ctrl+a"
