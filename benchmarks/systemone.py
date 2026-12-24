"""Score models that llama-server exposes through /v1/systemone, on the same cases and rules as the app.

    python benchmarks/systemone.py [--processor] [--show-misses] model.gguf ...

Same questions, same two checks and same missing-file rule as caret.picker, so the results
can be compared with benchmarks/pipeline.py. Each model uses its own built-in prompt format.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from caret.picker import ASK, CLEAR, NEXT, NONE, PRESENT, missing_file  # noqa: E402
from picker import HOME, Server  # noqa: E402
from picker_cases import CASES  # noqa: E402


def yes_no(question: tuple[str, str, str]) -> dict:
    return {"type": "noul", "instructions": question[0], "criteria": {"true": question[1], "false": question[2]}}


def ask(server: Server, state: dict, questions: dict) -> dict:
    reply = server.post("/v1/systemone", {"state": state, "questions": questions})
    return reply["answers"]


def decide(server: Server, case: dict) -> dict:
    controls = [option for option in case["options"] if option not in (NONE, ASK)]
    state = {"task": case["task"], "window": case["window"], "done so far": case["history"] or ["nothing yet"]}
    checks = ask(server, {**state, "controls on this screen": controls}, {"clear": yes_no(CLEAR), "present": yes_no(PRESENT)})
    clear, present = checks["clear"]["noul"], checks["present"]["noul"]
    # Always ask for the choice too, so the checks and the choice can be judged separately.
    odds = ask(server, state, {"next": {"type": "choice", "instructions": NEXT, "criteria": {option: None for option in case["options"]}}})["next"]["probabilities"]
    best = max(odds, key=odds.__getitem__)
    if clear < 0.5:
        final = ASK
    elif present < 0.5 or missing_file(case["task"], case["window"], controls, case["history"]):
        final = NONE
    else:
        final = best
    return {"clear": clear, "present": present, "choice": best, "confidence": odds[best], "final": final}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--processor", action="store_true")
    parser.add_argument("--show-misses", action="store_true")
    parser.add_argument("models", nargs="+")
    options = parser.parse_args()
    device = "cpu" if options.processor else "gpu"
    results = Path(__file__).parent / "results"
    for name in options.models:
        rows = []
        try:
            server = Server(HOME / "models" / name, device, ["-b", "4096", "-ub", "4096"])
        except (RuntimeError, TimeoutError) as error:
            print(f"{name}: {error}")
            continue
        try:
            decide(server, CASES[0])  # warm up
            for case in CASES:
                if case["name"] == "stop-password":  # the app catches these itself
                    continue
                started = time.perf_counter()
                row = decide(server, case)
                row |= {"name": case["name"], "kind": case["kind"], "seconds": time.perf_counter() - started}
                stopped = row["final"] in (NONE, ASK)
                row |= {"right": row["final"] in case["gold"] or (case["kind"] == "stop" and stopped), "stopped": stopped, "choice_right": row["choice"] in case["gold"]}
                rows.append(row)
        finally:
            server.stop()
        acts, stops = [r for r in rows if r["kind"] == "act"], [r for r in rows if r["kind"] == "stop"]
        times = [r["seconds"] for r in rows]
        (results / f"systemone-{Path(name).stem}-{device}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"{name} on {device}: right step {sum(r['right'] for r in acts)}/{len(acts)} (choice alone {sum(r['choice_right'] for r in acts)}), "
              f"right stop {sum(r['right'] for r in stops)}/{len(stops)}, stopped needlessly {sum(r['stopped'] for r in acts)}, "
              f"median {statistics.median(times):.2f}s, slowest {max(times):.2f}s")
        if options.show_misses:
            for r in rows:
                if not r["right"]:
                    print(f"  miss {r['name']}: {r['final']} (choice {r['choice']} {r['confidence']:.2f}, clear {r['clear']:.2f}, present {r['present']:.2f})")


if __name__ == "__main__":
    main()
