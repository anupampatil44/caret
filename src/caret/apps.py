"""Finds installed apps by name, from the same list Windows shows under "All apps"."""

from __future__ import annotations

import ctypes
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import get_close_matches
from ctypes import wintypes
from functools import lru_cache
from pathlib import PureWindowsPath

import comtypes.client
import comtypes.gen

from caret import store

NEVER = "You've set {} to Never. Change it in Permissions if you want Caret to use it."

# Terminals, script hosts and system tools can do anything, so Caret never opens or controls them.
BLOCKED = re.compile(r"powershell|command prompt|terminal|\bwsl\b|\bbash\b|\bcmd\b|registry|^run$|python|\bidle\b|task scheduler|services|computer management"
                     r"|system configuration|windows tools|developer|debugg", re.IGNORECASE)
_NOT_AN_APP = re.compile(r"^https?:|\.(?:url|html?|chm|txt|pdf|msc)$", re.IGNORECASE)
_ALSO_CALLED = {"calc": "calculator", "explorer": "file explorer", "files": "file explorer",
                "edge": "microsoft edge", "store": "microsoft store", "word": "word", "teams": "microsoft teams", "todo": "microsoft to do"}

# Jobs with an app the user prefers: its label, what Windows opens for it, and apps that can do it.
# shortcut: well-known apps only, add more here. Any other app still works as the Windows default.
KINDS = {
    "browser": ("Web browser", "https", re.compile(r"google chrome|microsoft edge|(?:mozilla )?firefox|brave", re.IGNORECASE)),
    "email": ("Email", "mailto", re.compile(r"outlook(?: .*)?|mail|(?:mozilla )?thunderbird|proton mail|em client|mailbird|spark.*", re.IGNORECASE)),
    "music": ("Music", ".mp3", re.compile(r"spotify|apple music|itunes|amazon music|youtube music|tidal|deezer|vlc.*|.*media player.*|musicbee|foobar2000|winamp", re.IGNORECASE)),
    "notes": ("Notes", "", re.compile(r"notepad(?:\+\+)?|sticky notes|onenote.*|obsidian|notion|evernote|joplin|simplenote|standard notes", re.IGNORECASE)),
}
CALLED = {"browser": "browser", "web browser": "browser", "internet browser": "browser", "email": "email", "e-mail": "email", "emails": "email", "mail": "email", "inbox": "email",
          "music": "music", "music player": "music", "notes": "notes", "note taking": "notes"}


@dataclass(frozen=True)
class App:
    name: str
    target: str
    path: str = ""  # the program its shortcut starts. Store apps have none


@lru_cache(maxsize=1)
def load_apps() -> tuple[App, ...]:
    items = comtypes.client.CreateObject("Shell.Application").NameSpace("shell:AppsFolder").Items()
    found = (items.Item(index) for index in range(items.Count))
    return tuple(App(item.Name, "shell:AppsFolder\\" + item.Path, _starts(item)) for item in found if not _NOT_AN_APP.search(item.Path))


def _starts(item) -> str:
    return str(item.QueryInterface(comtypes.gen.Shell32.FolderItem2).ExtendedProperty("System.Link.TargetParsingPath") or "")


# Permissions are saved by Start menu name, but Paint's window says "mspaint" and Outlook's says "olk". Windows' own ids join the two.


def names(ids: Iterable[str], path: str, called: str) -> list[str]:
    """Every name Permissions may have for an app, given what Windows says about it. Its Start menu name comes first."""
    ids = [name.casefold() for name in ids if name]
    also = {_plain(_ALSO_CALLED.get(called.casefold(), called)), *(_plain(name.split("_")[0].split(".")[-1]) for name in ids if "!" in name)}
    found = [app.name for name in ids for app in load_apps() if app.target.casefold() == "shell:appsfolder\\" + name]
    found += [app.name for app in load_apps() if _plain(app.name) in also]
    if path and called.casefold() not in _ALSO_CALLED:  # other shortcuts start explorer.exe too
        wanted = PureWindowsPath(path)
        near = [(app.name, PureWindowsPath(app.path)) for app in load_apps() if app.path]
        same = {name for name, program in near if program == wanted} or {name for name, program in near if program.parent == wanted.parent and _launches(program.stem, wanted.stem)}
        found += same if len(same) == 1 else []  # several shortcuts to one program don't say which app it is
    return list(dict.fromkeys([*found, called]))


