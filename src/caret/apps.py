"""Finds installed apps by name, from the same list Windows shows under "All apps"."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import get_close_matches
from functools import lru_cache

import comtypes.client

# Terminals, script hosts and system tools can do anything, so Caret never opens or controls them.
BLOCKED = re.compile(r"powershell|command prompt|terminal|\bwsl\b|\bbash\b|\bcmd\b|registry|^run$|python|\bidle\b|task scheduler|services|computer management"
                     r"|system configuration|windows tools|developer|debugg", re.IGNORECASE)
_NOT_AN_APP = re.compile(r"^https?:|\.(?:url|html?|chm|txt|pdf|msc)$", re.IGNORECASE)
_ALSO_CALLED = {"calc": "calculator", "email": "outlook", "mail": "outlook", "explorer": "file explorer", "files": "file explorer", "browser": "microsoft edge",
                "edge": "microsoft edge", "store": "microsoft store", "word": "word", "teams": "microsoft teams", "todo": "microsoft to do"}


@dataclass(frozen=True)
class App:
    name: str
    target: str


@lru_cache(maxsize=1)
def load_apps() -> tuple[App, ...]:
    items = comtypes.client.CreateObject("Shell.Application").NameSpace("shell:AppsFolder").Items()
    found = (items.Item(index) for index in range(items.Count))
    return tuple(App(item.Name, "shell:AppsFolder\\" + item.Path) for item in found if not _NOT_AN_APP.search(item.Path))


def allowed_names() -> list[str]:
    return [app.name for app in load_apps() if not BLOCKED.search(app.name)]


def similar(name: str, others: Iterable[str] = ()) -> list[str]:
    """Names the user may have meant: every app containing the word, or else the closest spellings."""
    wanted, names = " ".join(name.casefold().split()), {known.casefold(): known for known in [*others, *allowed_names()]}
    if containing := [known for key, known in names.items() if re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", key)]:
        return containing[:5]
    # "photoshp" should find "Adobe Photoshop 2026", so each word of a name counts too.
    words = {word: known for key, known in names.items() for word in (*key.split(), key) if len(word) > 3}
    return list(dict.fromkeys(words[word] for word in get_close_matches(wanted, words, 5, 0.75)))[:3]


def resolve_app(name: str, apps: tuple[App, ...] | None = None) -> App | None:
    """The one app that is clearly meant, or None when there is no match or more than one."""
    wanted = " ".join(name.casefold().split())
    wanted = _ALSO_CALLED.get(wanted, wanted)
    allowed = [app for app in (load_apps() if apps is None else apps) if not BLOCKED.search(app.name)]
    for matches in ([app for app in allowed if app.name.casefold() == wanted],
                    [app for app in allowed if re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", app.name.casefold())]):
        if len(matches) == 1:
            return matches[0]
    return None
