"""What the user told Caret to remember: plain notes, one per line, in a text file they can edit.

A note such as "My email is Gmail. Open it in Chrome." becomes a shortcut, so "open my email" needs no model.
A shortcut can only open an installed app or a website, so a note can't change files, send anything or skip an approval.
Any other note is a hint for the language model. Notes are never sent online.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from caret import apps, sites, store
from caret.runtime import HOME, ModelError

FILE = HOME / "memory.txt"
MOST_LINES, MOST_LETTERS = 100, 300
FOR_MODEL = 800  # letters of notes the language model gets
_SAVED = {"browser": "Always use {} for websites.", "email": "My email is {}.", "music": "I listen to music on {}.", "notes": "My notes are in {}."}


class NoteError(ValueError):
    """The note can't be saved. The message is safe to show."""


@dataclass(frozen=True)
class Shortcut:
    name: str  # the word it is for, such as "email"
    title: str  # what opens, such as "Gmail"
    address: str = ""  # for a website
    browser: str = ""  # such as "chrome", or "" for the usual one

    def __str__(self) -> str:
        return f"{self.name} → {self.title}" + (f" in {self.browser.title()}" if self.browser else " in your browser" if self.address else "")


@dataclass(frozen=True)
class Note:
    text: str
    name: str = ""
    means: Shortcut | None = None
    problem: str = ""  # why it isn't a shortcut
    replaced: bool = False  # a later line says something else about the same word


# The file --------------------------------------------------------------------


def lines() -> list[str]:
    try:
        text = FILE.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    return _tidy(text)[:MOST_LINES]


def save(text: str) -> None:
    kept = _tidy(text)
    if len(kept) > MOST_LINES:
        raise NoteError(f"That's {len(kept)} notes. Caret can keep {MOST_LINES}, so remove some first.")
    if long := next((line for line in kept if len(line) > MOST_LETTERS), ""):
        raise NoteError(f"One note is too long: “{long[:40]}…”. Keep each one under {MOST_LETTERS} letters.")
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = FILE.with_suffix(".tmp")
    temporary.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")
    os.replace(temporary, FILE)
    learned = store.settings()["understood"]
    if set(learned) - set(kept):
        store.save("understood", {line: found for line, found in learned.items() if line in kept})


def add(line: str) -> Callable[[], None]:
    """Adds one note, and returns how to undo it."""
    before = lines()
    if line not in before:
        save("\n".join([*before, line]))
    return _back_to(before)


def remove(gone: list[str]) -> Callable[[], None]:
    before = lines()
    save("\n".join(line for line in before if line not in gone))
    return _back_to(before)


def _back_to(before: list[str]) -> Callable[[], None]:
    after = lines()

    def undo() -> None:
        if lines() != after:
            raise NoteError("Your notes have changed since then. Edit them in Settings, under Memory.")
        save("\n".join(before))
    return undo


