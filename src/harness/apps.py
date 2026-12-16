"""Find an installed Windows app by name.

Freefall resolves ``open "Name"`` against the Mac's applications. On Windows
the same lookup is the Start menu, App Paths, and the uninstall list. A shell
or script host is never a match.
"""

from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass
from pathlib import Path

BLOCKED = {
    "powershell",
    "pwsh",
    "cmd",
    "wscript",
    "cscript",
    "rundll32",
    "reg",
    "regedit",
    "bash",
    "wsl",
    "conhost",
}
CONCEPTS = {
    "email": ("outlook", "thunderbird", "mail"),
    "mail": ("outlook", "thunderbird", "mail"),
    "inbox": ("outlook", "thunderbird", "mail"),
    "notes": ("notepad", "onenote"),
    "note": ("notepad", "onenote"),
    "browser": ("chrome", "msedge", "firefox", "brave"),
    "store": ("microsoft store", "store"),
    "msft": ("microsoft store", "store"),
}
_SKIP_NAME = re.compile(
    r"uninstall|readme|help|license|what's new|release notes|webview2",
    re.I,
)
_QUERY_SKIP = {
    "open",
    "launch",
    "start",
    "switch",
    "the",
    "app",
    "please",
    "check",
    "and",
    "for",
    "with",
    "from",
    "into",
    "this",
    "that",
    "window",
    "caret",
}
_CACHE: list[InstalledApp] | None = None


@dataclass(frozen=True)
class InstalledApp:
    name: str
    target: str
    kind: str

    @property
    def blocked(self) -> bool:
        return _blocked(self.name, self.target)


def load_apps(*, refresh: bool = False) -> list[InstalledApp]:
    global _CACHE
    if _CACHE is not None and not refresh:
        return _CACHE
    found: dict[str, InstalledApp] = {}
    for app in (*_shortcuts(), *_app_paths(), *_uninstall()):
        if not app.name or app.blocked or _SKIP_NAME.search(app.name):
            continue
        key = _label(app.name)
        current = found.get(key)
        if current is None or _rank(app) > _rank(current):
            found[key] = app
    _CACHE = list(found.values())
    return _CACHE


def resolve_app(query: str, apps: list[InstalledApp] | None = None) -> InstalledApp | None:
    ranked = search_apps(query, apps)
    if not ranked:
        return None
    best_score, best = ranked[0]
    if best_score < 70:
        return None
    for score, app in ranked[1:]:
        if score < 70 or _same_program(best, app):
            continue
        if score > best_score - 10:
            return None
        break
    return best


def _same_program(left: InstalledApp, right: InstalledApp) -> bool:
    a, b = _label(left.name), _label(right.name)
    if a and b and (a in b or b in a):
        return True
    return Path(left.target).stem.casefold() == Path(right.target).stem.casefold()


def search_apps(query: str, apps: list[InstalledApp] | None = None) -> list[tuple[int, InstalledApp]]:
    catalog = apps if apps is not None else load_apps()
    phrase = _label(query)
    terms = _terms(query)
    if phrase and phrase not in terms:
        terms = [phrase, *terms]
    ranked: list[tuple[int, InstalledApp]] = []
    for app in catalog:
        if app.blocked:
            continue
        score = _score(phrase, terms, app.name)
        if score:
            ranked.append((score, app))
    ranked.sort(key=lambda item: (-item[0], item[1].name.casefold()))
    return ranked


def app_from_request(request: str, apps: list[InstalledApp] | None = None) -> InstalledApp | None:
    """Pick an installed app when the sentence asks for one that is not open."""
    text = request.casefold()
    words = set(re.findall(r"[a-z0-9]+", text))
    explicit = bool(words & {"open", "launch", "start", "switch"})
    has_concept = bool(words & set(CONCEPTS))
    if not explicit and not has_concept:
        return None
    return resolve_app(request, apps)


def _terms(query: str) -> list[str]:
    terms: list[str] = []
    for word in re.findall(r"[a-z0-9]+", query.casefold()):
        if word in CONCEPTS:
            for alias in CONCEPTS[word]:
                if alias not in terms:
                    terms.append(alias)
            continue
        if len(word) >= 3 and word not in _QUERY_SKIP and word not in terms:
            terms.append(word)
    return terms


def _score(phrase: str, terms: list[str], name: str) -> int:
    label = _label(name)
    if not label:
        return 0
    if phrase and phrase == label:
        return 100
    score = 0
    parts = label.split()
    for term in terms:
        if term == label:
            score = max(score, 96)
        elif term in parts:
            score = max(score, 90)
        elif term in label:
            score = max(score, 72 + min(len(term), 12))
        elif len(label) >= 4 and label in term:
            score = max(score, 68)
    if phrase and len(label) >= 4 and (phrase in label or label in phrase):
        score = max(score, 80)
    return score


def _label(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold().replace(".exe", "")))


def _blocked(name: str, target: str) -> bool:
    label = _label(name)
    stem = Path(target).stem.casefold()
    if stem in BLOCKED or label in BLOCKED:
        return True
    return "powershell" in label or label == "command prompt" or "windows powershell" in label


def _rank(app: InstalledApp) -> int:
    return {"shortcut": 3, "app_path": 2, "uninstall": 1}.get(app.kind, 0)


def _shortcuts() -> list[InstalledApp]:
    roots = [
        os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
        os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
    ]
    found = []
    for root in roots:
        base = Path(root)
        if not base.is_dir():
            continue
        for path in base.rglob("*.lnk"):
            found.append(InstalledApp(path.stem, str(path), "shortcut"))
    return found


def _app_paths() -> list[InstalledApp]:
    found = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            key = winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths")
        except OSError:
            continue
        with key:
            for index in _key_count(key):
                try:
                    name = winreg.EnumKey(key, index)
                    sub = winreg.OpenKey(key, name)
                except OSError:
                    continue
                with sub:
                    target, _ = _default(sub)
                if target and Path(target).suffix.casefold() == ".exe":
                    found.append(InstalledApp(Path(name).stem, target, "app_path"))
    return found


def _uninstall() -> list[InstalledApp]:
    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    found = []
    for hive, path in roots:
        try:
            key = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with key:
            for index in _key_count(key):
                try:
                    sub = winreg.OpenKey(key, winreg.EnumKey(key, index))
                except OSError:
                    continue
                with sub:
                    name = _value(sub, "DisplayName")
                    icon = _value(sub, "DisplayIcon")
                target = (icon or "").split(",")[0].strip().strip('"')
                if name and target.casefold().endswith(".exe") and Path(target).is_file():
                    found.append(InstalledApp(name, target, "uninstall"))
    return found


def _key_count(key) -> range:
    try:
        count = winreg.QueryInfoKey(key)[0]
    except OSError:
        return range(0)
    return range(count)


def _default(key) -> tuple[str, int]:
    try:
        return winreg.QueryValueEx(key, "")
    except OSError:
        return "", 0


def _value(key, name: str) -> str:
    try:
        value, _ = winreg.QueryValueEx(key, name)
    except OSError:
        return ""
    return str(value or "")
