from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

from harness.actions import Action, parse_action, parse_json_object
from harness.errors import ParseError, ProviderError
from harness.guard import guard
from harness.observe import Observation
from harness.prompt import ACTION_SYSTEM, DIAG_SYSTEM, action_prompt, diagnose_prompt


class Desktop(Protocol):
    def capture(self) -> Observation: ...

    def perform(self, action: Action, observation: Observation) -> str: ...


class Provider(Protocol):
    model: str

    def complete(self, system: str, user: str) -> str: ...


@dataclass
class StepRecord:
    action: Action
    result: str
    executed: bool


@dataclass
class RunResult:
    steps: list[StepRecord] = field(default_factory=list)
    status: str = ""
    message: str = ""


@dataclass
class Diagnosis:
    summary: str
    request_fit: str
    action: Action
    notes: str
    guard_reason: str
    elapsed: float
    raw: str


def probe_model(provider: Provider) -> float:
    started = time.perf_counter()
    raw = provider.complete(
        'Reply with a JSON object {"ok": true} and nothing else.',
        "ping",
    )
    data = parse_json_object(raw)
    ok = data.get("ok")
    if ok is not True and str(ok).lower() != "true":
        raise ProviderError("model probe did not return ok")
    return time.perf_counter() - started


def diagnose(
    provider: Provider,
    observation: Observation,
    request: str,
    others: list[str] | None = None,
) -> Diagnosis:
    started = time.perf_counter()
    raw = provider.complete(DIAG_SYSTEM, diagnose_prompt(request, observation, others))
    elapsed = time.perf_counter() - started
    data = parse_json_object(raw)
    proposed = data.get("proposed_action")
    try:
        if isinstance(proposed, str):
            action = parse_action(proposed)
        else:
            action = parse_action(proposed or {"action": "noop", "message": ""})
        verdict = guard(action, observation)
        reason = "" if verdict.ok else verdict.reason
    except ParseError as exc:
        action = Action("noop", message=str(exc))
        reason = str(exc)
    return Diagnosis(
        summary=str(data.get("summary") or "").strip(),
        request_fit=str(data.get("request_fit") or "").strip(),
        action=action,
        notes=str(data.get("notes") or "").strip(),
        guard_reason=reason,
        elapsed=elapsed,
        raw=raw,
    )


def run_task(
    request: str,
    desktop: Desktop,
    provider: Provider,
    *,
    execute: bool,
    max_steps: int = 6,
    others_provider: Callable[[], list[str]] | None = None,
) -> RunResult:
    history: list[str] = []
    steps: list[StepRecord] = []
    limit = min(max(max_steps, 1), 12)
    for _ in range(limit):
        observation = desktop.capture()
        others = others_provider() if others_provider else []
        raw = provider.complete(ACTION_SYSTEM, action_prompt(request, observation, history, others))
        try:
            action = parse_action(raw)
        except ParseError as exc:
            return RunResult(steps, "refused", str(exc))
        verdict = guard(action, observation)
        if not verdict.ok:
            return RunResult(steps, "refused", verdict.reason)
        if action.name in {"done", "fail", "noop"}:
            steps.append(StepRecord(action, action.message or "", False))
            return RunResult(steps, action.name, action.message or "")
        if not execute:
            steps.append(StepRecord(action, "planned", False))
            return RunResult(
                steps,
                "planned",
                "Nothing was typed or clicked. Re-run with --execute to perform it.",
            )
        try:
            result = desktop.perform(action, observation)
        except Exception as exc:
            from harness.errors import HarnessError

            if isinstance(exc, HarnessError):
                steps.append(StepRecord(action, str(exc), False))
                return RunResult(steps, "error", str(exc))
            raise
        steps.append(StepRecord(action, result, True))
        history.append(f"{action.line()} -> {result.replace(chr(10), ' ')}")
    return RunResult(steps, "max_steps", f"stopped after {limit} steps")
