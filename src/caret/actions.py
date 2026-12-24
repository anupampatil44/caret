"""Built-in actions: jobs Caret does directly instead of clicking through an app.

`plan` turns a plain request into something to show and run, and changes nothing itself.
It only answers when it understands the whole request, so half a request is never done.

File rules: only inside your personal folders, never overwrite, never follow links,
and delete only to the Recycle Bin after approval.
"""

from __future__ import annotations

import ctypes
import os
import re
import stat
import subprocess
import time
import unicodedata
import uuid
import winreg
from collections.abc import Callable, Iterator
from ctypes import wintypes
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import quote_plus

from caret import apps, memory
from caret.apps import resolve_app, similar
from caret.sites import ADDRESS, BROWSER, BROWSERS, EVERYDAY, ONLINE, SITES, everyday, site, spelled


@dataclass(frozen=True)
class Done:
    message: str
    undo: Callable[[], None] | None = None


@dataclass(frozen=True)
class Plan:
    """Something Caret can do. `approve` says why the user must agree first, and is empty when they need not."""

    summary: str
    run: Callable[[], Done]
    detail: str = ""
    approve: str = ""
    finishes: bool = True  # False when this only gets to the right place, such as a settings page
    opens: str = ""  # the app or page whose window comes up, so a later step can work in it
    browser: str = ""  # the browser the request named


@dataclass(frozen=True)
class Question:
    """Several items share a name. `name` is the part of the request to replace with the chosen path."""

    text: str
    options: tuple[str, ...]
    name: str
    again: str = ""  # or the whole request, with {} for the choice
    kind: str = ""  # the everyday word this settles, such as "email", which is worth remembering
    browser: str = ""


class ActionError(Exception):
    """The action was refused or failed. The message is safe to show."""


class NotFound(ActionError):
    pass


# Folders ---------------------------------------------------------------------