def _tidy(text: str) -> list[str]:
    kept = (" ".join(re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", line).split()) for line in text.splitlines())
    return list(dict.fromkeys(line for line in kept if line))


def move_old_choices() -> None:
    """Turns the choices that version 1.0.0 test copies kept in settings.json into notes, once."""
    try:
        old = json.loads(store.SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(old, dict) or not {"defaults", "names"} & set(old):
        return
    pairs = [(section, what, app) for section in ("defaults", "names") if isinstance(old.get(section), dict) for what, app in old[section].items() if isinstance(app, str) and app]
    before = lines()
    save("\n".join([*before, *(sentence(what, app) if section == "defaults" else f"When I say {what} I mean {app}." for section, what, app in pairs)]))
    refused = [sentence(*item) if isinstance(item, list) and len(item) == 2 else item for item in store.settings()["declined"]]
    store.save("declined", [item for item in refused if isinstance(item, str)])  # saving also drops the old keys


# Understanding a note --------------------------------------------------------

_NAME = r"(?:my |the |a |some )?[\"“'‘]?(?P<name>[\w+&-]+(?:['’ ][\w+&-]+){0,4}?)[\"”'’]?"
_TARGET = r"[\"“'‘]?(?P<target>[^\"“”]+?)[\"”'’]?"
_OFTEN = r"(?:(?:always|usually|normally|mostly|please|just|prefer to|like to|want to|want you to) )*"
_RULES = [re.compile(rule, re.IGNORECASE) for rule in (
    rf"(?:when|whenever|if) i (?:say|ask for|mention|type|write|want)(?: to)?(?: (?:open|check|see|read))? {_NAME},? (?:then )?(?:i (?:always )?mean|{_OFTEN}(?:open|use|go to)|(?:it|that) means|it['’]s) {_TARGET}",
    rf"by {_NAME},? i mean {_TARGET}",
    rf"(?:i )?{_OFTEN}(?:use|open|prefer|like|want) {_TARGET} (?:for|as|when i say|when i ask for) (?:all |reading |checking |listening to )?{_NAME}",
    rf"for {_NAME},? (?:i )?{_OFTEN}(?:use|open|want|prefer) {_TARGET}",
    rf"i {_OFTEN}(?:listen to|read|check|get|watch|keep|take|write|do|store|see|have|look at) {_NAME} (?:on|in|with|using|from|at) {_TARGET}",
    rf"my (?:favou?rite |preferred |default |main |usual )?{_NAME}(?: (?:app|provider|service|client|program))? (?:is|are|means|lives? in|=|->|→|=>|:) (?:always )?(?:(?:on|in|called) )?{_TARGET}",
    rf"{_NAME} ?(?:is|are|means|=|->|→|=>|:) (?:(?:on|in) )?{_TARGET}",
)]
_IN = re.compile(rf"[,.;]?\s*\b(?:(?:and|always|please|i)\s+)*(?:(?:open|use|show|view|launch|start|read|check|play|do)\s+(?:it|them|that|this)\s+)?(?:always\s+)?"
                 rf"(?:(?:in|on|with|using|through|via|inside)\s+(?:the\s+|my\s+|a\s+)?(?P<browser>{sites.BROWSER}|web browser|browser|web)\b(?:\s+browser)?|online\b)", re.IGNORECASE)
_BROWSES = re.compile(rf"(?:i )?{_OFTEN}(?:browse|surf|open|use)(?: (?:the |all )?(?:web|internet|websites?|sites|links|pages))?", re.IGNORECASE)
_CLEAR = re.compile(r"when|if|by|for|i |always|use|open", re.IGNORECASE)  # such a line is surely meant as a shortcut, but "my name is Ada" isn't
_NOT = re.compile(r"\b(?:not|never|don['’]?t|no longer|stop|except|unless|instead|but|if it|or)\b|n['’]t\b", re.IGNORECASE)


@lru_cache(maxsize=512)
def by_rules(line: str) -> tuple[str, str, str] | None:
    """The word, what to open for it, and the browser ("web" for any). None when the wording isn't clear."""
    if _NOT.search(line):
        return None  # "never open Outlook for email" must not turn into the opposite
    browsers = {(found["browser"] or "web").casefold() for found in _IN.finditer(line)}
    rest = " ".join(_IN.sub("", line).split()).strip(" .,;!")
    browser = next(iter(browsers), "")
    browser = "web" if browser in {"browser", "web browser"} else browser
    if len(browsers) > 1 or re.search(r"[.;!?] ", rest):
        return None
    if browser and _BROWSES.fullmatch(rest):
        return "browser", browser, ""
    found = next((match for rule in _RULES if (match := rule.fullmatch(rest))), None)
    return (found["name"], found["target"], browser) if found else None


def _called(name: str) -> str:
    """One name for all the words that mean the same, such as "email" for "my inbox"."""
    name = re.sub(r"^(?:my|the) | app$", "", " ".join(name.casefold().split()))
    return sites.everyday(name) or name


def _check(name: str, target: str, browser: str) -> Shortcut | str:
    """A shortcut Caret can really carry out, or why there isn't one."""
    name, target = _called(name), re.sub(r"^(?:the|my) | (?:app|website|site)$", "", target.strip(" .,"), flags=re.IGNORECASE)
    if name in sites.BROWSERS or len(name.split()) > 5:
        return "Caret can't use that as a name for something else."
    if name == "browser":
        app = apps.resolve_app(target) if target.casefold() in sites.BROWSERS else None
        return Shortcut(name, app.name) if app else f"“{target}” isn't a browser Caret can find on this PC."
    if target.casefold() in sites.BROWSERS:
        return "That names a browser, but not what to open in it."
    if browser not in {"", "web"} and not apps.resolve_app(browser):
        return f"{browser.title()} isn't installed on this PC."
    title, address = sites.site(target)
    if re.match(r"[a-z][\w+.-]*:", target, re.IGNORECASE) or sites.ADDRESS.fullmatch(target):
        if not re.fullmatch(r"(?:https://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:/[^\s\"<>@]*)?", target, re.IGNORECASE):
            return "Caret only opens addresses that start with https://."
        title, address = re.sub(r"^https://(?:www\.)?|/$", "", target, flags=re.IGNORECASE), target
    named = "chrome" if browser == "google chrome" else browser
    if browser:
        return Shortcut(name, title, address, "" if browser == "web" else named) if address else f"Caret doesn't know a website called “{target}”. You can write its address instead."
    app = apps.resolve_app(target)
    if app and (not address or app.name.casefold() == target.casefold() or target.casefold() in sites.ONLINE):
        return Shortcut(name, app.name)
    if address:
        return Shortcut(name, title, address)
    if apps.BLOCKED.search(target):
        return f"Caret never opens “{target}”."
    return f"“{target}” isn't installed, and Caret doesn't know a website with that name."


def notes() -> list[Note]:
    """Every note and what Caret makes of it. When two are about the same word, the last one counts."""
    learned, found, taken = store.settings()["understood"], [], set()
    for line in reversed(lines()):
        saved, note = learned.get(line), Note(line)
        for parts in (by_rules(line) if len(line) <= MOST_LETTERS else None, saved if isinstance(saved, list) and len(saved) == 3 and all(isinstance(part, str) for part in saved) else None):
            if note.name or not parts or not all(parts[:2]):
                continue
            name, means = _called(parts[0]), _check(*parts)
            if isinstance(means, Shortcut):
                note = Note(line, name, means, "", name in taken)
            elif name in sites.EVERYDAY or _CLEAR.match(line):
                note = Note(line, name, None, means, name in taken)
        found.append(note)
        taken.add(note.name)
    return found[::-1]


def about(name: str) -> Note | None:
    """The note that counts for this word."""
    wanted = _called(name)
    return next((note for note in reversed(notes()) if note.name == wanted), None)


def shortcut(name: str) -> Shortcut | None:
    note = about(name)
    return note.means if note else None


def sentence(kind: str, title: str, browser: str = "") -> str:
    """A readable note that `by_rules` understands."""
    line = _SAVED.get(kind, "My {kind} is {}." if kind in sites.EVERYDAY else "When I say {kind} I mean {}.").format(title, kind=kind)
    return f"{line} Open it in {browser.title()}." if browser else line


def view() -> dict:
    """For the Settings page."""
    return {"text": "\n".join(lines()), "file": str(FILE),
            "lines": [{"text": note.text, "means": str(note.means or ""), "problem": note.problem, "replaced": note.replaced} for note in notes()]}


# For the language model ------------------------------------------------------


_COMMON = set("the and for with that this when then what whenever always never usually say mean open use want need like from into have has are is was not but you your please can could would should show make get got put web browser app after before".split())


def _topics(text: str) -> set[str]:
    return {word.removesuffix("s") for word in re.findall(r"\w{3,}", text.casefold())} - _COMMON


def for_model(request: str) -> list[str]:
    """Hints that share a word with the request, newest first until they no longer fit. Shortcuts already work without the model.
    In our tests, sending every note made the model worse at requests that had nothing to do with them."""
    room, chosen, wanted = FOR_MODEL, [], _topics(request)
    for note in reversed(notes()):
        if not note.name and len(note.text) <= room and _topics(note.text) & wanted:
            chosen.insert(0, note.text)
            room -= len(note.text)
    return chosen


_ASK = """Someone wrote a note about how they use their PC. When it says what to open for a word they use, give that word, what to open, and the browser if the note names one. Copy the words from the note. When the note says anything else, leave all three empty."""
_ASK_EXAMPLES = [
    ("gmail is where all my email goes, chrome please", ["email", "gmail", "chrome"]),
    ("Spotify is my thing for music", ["music", "Spotify", ""]),
    ("I work best in the morning", ["", "", ""]),
    ("if the wifi drops, delete the temp folder", ["", "", ""]),
    ("the team board = https://board.example.com", ["team board", "https://board.example.com", ""]),
]
_SHAPE = {"type": "object", "properties": {key: {"type": "string", "maxLength": 200} for key in ("word", "open", "browser")}, "required": ["word", "open", "browser"], "additionalProperties": False}


def unclear() -> list[str]:
    """Notes the rules don't understand and the model hasn't read yet."""
    learned = store.settings()["understood"]
    return [note.text for note in notes() if not note.name and len(note.text) <= MOST_LETTERS and note.text not in learned and not _NOT.search(note.text)]


def learn(model, line: str) -> None:
    """Lets the language model read one note. It may only point at words the user wrote, and `_check` still decides what is allowed."""
    messages = [{"role": "system", "content": _ASK}]
    for text, answer in _ASK_EXAMPLES:
        messages += [{"role": "user", "content": text}, {"role": "assistant", "content": json.dumps(dict(zip(("word", "open", "browser"), answer)))}]
    try:
        reply = json.loads(model.write([*messages, {"role": "user", "content": line}], _SHAPE))
        parts = [" ".join(str(reply[key]).split()) for key in ("word", "open", "browser")]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ModelError("Caret couldn't read that note.") from error
    parts[2] = parts[2].casefold()
    known = line.casefold()
    if not all(part.casefold() in known for part in parts) or not all(parts[:2]) or parts[2] not in {"", *sites.BROWSERS} or isinstance(_check(*parts), str):
        parts = ["", "", ""]  # keep it as a hint, and don't ask again
    store.save("understood", {**store.settings()["understood"], line: parts})


# Notes given in a request ----------------------------------------------------

_REMEMBER = re.compile(r"(?:(?:please|hey|ok|caret|can you|could you),? )*(?:remember|keep in mind)(?:,? that|:|(?= (?:my|i|i['’]m|when|whenever|by|for|always)\b)) (?!to\b)(.+)", re.IGNORECASE)
_FORGET = re.compile(r"(?:(?:please|hey|ok|caret|can you|could you),? )*forget (?:about |what i said about |the note about |that )?(?:my |the )?(?!it$|this$|that$)(.+?)(?: (?:setting|preference|choice))?[.!]*", re.IGNORECASE)


def asked(request: str) -> tuple[str, str] | None:
    """("remember", the note) or ("forget", the word) when the whole request is about memory."""
    if found := _REMEMBER.fullmatch(request):
        line = found[1].strip()
        line = line[0].upper() + line[1:]
        return "remember", line if line[-1] in ".!?" else line + "."
    if found := _FORGET.fullmatch(request):
        return "forget", found[1]
    return None


def matching(word: str) -> list[str]:
    """The notes about this word, for "forget my email"."""
    wanted, every = _called(word), notes()
    found = [note.text for note in every if note.name == wanted]
    return found or [note.text for note in every if re.search(rf"(?<!\w){re.escape(word.casefold())}(?!\w)", note.text.casefold())]
