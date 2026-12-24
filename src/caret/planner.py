"""Turns a vague or bigger request into small steps, using a language model that runs on this PC.

The language model only suggests the steps. Each one then goes through the same built-in
actions, picker and approvals as a request the user typed.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence

from caret.runtime import LocalModel, ModelError

MOST = 8

_RULES = f"""You turn what someone says to their Windows PC into the commands Caret can carry out, in the order they must happen.

Commands
- open NAME (an app, a website or a folder) / open NAME in BROWSER
- search SITE for WORDS (SITE is google, youtube, wikipedia, amazon, github or reddit)
- rename X to Y / move X to FOLDER / copy X to FOLDER / delete X / create a folder called X in FOLDER / find FILE
- turn on dark mode / turn on light mode / volume up / volume down / take a screenshot
- open wi-fi settings, and the same for bluetooth, display, night light, sound, notifications, battery, storage, updates, printers, mouse, keyboard and default apps
- In the app that is open: type WORDS / search for WORDS / click NAME / press KEYS / save as NAME / work out SUM / close this window

Rules
- One action per command, {MOST} at most. Cover everything that was asked, and never add an action that was not, such as saving or sending.
- The words in capitals above stand for details from the request. Always fill them in.
- An action no command covers, such as email X to someone or play X, stays in the person's own words.
- Copy names, file names, numbers and text exactly. Never make up a name or a detail.
- Replace words like "it" or "there" with the thing they mean, using its newest name.
- When the person names a goal instead of an app, open the best app for it from the list below. If none fits, use a well-known website.
- When something isn't working or is uncomfortable, open the settings for it.
- When the request is about something on screen, such as a button, a message or an item, return it unchanged.
- When you can't tell what is wanted, or no command can do it, return no steps. A wrong step is worse than none."""
_EXAMPLES = [
    ("rename draft.docx to final.docx and put it in Pictures", ["rename draft.docx to final.docx", "move final.docx to Pictures"]),
    ("open Paint, draw a circle and save it as sun", ["open Paint", "draw a circle", "save as sun"]),
    ("delete old.zip", ["delete old.zip"]),
    ("i have to add up some numbers", ["open Calculator"]),
    ("put on a podcast about space", ["search youtube for space podcast"]),
    ("the screen is too bright", ["open display settings"]),
    ("archive this message", ["archive this message"]),
    ("copy plan.docx and map.png to Desktop, then remove plan.docx", ["copy plan.docx to Desktop", "copy map.png to Desktop", "delete plan.docx"]),
    ("sort everything out", []),
]
_SHAPE = {"type": "object", "properties": {"steps": {"type": "array", "items": {"type": "string", "maxLength": 300}, "maxItems": MOST}},
          "required": ["steps"], "additionalProperties": False}


class Unsure(ModelError):
    """The model couldn't tell what was wanted, or its steps failed the checks."""


def split(model: LocalModel, request: str, apps: Sequence[str] = ()) -> list[str]:
    """The steps in order. Raises Unsure if there are none, or if they add or change something the user never said."""
    # The request comes last, so the model only has to read everything before it once.
    messages = [{"role": "system", "content": _RULES + (f"\n\nApps on this PC: {', '.join(apps)}" if apps else "")}]
    for asked, steps in _EXAMPLES:
        messages += [{"role": "user", "content": asked}, {"role": "assistant", "content": json.dumps({"steps": steps})}]
    try:
        steps = json.loads(model.write([*messages, {"role": "user", "content": request}], _SHAPE))["steps"]
        steps = [" ".join(step.split()) for step in steps if step.strip()]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ModelError("Caret couldn't break that request into steps. Try asking for one thing at a time.") from error
    if not steps or invented(request, steps) or changed_meaning(request, steps):
        raise Unsure("I'm not sure what you'd like me to do, so I did nothing. Try saying it another way, or ask for one thing at a time.")
    return steps


# Words for the same action. A step may only do what the request asked for, and may not leave it out.
_ACTIONS = [re.compile(rf"\b(?:{words})", re.IGNORECASE) for words in (
    r"delet|remov|eras|recycl|trash|bin\b|get rid", r"renam", r"mov(?:e|ing)\b|put\b|take\b|transfer", r"cop(?:y|ies)|duplicat",
    r"send|e-?mail|messag|repl(?:y|ies)|post\b|shar(?:e|ing)|submit|forward", r"buy|order|pay\b|purchas|book\b", r"install|uninstall", r"clos(?:e|ing)|quit|exit|shut|restart")]
_NOT = re.compile(r"(?:\bnot|n['’]t|\bnever|\bwithout|\binstead of)(?: \w+)?\s*$", re.IGNORECASE)


def changed_meaning(request: str, steps: list[str]) -> bool:
    """True when the steps add an action nobody asked for, drop one, repeat themselves, or swap a rename round."""
    if len({step.casefold() for step in steps}) < len(steps):
        return True
    # Words the user wants typed or saved are not instructions, so only look at how each step begins.
    begins = [" ".join(step.split()[:2]) for step in steps]
    for action in _ACTIONS:
        asked = [not _NOT.search(request[: found.start()]) for found in action.finditer(request)]
        done = any(action.match(begin) for begin in begins)
        if done and not any(asked):
            return True
        if action in _ACTIONS[:5] and any(asked) and not any(action.search(step) for step in steps):
            return True
    if any(word not in request for step in steps for word in re.findall(r"\b(?:NAME|WORDS|SITE|FOLDER|FILE|KEYS|SUM|BROWSER)\b", step)):
        return True  # copied from the list of commands without filling it in
    for step in steps:
        if step.casefold().startswith("rename "):
            names = re.match(r"rename (?:the )?(?:file |folder )?(.+?) (?:to|as) (.+)", step, re.IGNORECASE)
            if not names:
                return True
            old, new = (request.casefold().find(name.strip("\"'“”. ").casefold()) for name in names.groups())
            if old < 0 or new < 0 or old > new:
                return True
    return False


def invented(request: str, steps: list[str]) -> list[str]:
    """File names, numbers and addresses in the steps that are not in the request."""
    known = request.casefold()
    details = re.findall(r"\S*[\d@\\]\S*|\S+\.\w+", " ".join(steps).casefold())
    return [detail for detail in details if detail.strip("\"'“”.,:;()") not in known]