_KNOWN = {
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B", "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "music": "4BD8D571-6D19-48D3-BE97-422220080E43", "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}


def personal_folders() -> dict[str, Path]:
    """Asks Windows, because OneDrive and users can move these."""
    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    shell32.SHGetKnownFolderPath.argtypes = [ctypes.c_char_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    found = {}
    for name, guid in _KNOWN.items():
        pointer = ctypes.c_void_p()
        if shell32.SHGetKnownFolderPath(uuid.UUID(guid).bytes_le, 0, None, ctypes.byref(pointer)) == 0 and pointer.value:
            path = Path(ctypes.wstring_at(pointer.value))
            if path.is_dir():
                found[name] = path
        ole32.CoTaskMemFree(pointer)
    return found


def _known(text: str, folders: dict[str, Path]) -> Path | None:
    name = re.sub(r"^(?:my|the)\s+|\s+folder$", "", text.strip().casefold())
    return folders.get(name) or folders.get(name + "s")


def _inside(path: Path, folders: dict[str, Path]) -> bool:
    """True when the real location, after following any links, is within a personal folder."""
    real = os.path.normcase(os.path.realpath(path))
    return any(real.startswith(os.path.normcase(os.path.realpath(folder)) + os.sep) for folder in folders.values())


def _find(name: str, roots: list[Path], *, folder: bool = False, limit: int = 60_000, seconds: float = 6) -> list[Path]:
    """Files (or folders) with this name, with or without the extension. Exact names win."""
    wanted, exact, loose = name.casefold(), [], []
    for entry, is_folder in _entries(roots, limit, seconds):
        if is_folder == folder:
            if entry.name.casefold() == wanted:
                exact.append(Path(entry.path))
            elif not folder and Path(entry.name).stem.casefold() == wanted:
                loose.append(Path(entry.path))
    return exact or loose


def _entries(roots: list[Path], limit: int, seconds: float, deepest: int = 99) -> Iterator[tuple[os.DirEntry, bool]]:
    """Everything in these folders that isn't hidden or a link, nearest first, and whether it's a folder."""
    waiting, seen, deadline = [(root, 1) for root in roots], 0, time.monotonic() + seconds
    while waiting:
        place, depth = waiting.pop(0)
        try:
            entries = list(os.scandir(place))
        except OSError:
            continue
        for entry in entries:
            seen += 1
            if seen > limit or time.monotonic() > deadline:
                raise ActionError("There are too many files to search. Say which folder it's in.")
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            hidden = info.st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM)
            if hidden or info.st_reparse_tag in (stat.IO_REPARSE_TAG_SYMLINK, stat.IO_REPARSE_TAG_MOUNT_POINT):
                continue
            is_folder = entry.is_dir(follow_symlinks=False)
            if is_folder and depth < deepest:
                waiting.append((Path(entry.path), depth + 1))
            yield entry, is_folder


# Words that say where something is or what to do with it, and not what it's called.
_NO_NAME = set("open launch start run show find get bring pull up view see read look go at it its this that these those the a an my our me i please just now in on from of to inside within into is are was mean meant "
               "want need one file files folder folders document explorer window here there pc computer laptop screen called named saved located yes no latest newest recent most last".split())


def name_words(text: str) -> list[str]:
    """What something is called, without the words around it: "in downloads open my resume" is about "resume"."""
    words = [_plain(word) for word in re.findall(r"[\w'’]+", text)]
    return [word for word in words if word and word not in _NO_NAME and word not in _KNOWN and word != "download"]


def called(name: str, words: list[str]) -> bool:
    """Whether a name holds every one of these words, so "anupams resume" finds "Anupam_s_Resume.pdf" but "word" doesn't find "passwords"."""
    parts = [_plain(part) for part in re.findall(r"[^\W\d_]?[^\W\d_A-Z]+|[A-Z]+(?![a-z])|\d+", name)]
    whole, starts = "".join(parts), {sum(map(len, parts[:index])) for index in range(len(parts))}

    def holds(word: str) -> bool:
        return len(word) > 2 and any(whole.startswith(word, start) for start in starts) or word in parts or (len(word) > 5 and word in whole)
    return bool(words) and all(holds(word) or (len(word) > 3 and word.endswith("s") and holds(word[:-1])) for word in words)


def files_called(text: str, folders: dict[str, Path], here: Path | None = None) -> tuple[list[Path], bool]:
    """Files, or else folders, that could be the one meant, and whether they are where the user is looking or said to look.

    Programs are left out, because Caret doesn't run them.
    """
    words = name_words(text)
    if not words:
        return [], False
    said = [folders[name] for word in re.findall(r"\w+", text.casefold()) if (name := "downloads" if word == "download" else word) in folders]

    def look(roots: list[Path], deepest: int) -> list[Path]:
        files, inside = [], []
        try:
            for entry, is_folder in _entries(roots, 60_000, 1.5, deepest):
                if called(entry.name, words) and Path(entry.name).suffix.casefold() not in _PROGRAMS:
                    (inside if is_folder else files).append(Path(entry.path))
        except ActionError:  # too many to look at. The nearest ones came first
            pass
        found = sorted(files or inside, key=lambda path: path.stat().st_mtime, reverse=True)
        if re.search(r"\b(?:latest|newest|most recent)\b", text, re.IGNORECASE):
            return found[:1]
        exact = [path for path in found if _plain(path.stem) == "".join(words)]
        return exact if len(exact) == 1 else found
    if here and not said and (found := look([here], 1)):
        return found, True
    if said and (found := look(said, 3)):
        return found, True
    found = look(list(folders.values()), 3)
    return found, len(found) == 1 and not said and _plain(found[0].stem) == "".join(words)


def _plain(text: str) -> str:
    """Letters and digits only, without accents, so "Résumé" is "resume"."""
    return "".join(letter for letter in unicodedata.normalize("NFKD", text.casefold()) if letter.isalnum())


# Understanding the request ---------------------------------------------------

_PLACE = r"(?:my |the )?(?:desktop|documents?|downloads?|pictures|music|videos)(?: folder)?"
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", re.IGNORECASE)
_PROGRAMS = {".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msix", ".appx", ".scr", ".hta",
             ".reg", ".lnk", ".url", ".jar", ".py", ".pyw", ".cpl", ".msc", ".pif", ".inf", ".iso", ".img", ".vhd", ".vhdx", ".chm", ".application",
             ".settingcontent-ms", ".library-ms", ".search-ms", ".appinstaller", ".gadget", ".xll"}

_OPEN = r"(?:open|launch|start|run|go to|visit|show(?: me)?|pull up|bring up|fire up|take me to|switch to)(?: up)?(?: my| the| a| an)?"
_GO = r"(?:open|launch|start|run|go to|visit|show(?: me)?|pull up|bring up|fire up|take me to|switch to|check|read|see|view|look at|use|get(?: me)?(?: to)?|play|listen to|put on|i need|i want|what['’]?s (?:on|in|new in)|(?:do i have |are there )?any new)(?: up)?(?: my| the| a| an| some)?"
_SEARCHES = {"youtube": "youtube.com/results?search_query=", "google": "google.com/search?q=", "wikipedia": "wikipedia.org/w/index.php?search=",
             "amazon": "amazon.com/s?k=", "github": "github.com/search?q=", "reddit": "reddit.com/search/?q="}


def plan(request: str, folders: dict[str, Path] | None = None, part: bool = False) -> Plan | Question | None:
    """What a request would do, a question when it could mean several things, or None when it isn't a built-in job.

    `part` means this came from a bigger request, where a bare name such as "excel" is not a request to open it.
    """
    text = " ".join(request.split())
    text = re.sub(r"^(?:(?:hey|ok|caret|please|just|can you|could you|would you|i want to|i need to|i'd like to|let's),? )*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(?:,? (?:please|pls|plz|for me|now|thanks))*[.!?]*$", "", text, flags=re.IGNORECASE)
    folders = personal_folders() if folders is None else folders

    def match(pattern: str) -> tuple[str, ...] | None:
        found = re.fullmatch(pattern, text, re.IGNORECASE)
        return tuple(part or "" for part in found.groups()) if found else None

    if opening := _go(text, folders, part):
        return opening
    if setting := _setting(text) or _quick(text):
        return setting
    if found := match(r"rename (?:the )?(?:file |folder )?(.+) (?:to|as) (.+)"):
        return _whole(found) and _rename(*found, folders)
    if found := match(r"(move|copy|put) (?:the )?(?:file |folder )?([^\"“].*) (?:to|into|in) (.+)"):
        return _whole(found) and _transfer(*found, folders)
    if found := match(r"(?:delete|recycle|bin|get rid of) (?:the )?(?:file |folder )?(.+)"):
        return _whole(found) and _delete(found[0], folders)
    if found := match(rf"(?:create|make|add) (?:a |an )?(?:new )?folders? (?:called |named )?(.+?)(?: (?:in|on|inside) ({_PLACE}))?"):
        return _whole(found) and _new_folder(*found, folders)
    if found := match(rf"(?:write|save|put) [\"“](.+)[\"”] (?:to|in|into|as) (?:a (?:new )?(?:file|note) (?:called |named )?)?(.+?)(?: (?:in|on) ({_PLACE}))?"):
        return _whole(found[1:]) and _new_note(*found, folders)
    in_browser = rf"(?: (?:in|on|with|using) ({BROWSER}))?"
    if found := match(rf"search ({'|'.join(_SEARCHES)})(?:\.\w+)? for (.+?){in_browser}"):
        return _whole(found) and _search_site(*found)
    if found := match(rf"search (?:for )?(.+?) on ({'|'.join(_SEARCHES)}){in_browser}"):
        return _whole(found) and _search_site(found[1], found[0], found[2])
    if found := match(r"(?:search (?:the )?(?:web|internet|online) for|look up|google) (.+)"):
        if not text.casefold().startswith("google"):
            return _whole(found) and web_search(_bare(found[0]))
        if not _by_name(text, folders):  # "google maps" is a site, not a search
            return _whole(found) and _search_site("google", found[0], "")
    if found := match(rf"(?:search|look up)(?: for)? (.+) (?:in|on|with|using) (?:the )?({BROWSER})"):
        return _whole(found) and _search_site("google", *found)
    if found := match(r"(?:get |show me |find )?directions (?:to|for) (.+)"):
        return _whole(found) and _browse("google.com/maps/dir/?api=1&destination=" + quote_plus(_bare(found[0])), "Google Maps", "")
    if found := match(r"(?:find|show|search for|look up)(?: me)? (.+) (?:on|in|with|using) (?:google )?maps"):
        return _whole(found) and _browse("google.com/maps/search/" + quote_plus(_bare(found[0])), "Google Maps", "")
    if match(r"translate (.+) (?:in)?to \w+"):
        return _whole((text,)) and _search_site("google", text, "")
    if found := match(r"(?:watch|play|find|show)(?: me)?(?: some| a)? (?:videos?|clips?) (?:of|about|on|for) (.+)"):
        return _whole(found) and _search_site("youtube", found[0], "")
    if found := match(r"(?:find|show me|where is|where's|locate) (?:the )?(?:file )?(.+)"):
        if job := _whole(found) and _show(found[0], folders):
            return job
    if found := match(rf"{_OPEN} (.+)"):
        if job := _whole(found) and (_open(found[0], folders) or _everyday(_bare(found[0]), "") or _suggest(found[0])):
            return job
    if not part and (found := match(r"(?:(?:i (?:want|need)|watch|check|use|get me|give me)(?: my| the| a| an)? )?(.+)")):
        if job := _by_name(_bare(found[0]), folders) or _everyday(_bare(found[0]), ""):
            return job
    fixed = spelled(text)
    return plan(fixed, folders, part) if fixed != text else None


def _go(text: str, folders: dict[str, Path], part: bool) -> Plan | Question | None:
    """Opens something by name, perhaps in a named browser. The user's notes come first, and what the request itself names always wins."""
    name = browser = ""
    for pattern, order in (
        (rf"(?:open|launch|start|go to|switch to|use|in|on|with|using) (?:up )?(?:the )?({BROWSER})(?: browser)?,?(?: and then| and| then| to)? {_GO} (.+)", (2, 1)),
        (rf"{_GO} (.+) (?:in|on|with|using) (?:the )?({BROWSER})(?: browser)?", (1, 2)),
        *(() if part else ((rf"(.+?)(?: in| on)? ({BROWSER})", (1, 2)), (rf"({BROWSER}) (.+)", (2, 1)))),
        (rf"(?:open|launch|start) (?:up )?(?:the )?(?:browser|web browser),? (?:and then|and|then|to) {_GO} (.+)", (1, 0)),
        (rf"{_GO} (.+)", (1, 0)),
        *(() if part else ((r"(?:my )?(.+)", (1, 0)),)),
    ):
        if found := re.fullmatch(pattern, text, re.IGNORECASE):
            name, browser = _bare(found[order[0]]), (found[order[1]] if order[1] else "")
            break
    if not name or not _whole((name,)):
        return None
    note = memory.about(name)
    saved = note.means if note else None
    if browser:
        if saved and (address := saved.address or site(saved.title)[1]):
            return _browse(address, saved.title, browser)
        return _website(name, browser) or _everyday(name, browser)
    if saved and saved.address:
        return _browse(saved.address, saved.title, saved.browser)
    if saved and (app := resolve_app(saved.title)):
        return Plan(f"Open {app.name}", lambda: _start(app.target, app.name), opens=app.name)
    kind = everyday(name)
    job = None
    if kind == "music" and re.match(r"(?:play|listen to|put on)\b", text, re.IGNORECASE):  # the folder called Music can't play itself
        app = resolve_app("music player")
        job = Plan(f"Open {app.name}", lambda: _start(app.target, app.name), opens=app.name) if app else _everyday(name, "")
    elif note or (kind and not re.match(r"(?:open|launch|start)\b", text, re.IGNORECASE)):
        job = _by_name(name, folders) or _everyday(name, "")
    return _say_unused(note, job) if note and isinstance(job, Plan) else job


def _say_unused(note: memory.Note, job: Plan) -> Plan:
    """Tells the user why something else opened than what their note says, such as after removing the app."""
    if not note.problem:
        return job

    def run() -> Done:
        done = job.run()
        return replace(done, message=f"{done.message} I couldn't use your note about “{note.name}”: {note.problem}")

    return replace(job, run=run)


def _everyday(name: str, browser: str) -> Plan | Question | None:
    """The website for an everyday word, or a question when people use different ones."""
    services = EVERYDAY.get(kind := everyday(name), ("", ()))[1]
    if not services:
        return None
    if not browser:  # apps on this PC come first
        services = tuple(dict.fromkeys([*[app for app in apps.allowed_names() if re.search(rf"\b{re.escape(name)}\b", app, re.IGNORECASE)][:3], *services]))
    if len(services) == 1:
        return _browse(site(services[0])[1], services[0], browser)
    where = f" in {browser}" if browser else ""
    text = {"music": "Where do you listen to music?", "photos": "Where are your photos?", "notes": "Where are your notes?", "chat": "Which chat app do you use?"}.get(kind, f"Which {kind} do you use?")
    return Question(text, services, name, f"open {{}}{where}", kind, browser)


def _whole(parts: tuple[str, ...]) -> bool | None:
    """None when an unquoted name looks like a second instruction, such as "b.txt and email it to Sam"."""
    unsure = any(part[:1] not in "\"“'" and re.search(r"\b(?:and|then)\b|[,;]", part, re.IGNORECASE) for part in parts if part)
    return None if unsure else True


def _bare(text: str) -> str:
    return text.strip().strip("\"“”'").strip()


def _new_name(text: str) -> str:
    name = _bare(text)
    if not name or len(name) > 200 or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name.endswith((".", " ")) or _RESERVED.fullmatch(name):
        raise ActionError(f"Windows doesn't allow the name “{name}”.")
    return name


def _locate(text: str, folders: dict[str, Path], *, either: bool = True) -> Path | Question:
    """The one existing file or folder that is meant."""
    roots, name = list(folders.values()), text
    if place := re.fullmatch(rf"(.+?) (?:in|on|from) ({_PLACE})", text, re.IGNORECASE):
        if folder := _known(place[2], folders):
            name, roots = place[1], [folder]
    name = _bare(name)
    if "\\" in name or "/" in name:
        path = Path(name)
        if not path.is_absolute() or not path.exists() or not _inside(path, folders):
            raise ActionError("Caret only works with files in your personal folders, such as Documents and Downloads.")
        return path
    found = _find(name, roots) or (_find(name, roots, folder=True) if either else [])
    if not found:
        raise NotFound(f"I couldn't find “{name}” in your personal folders.")
    if len(found) > 1:
        return Question(f"I found {len(found)} items called “{name}”. Which one?", tuple(str(path) for path in found[:8]), name)
    if not _inside(found[0], folders):
        raise ActionError("That item isn't really in your personal folders, so Caret won't touch it.")
    return found[0]


def _target_folder(text: str, folders: dict[str, Path]) -> Path | Question:
    if known := _known(text, folders):
        return known
    name = re.sub(r"^(?:my|the)\s+|\s+folder$", "", _bare(text), flags=re.IGNORECASE)
    if "\\" in name:
        if not Path(name).is_dir() or not _inside(Path(name), folders):
            raise ActionError("Caret only works with files in your personal folders, such as Documents and Downloads.")
        return Path(name)
    found = _find(_bare(text), list(folders.values()), folder=True) or _find(name, list(folders.values()), folder=True)
    if not found:
        raise NotFound(f"I couldn't find a folder called “{name}”.")
    if len(found) > 1:
        return Question(f"I found {len(found)} folders called “{name}”. Which one?", tuple(str(path) for path in found[:8]), name)
    return found[0]


# File actions ----------------------------------------------------------------


def _rename(old: str, new: str, folders: dict[str, Path]) -> Plan | Question:
    source = _locate(old, folders)
    if isinstance(source, Question):
        return source
    name = _new_name(new)
    if source.is_file() and not Path(name).suffix:
        name += source.suffix
    target = source.with_name(name)
    changed = source.is_file() and target.suffix.casefold() != source.suffix.casefold()
    if changed and target.suffix.casefold() in _PROGRAMS:
        raise ActionError("Caret won't turn a file into a program.")
    return _move_plan(source, target, f"Rename {source.name} to {name}", "This changes the file type, and it may stop opening." if changed else "")


def _transfer(verb: str, what: str, where: str, folders: dict[str, Path]) -> Plan | Question:
    source = _locate(what, folders)
    if isinstance(source, Question):
        return source
    folder = _target_folder(where, folders)
    if isinstance(folder, Question):
        return folder
    target = folder / source.name
    if source.is_dir() and (folder == source or source in folder.parents):
        raise ActionError("A folder can't go inside itself.")
    if verb.casefold() != "copy":
        return _move_plan(source, target, f"Move {source.name} to {folder.name}")
    if source.is_dir():
        raise ActionError("Caret can't copy whole folders yet.")
    _free(target)
    before = _identity(source)

    def run() -> Done:
        _same(source, before)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if not kernel32.CopyFileW(ctypes.c_wchar_p(str(source)), ctypes.c_wchar_p(str(target)), True):  # True = fail if it exists
            raise ActionError(_reason(ctypes.get_last_error()))
        made = _identity(target)
        return Done(f"Copied {source.name} to {folder.name}.", lambda: _recycle(target, made))

    return Plan(f"Copy {source.name} to {folder.name}", run, f"From {source.parent}")


def _move_plan(source: Path, target: Path, summary: str, approve: str = "") -> Plan:
    same_item = os.path.normcase(source) == os.path.normcase(target)  # only the capitals change
    if source == target:
        raise ActionError(f"{source.name} is already there.")
    if not same_item:
        _free(target)
    before = _identity(source)

    def run() -> Done:
        _same(source, before)
        _move(source, target)
        return Done(f"{summary.replace('Rename', 'Renamed', 1).replace('Move', 'Moved', 1)}.", lambda: _move(target, source))

    return Plan(summary, run, f"In {source.parent}", approve)


def _delete(what: str, folders: dict[str, Path]) -> Plan | Question:
    source = _locate(what, folders)
    if isinstance(source, Question):
        return source
    if any(source == folder for folder in folders.values()):
        raise ActionError("Caret won't delete a main folder.")
    before = _identity(source)

    def run() -> Done:
        _recycle(source, before)
        return Done(f"Moved {source.name} to the Recycle Bin. You can restore it from there.")

    kind = "folder and everything in it" if source.is_dir() else "file"
    return Plan(f"Move {source.name} to the Recycle Bin", run, f"In {source.parent}", f"This removes the {kind}.")


def _new_folder(name: str, where: str, folders: dict[str, Path]) -> Plan:
    parent = _known(where, folders) if where else folders.get("documents")
    if parent is None:
        raise ActionError("I couldn't find that folder.")
    target = parent / _new_name(name)
    _free(target)

    def run() -> Done:
        try:
            target.mkdir()
        except OSError as error:
            raise ActionError(_reason(error.winerror)) from error
        return Done(f"Created {target.name} in {parent.name}.", target.rmdir)

    return Plan(f"Create a folder called {target.name} in {parent.name}", run)


def _new_note(text: str, name: str, where: str, folders: dict[str, Path]) -> Plan:
    parent = _known(where, folders) if where else folders.get("documents")
    if parent is None:
        raise ActionError("I couldn't find that folder.")
    name = _new_name(name)
    if not Path(name).suffix:
        name += ".txt"
    if Path(name).suffix.casefold() not in {".txt", ".md", ".csv"}:
        raise ActionError("Caret can only write text files (.txt, .md or .csv) this way.")
    target = parent / name
    _free(target)

    def run() -> Done:
        try:
            with open(target, "x", encoding="utf-8") as file:
                file.write(text + "\n")
        except OSError as error:
            raise ActionError(_reason(error.winerror)) from error
        made = _identity(target)
        return Done(f"Saved {name} in {parent.name}.", lambda: _recycle(target, made))

    return Plan(f"Write a new file called {name} in {parent.name}", run, text)


def _show(what: str, folders: dict[str, Path]) -> Plan | Question | None:
    if "." not in what and _bare(what) == what:
        return None  # "find a good pizza place" is not a file
    source = _locate(what, folders)
    if isinstance(source, Question):
        return source

    def run() -> Done:
        _not_never("explorer.exe")
        subprocess.Popen(f'explorer.exe /select,"{source}"')  # a Windows path cannot contain a quote
        return Done(f"{source.name} is in {source.parent}.")

    return Plan(f"Show {source.name} in File Explorer", run, str(source.parent))


def _open(what: str, folders: dict[str, Path]) -> Plan | Question | None:
    name = _bare(what)
    if job := _by_name(name, folders):
        return job
    if re.search(r"\.\w{2,5}(?: |$)", name) or "\\" in name:
        source = _locate(what, folders, either=False)
        if isinstance(source, Question):
            return source
        if source.suffix.casefold() in _PROGRAMS:
            raise ActionError("Caret doesn't run programs or scripts from your files. Open it yourself if you trust it.")
        return Plan(f"Open {source.name}", lambda: _start(str(source), source.name), f"In {source.parent}", opens=source.stem)
    return None


def _by_name(name: str, folders: dict[str, Path]) -> Plan | None:
    """A main folder, address, app or site called this."""
    if folder := _known(name, folders):
        return Plan(f"Open {folder.name}", lambda: _start(str(folder), folder.name), opens=folder.name)
    if ADDRESS.fullmatch(name):
        return _website(name)
    short = re.sub(r"^(?:the )|(?: app)$", "", name, flags=re.IGNORECASE)
    app = resolve_app(short)
    if app is None or app.name.casefold() != name.casefold():  # "google" is the site, not Google Chrome
        if page := _website(name):
            return page
    if app:
        return Plan(f"Open {app.name}", lambda: _start(app.target, app.name), opens=app.name)
    known = re.sub(r"^microsoft | (?:app|online|web)$", "", name.casefold())
    if known not in ONLINE:
        return None
    title, address = site(known)
    online = _browse(address, title, "")

    def run() -> Done:
        online.run()
        return Done(f"{title} isn't installed, so I opened it on the web.")

    return replace(online, summary=f"Open {title} on the web", run=run)


def _suggest(what: str) -> Question | None:
    """For a misspelt name, or one that several apps share. Longer phrases are left to the language model."""
    name = _bare(what)
    if len(name.split()) > 3 or not (near := similar(name, [site(known)[0] for known in (*SITES, *ONLINE) if len(known) > 1])):
        return None
    return Question(f"I don't know “{name}”. Did you mean one of these?", tuple(near), name)


def _website(what: str, browser: str = "") -> Plan | None:
    """A site by its address or well-known name, in the browser asked for or the usual one."""
    name = _bare(what)
    address = name if ADDRESS.fullmatch(name) else SITES.get(re.sub(r"^the | website$", "", name.casefold())) or (site(name)[1] if browser or name.casefold() not in ONLINE else "")
    return _browse(address, address, browser) if address else None


def _search_site(site: str, words: str, browser: str) -> Plan:
    return _browse(_SEARCHES[site.casefold()] + quote_plus(_bare(words)), SITES[site.casefold()], browser)


def web_search(words: str) -> Plan:
    """Shows Google's AI Mode in the browser for the user to read. Caret doesn't read it."""
    return _browse("google.com/search?udm=50&q=" + quote_plus(words), "web search", "")


def _browse(address: str, name: str, browser: str) -> Plan:
    address = address if "://" in address else f"https://{address}"
    opens = name if "." in name else address.split("/")[2]
    if not browser:
        note = memory.about("browser")
        program = BROWSERS.get(note.means.title.casefold()) if note and note.means else None
        job = Plan(f"Open {name} in your browser", lambda: _start(program, name, address) if program else _start(address, name), address, opens=opens)
        return _say_unused(note, job) if note else job
    name_in = f"{name} in {browser.title()}"
    return Plan(f"Open {name_in}", lambda: _start(BROWSERS[browser.casefold()], name_in, address), address, opens=opens, browser=browser)


# Sound and screenshots -------------------------------------------------------

_SOUND = r"(?:it|this|that|the (?:volume|sound|music)|volume|sound)"


def _quick(text: str) -> Plan | None:
    for way, other, words in (
        ("up", "down", rf"(?:make {_SOUND} )?louder|(?:turn|crank) {_SOUND} up|turn up {_SOUND}|volume up|(?:raise|increase) (?:the )?volume"),
        ("down", "up", rf"(?:make {_SOUND} )?quieter|turn {_SOUND} down|turn down {_SOUND}|volume down|(?:lower|reduce|decrease) (?:the )?volume"),
    ):
        if re.fullmatch(words, text, re.IGNORECASE):
            return Plan(f"Turn the volume {way}", lambda: _volume(way, other))
    if re.fullmatch(r"(?:un)?mute(?: (?:it|this|my pc|(?:the )?(?:sound|volume)))?", text, re.IGNORECASE):
        return Plan("Switch mute on or off", lambda: _press_volume("mute") or Done("Switched mute on or off."))
    if re.fullmatch(r"(?:(?:take|grab|get|make) )?(?:a |the )?(?:screen ?shot|screen ?grab|snip)(?: of (?:this|the screen|my screen))?|screen ?shot this", text, re.IGNORECASE):
        return Plan("Take a screenshot", lambda: _start("ms-screenclip:", "the screenshot tool") and Done("Drag over the part of the screen you want. It's copied when you let go."), finishes=False)
    return None


def _volume(way: str, other: str) -> Done:
    _press_volume(way)
    return Done(f"Turned the volume {way} by about 10%.", lambda: _press_volume(other))


def _press_volume(key: str) -> None:
    code = {"mute": 0xAD, "down": 0xAE, "up": 0xAF}[key]
    for _ in range(1 if key == "mute" else 5):  # Windows moves the volume 2% per press
        ctypes.windll.user32.keybd_event(code, 0, 0, None)
        ctypes.windll.user32.keybd_event(code, 0, 2, None)


# Settings --------------------------------------------------------------------

PAGES = {
    "Background (wallpaper)": ("ms-settings:personalization-background", r"(?:desktop )?(?:wallpaper|background)"),
    "Bluetooth": ("ms-settings:bluetooth", r"bluetooth"),
    "Wi-Fi": ("ms-settings:network-wifi", r"wi-?fi"),
    "Windows Update": ("ms-settings:windowsupdate", r"(?:windows |system |pc )?updates?"),
    "Display (brightness, scale, resolution)": ("ms-settings:display", r"(?:display|screen|brightness|screen resolution|text size)"),
    "Night light": ("ms-settings:nightlight", r"night light"),
    "Sound (volume, speakers, microphone)": ("ms-settings:sound", r"(?:sound|audio|volume|speakers?|microphone)"),
    "Notifications and do not disturb": ("ms-settings:notifications", r"(?:notifications?|do not disturb)"),
    "Battery and power": ("ms-settings:powersleep", r"(?:battery|power|sleep)"),
    "Storage": ("ms-settings:storagesense", r"(?:storage|disk space)"),
    "Installed apps (uninstall)": ("ms-settings:appsfeatures", r"installed apps"),
    "Default apps": ("ms-settings:defaultapps", r"default (?:apps|browser)"),
    "Startup apps": ("ms-settings:startupapps", r"startup apps"),
    "Date and time": ("ms-settings:dateandtime", r"(?:date and time|date|time ?zone|clock)"),
    "Language and keyboard": ("ms-settings:regionlanguage", r"(?:language|keyboard)"),
    "Mouse": ("ms-settings:mousetouchpad", r"mouse"),
    "Printers and scanners": ("ms-settings:printers", r"(?:printers?|scanners?)"),
    "VPN": ("ms-settings:network-vpn", r"vpn"),
    "Taskbar": ("ms-settings:taskbar", r"taskbar"),
    "Accessibility": ("ms-settings:easeofaccess", r"accessibility"),
}
DARK, LIGHT, OTHER = "Turn on dark mode", "Turn on light mode", "Something else, not a Windows setting"


def _setting(text: str) -> Plan | None:
    if re.fullmatch(r"(?:(?:turn|switch) on|enable|use|switch to|change to|set) (?:the )?dark (?:mode|theme)(?: (?:in|on|for) (?:windows|my (?:pc|computer|laptop)))?", text, re.IGNORECASE):
        return _theme(dark=True)
    if re.fullmatch(r"(?:(?:turn|switch) off|disable) (?:the )?dark (?:mode|theme)|(?:(?:turn|switch) on|enable|use|switch to|change to) (?:the )?light (?:mode|theme)", text, re.IGNORECASE):
        return _theme(dark=False)
    for name, (_, words) in PAGES.items():
        if re.fullmatch(rf"(?:(?:turn|switch) (?:on|off)|open|show|go to|change|adjust|check(?: for)?|set) (?:my |the )?{words}(?: settings?)?", text, re.IGNORECASE):
            return _page(name, finishes=bool(re.match(r"(?:open|show|go to|check)\b", text, re.IGNORECASE)))
    return None


def plan_with_model(model, request: str) -> Plan | None:
    """For settings asked in other words, such as "my eyes hurt, make the screen dark"."""
    options = [DARK, LIGHT, *PAGES, OTHER]
    odds = model.ask({"request": request}, "Which Windows setting is this request about? Choose something else if it is not clearly about one of these settings.", options)
    best = max(range(len(odds)), key=odds.__getitem__)
    if options[best] == OTHER or odds[best] < 0.5:  # these limits come from benchmarks/settings.py
        return None
    guess = "This is Caret's best guess at what you mean." if odds[best] < 0.9 else ""
    if options[best] not in (DARK, LIGHT):
        return replace(_page(options[best]), approve=guess)
    # Opening a page is harmless, but this changes something, so leave "don't" and two-part requests alone.
    if re.search(r"\b(?:and|then|not|never|without)\b|n['’]t\b|;", request, re.IGNORECASE):
        return None
    return replace(_theme(options[best] == DARK), approve=guess)


def _page(name: str, finishes: bool = False) -> Plan:
    title = name.split(" (")[0]
    return Plan(f"Open {title} settings", lambda: _start(PAGES[name][0], f"{title} settings"), finishes=finishes, opens="Settings")


_THEME = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _theme(dark: bool) -> Plan:
    mode = "dark" if dark else "light"

    def run() -> Done:
        before = _read_theme()
        wanted = dict.fromkeys(before, 0 if dark else 1)
        _write_theme(wanted)
        if _read_theme() != wanted:
            raise ActionError("Windows didn't keep that change. Your PC may be managed by an organization.")
        return Done(f"Windows is now in {mode} mode.", lambda: _write_theme(before))

    return Plan(f"Turn on {mode} mode", run, "For Windows and your apps")


def _read_theme() -> dict[str, int]:
    found = {"AppsUseLightTheme": 1, "SystemUsesLightTheme": 1}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME) as key:
            for name in found:
                try:
                    found[name] = int(winreg.QueryValueEx(key, name)[0])
                except FileNotFoundError:
                    pass
    except FileNotFoundError:
        pass
    return found


