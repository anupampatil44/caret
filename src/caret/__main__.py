"""Try Caret from a terminal.

    python -m caret do "rename invoice-may.pdf to may.pdf"
    python -m caret do --preview "turn on dark mode"
    python -m caret model list
    python -m caret model add ggml-org/vllm-d3-nano-GGUF
    python -m caret model use recommended
"""

from __future__ import annotations

import argparse
import sys

from caret import actions, models
from caret.runtime import ModelError


def do(request: str, preview: bool, ask_model: bool) -> int:
    job = actions.plan(request)
    if job is None and ask_model:
        with models.load() as model:
            job = actions.plan_with_model(model, request)
    if job is None:
        print("That isn't a built-in job. It will need clicking through an app, which isn't connected yet.")
        return 1
    if isinstance(job, actions.Question):
        print(job.text)
        for option in job.options:
            print(f"  {option}")
        return 1
    print(job.summary + (f"\n  {job.detail}" if job.detail else ""))
    if preview:
        print("Preview only, nothing was changed." + (f" You would be asked first: {job.approve}" if job.approve else ""))
        return 0
    if job.approve and input(f"{job.approve} Go ahead? Type yes: ").strip().casefold() != "yes":
        print("Nothing was changed.")
        return 0
    done = job.run()
    print(done.message + ("" if job.finishes else " Make the change there."))
    if done.undo and sys.stdin.isatty() and input("Press Enter to keep it, or type undo: ").strip().casefold() == "undo":
        done.undo()
        print("Undone.")
    return 0


def pick_model(command: str, name: str, anyway: bool) -> int:
    if command == "list":
        current = models.chosen()
        for source in [models.RECOMMENDED, *models.added()]:
            marks = [word for word, on in (("in use", source == current), ("recommended", source == models.RECOMMENDED), ("not downloaded", not source.path.is_file())) if on]
            print(f"{source.repo}  {source.file}  {source.size / 1e9:.1f} GB  licence: {source.license}  {', '.join(marks)}")
        return 0
    if name == "recommended":
        source = models.RECOMMENDED
    elif command == "add":
        source = models.find(name)[0]
    else:
        source = next((item for item in models.added() if name.casefold() in f"{item.repo}/{item.file}".casefold()), None)
        if source is None:
            print("You haven't added that model.")
            return 1
    if command == "remove":
        models.remove(source)
        print(f"Removed {source.repo}.")
        return 0
    print(f"{source.repo}, {source.file}, {source.size / 1e9:.1f} GB, licence: {source.license}")
    models.download(source, _progress)
    with models.load(source) as model:
        report = models.check(model)
    print(f"Quick check: {report.right} of {report.total} right, {report.seconds:.2f} s per question.")
    if not report.good and not anyway:
        print("That isn't good enough to control your PC, so Caret is still using the model it had. Add --anyway to use it regardless.")
        return 1
    models.use(source)
    print("Caret will use this model.")
    if source != models.RECOMMENDED:
        print("The quick check only shows that it works. It may still make more mistakes than the recommended model.")
        print("To go back: python -m caret model use recommended")
    return 0


_last = -1


def _progress(done: int, size: int) -> None:
    global _last
    if (percent := done * 100 // size) // 10 != _last // 10:
        print(f"  {percent}%", flush=True)
    _last = percent


def main() -> int:
    parser = argparse.ArgumentParser(prog="caret", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    job = commands.add_parser("do", help="do a built-in job")
    job.add_argument("request")
    job.add_argument("--preview", action="store_true", help="show what would happen and change nothing")
    job.add_argument("--no-model", action="store_true", help="only use the built-in rules")
    model = commands.add_parser("model", help="choose the decision model")
    model.add_argument("action", choices=["list", "add", "use", "remove"])
    model.add_argument("name", nargs="?", default="recommended", help="a Hugging Face link, owner/name, or 'recommended'")
    model.add_argument("--anyway", action="store_true", help="use a model that failed the quick check")
    options = parser.parse_args()
    try:
        if options.command == "do":
            return do(options.request, options.preview, not options.no_model)
        return pick_model(options.action, options.name, options.anyway)
    except (actions.ActionError, ModelError, OSError) as error:
        print(error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
