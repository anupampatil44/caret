"""Splits a bigger request into small steps, using a language model that runs on this PC.

The language model only suggests the steps. Each one then goes through the same built-in
actions, picker and approvals as a request the user typed.
"""

from __future__ import annotations

import json
import re

from caret.runtime import LocalModel, ModelError

MOST = 8

_RULES = f"""You split a request for a Windows PC into short steps, in the order they must happen.
- One action per step, written as a command. Use at most {MOST} steps.
- Copy names, file names, numbers and text exactly from the request. Never make up a name or a detail.
- Replace words like "it" or "there" with the thing they mean, using its newest name.
- For files use: rename X to Y / move X to FOLDER / copy X to FOLDER / delete X / create a folder called X in FOLDER / open X.
- For apps start with: open APP. Then one step for each thing to do in it.
- If the request is already one action, return it as the only step.
- Leave out anything the user did not ask for."""
_EXAMPLES = [
    ("rename draft.docx to final.docx and put it in Pictures", ["rename draft.docx to final.docx", "move final.docx to Pictures"]),
    ("open Paint, draw a circle and save it as sun", ["open Paint", "draw a circle", "save the drawing as sun"]),
    ("delete old.zip", ["delete old.zip"]),
]
_SHAPE = {"type": "object", "properties": {"steps": {"type": "array", "items": {"type": "string", "maxLength": 300}, "minItems": 1, "maxItems": MOST}},
          "required": ["steps"], "additionalProperties": False}


def split(model: LocalModel, request: str) -> list[str]:
    """The steps in order. Raises ModelError if the model adds a file, number or address the user never mentioned."""
    messages = [{"role": "system", "content": _RULES}]
    for asked, steps in _EXAMPLES:
        messages += [{"role": "user", "content": asked}, {"role": "assistant", "content": json.dumps({"steps": steps})}]
    try:
        steps = json.loads(model.write([*messages, {"role": "user", "content": request}], _SHAPE))["steps"]
        steps = [" ".join(step.split()) for step in steps if step.strip()]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ModelError("Caret couldn't break that request into steps. Try asking for one thing at a time.") from error
    if not steps or invented(request, steps):
        raise ModelError("Caret wasn't sure about the steps for that. Try asking for one thing at a time.")
    return steps


def invented(request: str, steps: list[str]) -> list[str]:
    """File names, numbers and addresses in the steps that are not in the request."""
    known = request.casefold()
    details = re.findall(r"\S*[\d@\\]\S*|\S+\.\w+", " ".join(steps).casefold())
    return [detail for detail in details if detail.strip("\"'“”.,:;()") not in known]