def _write_theme(values: dict[str, int]) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _THEME, 0, winreg.KEY_SET_VALUE) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
    # Tell open windows to redraw, as Settings does.
    ctypes.windll.user32.SendMessageTimeoutW(wintypes.HWND(0xFFFF), 0x001A, wintypes.WPARAM(0), ctypes.c_wchar_p("ImmersiveColorSet"), 0x0002, 200, None)


# Windows calls ---------------------------------------------------------------


def _not_never(target: str) -> None:
    if name := apps.never(apps.opens_in(target)):
        raise ActionError(apps.NEVER.format(name))


def _start(target: str, name: str, arguments: str = "") -> Done:
    _not_never(target)
    try:
        os.startfile(target, arguments=arguments)
    except OSError as error:
        raise ActionError(f"Windows couldn't open {name}.") from error
    return Done(f"Opened {name}.")


def _identity(path: Path) -> tuple[int, int, int]:
    info = os.stat(path, follow_symlinks=False)
    return info.st_ino, info.st_size, info.st_mtime_ns


def _same(path: Path, before: tuple[int, int, int]) -> None:
    """What was shown for approval must be what gets changed."""
    try:
        now = _identity(path)
    except OSError as error:
        raise ActionError(f"{path.name} isn't there any more.") from error
    if now != before:
        raise ActionError(f"{path.name} changed since you were asked, so nothing was done.")


