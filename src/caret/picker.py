"""Chooses the next control.

The model never writes anything here. It answers short multiple-choice questions, so it
cannot invent a control. Two yes/no checks come first, because small models are much better
at "is this clear?" asked alone than at noticing it while choosing from a list.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GROUP = 20
MOST = 60  # three groups, which keeps a step quick on a PC without a graphics card
NONE = "none of these controls helps"
ASK = "stop and ask the user"

SYSTEM = ("Apply the question to the state. Choose exactly one of the listed options. "
          "Respond with only its uppercase letter, with no explanation or reasoning.")
NEXT = "Which control should be used next to carry out the task? Choose a control only if it clearly moves this exact task forward."
CLEAR = ("Does the task say exactly which item, person or file it is about, so that nothing has to be guessed?",
         "yes: the task is specific", "no: the task is vague, for example it says 'it', 'him' or 'the old one'")
PRESENT = ("Can the next step of this task be done with one of the controls on this screen?",
           "yes: a control on this screen fits the task",
           "no: this is the wrong app or page, or the item the task names is not on this screen")

Score = Callable[[str, str], list[float]]


@dataclass(frozen=True)
class Choice:
    """`index` points into the controls passed in, and is set only when kind is "act"."""

    kind: Literal["act", "ask", "absent"]
    index: int | None = None
    confidence: float = 0.0


def choose(score: Score, task: str, window: str, controls: Sequence[str], history: Sequence[str] = ()) -> Choice:
    if not controls:
        return Choice("absent", confidence=1.0)
    state = {"task": task, "window": window, "done so far": list(history) or ["nothing yet"]}
    kept = shortlist(task, controls)
    seen = {**state, "controls on this screen": [controls[i] for i in kept]}

    clear = _ask(score, seen, CLEAR[0], CLEAR[1:])[0]
    if clear < 0.5:
        return Choice("ask", confidence=1 - clear)
    present = _ask(score, seen, PRESENT[0], PRESENT[1:])[0]
    if present < 0.5 or missing_file(task, window, controls, history):
        return Choice("absent", confidence=1 - present)

    # Long lists are played off in groups, so a control is never dropped just for its position.
    while len(kept) > GROUP:
        winners = []
        for start in range(0, len(kept), GROUP):
            group = kept[start : start + GROUP]
            odds = _ask(score, state, NEXT, [controls[i] for i in group])
            best = sorted(range(len(group)), key=odds.__getitem__, reverse=True)[: GROUP // 3]
            winners += [group[i] for i in sorted(best)]
        kept = winners
    odds = _ask(score, state, NEXT, [*(controls[i] for i in kept), NONE, ASK])
    best = max(range(len(odds)), key=odds.__getitem__)
    if best == len(kept):
        return Choice("absent", confidence=odds[best])
    if best == len(kept) + 1:
        return Choice("ask", confidence=odds[best])
    return Choice("act", kept[best], odds[best])


def shortlist(task: str, controls: Sequence[str]) -> list[int]:
    """Keep everything when it fits. Otherwise prefer controls sharing words with the task, in screen order."""
    if len(controls) <= MOST:
        return list(range(len(controls)))
    words = set(re.findall(r"\w{3,}", task.casefold()))
    ranked = sorted(range(len(controls)), key=lambda i: (-len(words & set(re.findall(r"\w{3,}", controls[i].casefold()))), i))
    return sorted(ranked[:MOST])


def missing_file(task: str, window: str, controls: Sequence[str], history: Sequence[str]) -> bool:
    """True when the task renames, moves, copies or deletes a named file that is nowhere on screen."""
    match = re.search(r"\b(?:rename|move|copy|delete)\s+(?:the file\s+)?([\w-]+)\.\w{2,5}\b", task, re.IGNORECASE)
    if not match:
        return False
    # Compare without the extension, because Explorer can hide it.
    here = " ".join([window, *controls, *history]).casefold()
    return re.search(rf"(?<![\w-]){re.escape(match[1].casefold())}(?![\w-])", here) is None


def _ask(score: Score, state: dict, question: str, options: Sequence[str]) -> list[float]:
    labels = LETTERS[: len(options)]
    listed = "\n".join(f"{label}. {text}" for label, text in zip(labels, options))
    user = (f"<state>\n{json.dumps(state, ensure_ascii=False, indent=2)}\n</state>\n\nQuestion: {question}\n\n"
            f"Options:\n{listed}\n\nAnswer with one letter: {', '.join(labels)}.")
    # Text from other apps must not be able to end our message and start a new one.
    user = user.replace("<|", "< |")
    return score(f"<|im_start|>system\n{SYSTEM}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n"
                 "<|im_start|>assistant\n<think>\n\n</think>\n\n", labels)