def _plain(name: str) -> str:
    return re.sub(r"\W", "", name.casefold())


def _launches(one: str, other: str) -> bool:
    """blender-launcher.exe starts blender.exe."""
    one, other = one.casefold(), other.casefold()
    return one.startswith(other) or other.startswith(one)


def opens_in(target: str) -> list[str]:
    """The names of the app that opens this app, program, folder, file or address, as far as Windows says."""
    if app := next((app for app in load_apps() if app.target == target), None):
        return names([target.partition("\\")[2]], app.path, PureWindowsPath(app.path).stem.capitalize() or app.name)
    if os.path.isdir(target) or target == "explorer.exe":
        return names([], "", "Explorer")
    if re.fullmatch(r"\w+\.exe", target):
        path = next((app.path for app in load_apps() if PureWindowsPath(app.path).name.casefold() == target), "")
        return names([], path, target.removesuffix(".exe").capitalize())
    kind = re.match(r"[a-z][\w+.-]+(?=:)", target)
    kind = kind[0] if kind else PureWindowsPath(target).suffix
    path = _association(2, kind)
    return names([_association(21, kind)], path, PureWindowsPath(path).stem.capitalize() or _association(4, kind)) if kind else []


def _association(what: int, kind: str) -> str:
    """Windows' answer about a file type or kind of address: 2 = the program's path, 4 = its name, 21 = its app id."""
    text, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    return "" if ctypes.windll.shlwapi.AssocQueryStringW(0, what, kind, None, text, ctypes.byref(size)) else text.value


def never(called: Iterable[str]) -> str:
    """The first of these names the user has set to Never."""
    return next((name for name in called if store.permission(name) == "never"), "")


def allowed_names() -> list[str]:
    return [app.name for app in load_apps() if not BLOCKED.search(app.name)]


def windows_default(kind: str) -> App | None:
    """The app Windows opens for this job. Asks Windows, because the registry keeps an outdated answer too."""
    if not (opens := KINDS[kind][1]):
        return None
    for what, field in ((21, "target"), (4, "name")):  # the app's id, then its name for older programs without one
        text, size = ctypes.create_unicode_buffer(512), wintypes.DWORD(512)
        if ctypes.windll.shlwapi.AssocQueryStringW(0, what, opens, None, text, ctypes.byref(size)) or not text.value:
            continue
        wanted = ("shell:AppsFolder\\" if what == 21 else "") + text.value
        if app := next((app for app in load_apps() if getattr(app, field).casefold() == wanted.casefold()), None):
            wrong = BLOCKED.search(app.name) or (kind != "browser" and KINDS["browser"][2].fullmatch(app.name))  # email in a browser isn't an app to open
            return None if wrong else app
    return None


def saved(kind: str) -> App | None:
    """The app the user chose for this job, if it's still installed."""
    name = store.settings()["defaults"].get(kind)
    return next((app for app in load_apps() if app.name == name and not BLOCKED.search(name)), None)


def gone(kind: str) -> str:
    """The name of a chosen app that isn't installed any more."""
    name = store.settings()["defaults"].get(kind)
    return str(name) if name and not saved(kind) else ""


def usual(kind: str) -> App | None:
    return saved(kind) or windows_default(kind)


def choices() -> list[dict]:
    """What the user can pick for each job. Only installed apps."""
    return [{"kind": kind, "label": label, "windows": app.name if (app := windows_default(kind)) else "", "apps": sorted({name for name in allowed_names() if fits.fullmatch(name)})}
            for kind, (label, _, fits) in KINDS.items()]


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
    wanted = str(store.settings()["names"].get(wanted, wanted)).casefold()
    wanted, kind = _ALSO_CALLED.get(wanted, wanted), CALLED.get(wanted)
    allowed = [app for app in (load_apps() if apps is None else apps) if not BLOCKED.search(app.name)]
    if kind and (app := saved(kind)):
        return app
    usual_app = windows_default(kind) if kind else None
    for matches in ([app for app in allowed if app.name.casefold() == wanted], [usual_app] if usual_app else [],
                    [app for app in allowed if re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", app.name.casefold())]):
        if len(matches) == 1:
            return matches[0]
    return None