def _free(target: Path) -> None:
    if os.path.lexists(target):
        raise ActionError(f"There's already a {target.name} in {target.parent.name}, and Caret won't replace it.")


def _move(source: Path, target: Path) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # 2 = allow another drive. Without the replace flag, Windows refuses to overwrite.
    if not kernel32.MoveFileExW(ctypes.c_wchar_p(str(source)), ctypes.c_wchar_p(str(target)), 2):
        raise ActionError(_reason(ctypes.get_last_error()))


class _FileOperation(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_wchar_p), ("pTo", ctypes.c_wchar_p), ("fFlags", wintypes.WORD),
                ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]


def _recycle(path: Path, before: tuple[int, int, int]) -> None:
    _same(path, before)
    if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(path.anchor)) != 3:  # 3 = a fixed drive
        raise ActionError("That drive has no Recycle Bin, so Caret won't delete from it.")
    # Allow undo, no confirmation, silent, and warn rather than delete for good.
    names = ctypes.create_unicode_buffer(str(path) + "\0")  # the list of files ends with two empty characters
    operation = _FileOperation(None, 3, ctypes.cast(names, ctypes.c_wchar_p), None, 0x0040 | 0x0010 | 0x0004 | 0x4000, False, None, None)
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if result or operation.fAnyOperationsAborted or path.exists():
        raise ActionError(f"Windows couldn't move {path.name} to the Recycle Bin. It may be open in another app.")


def _reason(code: int | None) -> str:
    return {5: "Windows didn't allow that change.", 32: "That file is open in another app. Close it and try again.",
            80: "Something with that name is already there, so nothing was replaced.", 183: "Something with that name is already there, so nothing was replaced.",
            112: "The disk is full."}.get(code or 0, "Windows couldn't make that change.")
