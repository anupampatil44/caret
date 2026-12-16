from __future__ import annotations

import argparse
import json
import sys

from harness.actions import parse_action
from harness.agent import diagnose, probe_model, run_task
from harness.config import load_settings
from harness.errors import HarnessError, ParseError
from harness.execute import WindowsDesktop
from harness.guard import guard
from harness.observe import Target, capture, list_windows, other_window_lines
from harness.prompt import format_observation
from harness.providers import build_provider


def main(argv: list[str] | None = None) -> int:
    _stdio()
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except HarnessError as exc:
        print(exc, file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130


def command_windows(args) -> int:
    windows = list_windows()
    if args.json:
        print(json.dumps([_window_dict(item) for item in windows], indent=2))
        return 0
    print(f"{len(windows)} windows")
    for item in windows:
        process = item.process or "?"
        print(f"{process}\t{item.pid}\t{item.title}")
    return 0


def command_scan(args) -> int:
    windows = list_windows()
    limit = min(max(args.limit, 1), 30)
    chosen = windows[:limit]
    print(f"{len(windows)} windows, reading {len(chosen)}")
    for item in chosen:
        try:
            observation = capture(Target(pid=item.pid))
        except HarnessError as exc:
            print(f"{item.process or '?'}\t{item.title}\tunreadable ({exc})")
            continue
        print(f"{observation.process_name or '?'}\t{observation.window_title}\t{len(observation.elements)} controls")
    return 0


def command_tree(args) -> int:
    observation = capture(_target(args))
    print(format_observation(observation))
    return 0


def command_doctor(args) -> int:
    windows = list_windows()
    print(f"UI Automation: ok, {len(windows)} top-level windows")
    settings = load_settings(args.provider, args.model)
    print(f"Provider: {settings.provider}")
    print(f"Model: {settings.model}")
    print("Key: loaded")
    elapsed = probe_model(build_provider(settings))
    print(f"Model check: ok in {elapsed:.1f}s")
    return 0


def command_diagnose(args) -> int:
    settings = load_settings(args.provider, args.model)
    desktop = WindowsDesktop(_target(args))
    observation = desktop.capture()
    others = other_window_lines(observation.pid) if args.desktop else None
    result = diagnose(build_provider(settings), observation, args.request, others)
    if args.debug:
        print(result.raw)
        print()
    print(format_observation(observation))
    print()
    print(f"Provider: {settings.provider} {settings.model} in {result.elapsed:.1f}s")
    print(f"Summary: {result.summary or '(none)'}")
    if result.request_fit:
        print(f"Fit: {result.request_fit}")
    if result.notes:
        print(f"Notes: {result.notes}")
    print(f"Proposed: {result.action.line()}")
    if result.guard_reason:
        print(f"Guard: refused ({result.guard_reason})")
    else:
        print("Guard: ok")
    print("Not executed.")
    return 0


def command_run(args) -> int:
    settings = load_settings(args.provider, args.model)
    desktop = WindowsDesktop(_target(args))

    def others() -> list[str]:
        if not args.desktop:
            return []
        return other_window_lines(desktop.target.pid)

    result = run_task(
        args.request,
        desktop,
        build_provider(settings),
        execute=args.execute,
        max_steps=args.max_steps,
        others_provider=others if args.desktop else None,
    )
    print(f"Provider: {settings.provider} {settings.model}")
    if args.debug:
        print()
    for index, step in enumerate(result.steps, start=1):
        state = "executed" if step.executed else "not executed"
        print(f"step {index}: {step.action.line()} -> {step.result} ({state})")
    print(result.status)
    if result.message:
        print(result.message)
    if result.status in {"done", "fail", "noop", "planned"}:
        return 0
    return 2


def command_act(args) -> int:
    action = _action_from_args(args)
    desktop = WindowsDesktop(_target(args))
    observation = desktop.capture()
    verdict = guard(action, observation)
    if not verdict.ok:
        raise ParseError(verdict.reason)
    print(format_observation(observation))
    print()
    if not args.execute:
        print(f"Would {action.line()}")
        print("Not executed. Re-run with --execute.")
        return 0
    print(desktop.perform(action, observation))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cu",
        description="Diagnose and drive one Windows window from its accessibility tree and a chat API.",
    )
    target = argparse.ArgumentParser(add_help=False)
    target.add_argument("--window", help="Substring of the window title.")
    target.add_argument("--process", help="Process name, such as Notepad.exe.")
    target.add_argument("--pid", type=int, help="Process id of the target window.")
    model = argparse.ArgumentParser(add_help=False)
    model.add_argument("--provider", help="gemini, openai, anthropic, or openai-compatible.")
    model.add_argument("--model", help="Model id. Defaults to CU_MODEL or the provider default.")
    sub = parser.add_subparsers(dest="command", required=True)

    windows = sub.add_parser("windows", help="List top-level windows. Does not call a model.")
    windows.add_argument("--json", action="store_true")
    windows.set_defaults(func=command_windows)

    scan = sub.add_parser("scan", help="Count controls in the first windows. Does not call a model.")
    scan.add_argument("--limit", type=int, default=12)
    scan.set_defaults(func=command_scan)

    tree = sub.add_parser("tree", parents=[target], help="Print one window's numbered controls.")
    tree.set_defaults(func=command_tree)

    doctor = sub.add_parser("doctor", parents=[model], help="Check UI Automation and the API key.")
    doctor.set_defaults(func=command_doctor)

    diagnose = sub.add_parser(
        "diagnose",
        parents=[target, model],
        help="Ask the model about one window. Does not act.",
    )
    diagnose.add_argument("--request", default="", help="What you want to do in the window.")
    diagnose.add_argument(
        "--desktop",
        action="store_true",
        help="Also send other window titles so the model can name a window to switch to.",
    )
    diagnose.add_argument("--debug", action="store_true", help="Print the raw model response.")
    diagnose.set_defaults(func=command_diagnose)

    run = sub.add_parser(
        "run",
        parents=[target, model],
        help="Ask the model for the next actions. Add --execute to perform them.",
    )
    run.add_argument("--request", required=True)
    run.add_argument("--execute", action="store_true")
    run.add_argument("--max-steps", type=int, default=6)
    run.add_argument("--desktop", action="store_true")
    run.add_argument("--debug", action="store_true")
    run.set_defaults(func=command_run)

    act = sub.add_parser("act", parents=[target], help="Perform one action yourself, with no model.")
    act.add_argument("--json", dest="json_action", help="Action JSON, for example {\"action\":\"click\",\"id\":3}.")
    act.add_argument("--action", help="click, type, set_value, press, scroll, or focus_window.")
    act.add_argument("--id", type=int)
    act.add_argument("--text")
    act.add_argument("--keys")
    act.add_argument("--direction")
    act.add_argument("--amount", type=int)
    act.add_argument("--title")
    act.add_argument("--message")
    act.add_argument("--execute", action="store_true")
    act.set_defaults(func=command_act)
    return parser


def _target(args) -> Target:
    return Target(title=_blank(args.window), process=_blank(args.process), pid=args.pid)


def _action_from_args(args):
    if args.json_action and args.action:
        raise ParseError("Pass either --json or --action, not both.")
    if args.json_action:
        return parse_action(args.json_action)
    if not args.action:
        raise ParseError("Pass --action or --json.")
    payload = {"action": args.action}
    if args.id is not None:
        payload["id"] = args.id
    if args.text is not None:
        payload["text"] = args.text
    if args.keys is not None:
        payload["keys"] = args.keys
    if args.direction is not None:
        payload["direction"] = args.direction
    if args.amount is not None:
        payload["amount"] = args.amount
    if args.title is not None:
        payload["title"] = args.title
    if args.message is not None:
        payload["message"] = args.message
    return parse_action(payload)


def _window_dict(item) -> dict:
    return {
        "title": item.title,
        "process": item.process,
        "pid": item.pid,
        "class_name": item.class_name,
    }


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
