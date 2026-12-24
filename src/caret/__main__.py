"""Starts Caret, or runs one request from a terminal: python -m caret "open Notepad and write hello" """

import sys
import threading

from caret import memory, models, screen, store
from caret.agent import Ask, Task, Typed


def in_terminal(request: str) -> int:
    def ask(question: Ask) -> str:
        print(question.title, *(f"\n  {name}: {value}" for name, value in question.facts))
        for number, (_, label) in enumerate(question.answers, 1):
            print(f"  {number}. {label}")
        reply = input("Number, your own words, or Enter to cancel: " if question.box else "Number, or Enter for no: ").strip()
        if question.box and reply and not reply.isdigit():
            return Typed(reply)
        return question.answers[int(reply) - 1][0] if reply.isdigit() and 0 < int(reply) <= len(question.answers) else "no"

    memory.move_old_choices()
    engine = models.Engine(store.settings()["gpu"])
    try:
        task = Task(request, screen.front_window(), engine, lambda title, app, _: print(f"  {app}: {title}"), ask,
                    store.permission, store.set_permission, threading.Event(), store.settings()["every_step"], web_help=store.settings()["web_help"], ask_search=store.settings()["ask_search"], doing=lambda text: print(f"  {text}"))
        result = task.run()
    finally:
        engine.close()
    print(f"{result.status}: {result.message}")
    return result.status != "done"


def main() -> int:
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        return in_terminal(" ".join(sys.argv[1:]))
    from caret.app import check, start
    if "--check" in sys.argv:
        return check()
    return start(hidden="--hidden" in sys.argv)


if __name__ == "__main__":
    sys.exit(main())
