"""Which decision model Caret uses: the recommended one, or any other from Hugging Face.

Only .gguf model files are downloaded. Nothing in a repository is ever run.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from caret.picker import CLEAR, NEXT, PRESENT
from caret.runtime import HOME, LocalModel, ModelError

FOLDER = HOME / "models"
CHOSEN = HOME / "models.json"
SITE = "https://huggingface.co"


@dataclass(frozen=True)
class Source:
    """One exact file on Hugging Face. The revision and fingerprint stop it changing later."""

    repo: str
    revision: str
    file: str
    size: int
    sha256: str
    license: str = "not stated"

    @property
    def path(self) -> Path:
        if self == RECOMMENDED:
            return FOLDER / self.file
        return FOLDER / "added" / self.repo.replace("/", "--") / Path(self.file).name


RECOMMENDED = Source("mradermacher/OneJev1.6-4B-GGUF", "3465581343d8cbae3a63de5bb60629a5cd8387cb", "OneJev1.6-4B.Q4_K_M.gguf",
                     2708805024, "8a12b976e7d2ea60fb603720ce07e2ef5e85b9b8a2a5519cb0bf2cc72aacac8d", "apache-2.0")


@dataclass(frozen=True)
class Report:
    right: int
    total: int
    seconds: float

    @property
    def good(self) -> bool:
        return self.right >= self.total - 1


# Finding and downloading -----------------------------------------------------


def find(text: str) -> list[Source]:
    """Model files in a repository, best size first. Takes a link, `owner/name` or `owner/name:Q4_K_M`."""
    repo, wanted = parse(text)
    try:
        with urllib.request.urlopen(f"{SITE}/api/models/{repo}?blobs=true", timeout=30) as reply:
            info = json.load(reply)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403, 404):
            raise ModelError(f"Hugging Face has no public model called {repo}.") from error
        raise ModelError("Hugging Face isn't answering right now.") from error
    except (OSError, ValueError) as error:
        raise ModelError("Couldn't reach Hugging Face. Check your internet connection.") from error
    if info.get("gated"):
        raise ModelError(f"{repo} asks you to accept its terms on Hugging Face first. Caret can't download it.")
    terms = next((tag.split(":", 1)[1] for tag in info.get("tags", []) if tag.startswith("license:")), "not stated")
    found = []
    for item in info.get("siblings", []):
        name, stored = item.get("rfilename", ""), item.get("lfs") or {}
        # Skip image parts, and models split over several files.
        if not name.lower().endswith(".gguf") or "mmproj" in name.lower() or re.search(r"-\d{5}-of-\d{5}", name) or not stored.get("sha256"):
            continue
        if wanted and wanted.casefold() not in name.casefold():
            continue
        found.append(Source(info["id"], info["sha"], name, int(item["size"]), stored["sha256"], terms))
    if not found:
        raise ModelError(f"{repo} has no single .gguf model file{' matching ' + wanted if wanted else ''}. Look for a version of it with GGUF in the name.")
    order = ["q4_k_m", "q5_k_m", "q8_0", "q6_k", "q4_k_s"]
    return sorted(found, key=lambda source: (next((i for i, kind in enumerate(order) if kind in source.file.lower()), len(order)), source.size))


def parse(text: str) -> tuple[str, str]:
    text = text.strip()
    if "://" in text:
        link = urllib.parse.urlparse(text)
        if link.scheme != "https" or link.hostname not in ("huggingface.co", "hf.co"):
            raise ModelError("Use a link that starts with https://huggingface.co/.")
        parts = [urllib.parse.unquote(part) for part in link.path.split("/") if part]
        repo, wanted = "/".join(parts[:2]), parts[-1] if parts and parts[-1].lower().endswith(".gguf") else ""
    else:
        repo, _, wanted = text.partition(":")
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*", repo) or ".." in repo:
        raise ModelError("Write the model as owner/name, or paste its Hugging Face link.")
    return repo, wanted


def download(source: Source, progress: Callable[[int, int], None] = lambda done, size: None) -> Path:
    """Resumes if interrupted, and keeps the file only if its fingerprint matches."""
    target = source.path
    if target.is_file() and target.stat().st_size == source.size and fingerprint(target) == source.sha256:
        return target
    if source.size > _memory():
        raise ModelError("That model is bigger than this PC's memory. Pick a smaller one.")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.is_file() else 0
    if have > source.size:
        part.unlink()
        have = 0
    if shutil.disk_usage(target.parent).free < source.size - have + 1_000_000_000:
        raise ModelError("There isn't enough free disk space for that model.")
    if have < source.size:
        address = f"{SITE}/{source.repo}/resolve/{source.revision}/{urllib.parse.quote(source.file)}"
        try:
            with urllib.request.urlopen(urllib.request.Request(address, headers={"Range": f"bytes={have}-"} if have else {}), timeout=60) as reply:
                if have and reply.status != 206:
                    have = 0
                with open(part, "ab" if have else "wb") as file:
                    while block := reply.read(1 << 20):
                        have += len(block)
                        if have > source.size:
                            raise ModelError("That download didn't match what Hugging Face lists.")
                        file.write(block)
                        progress(have, source.size)
        except OSError as error:
            raise ModelError("The download stopped. Try again and it will carry on from here.") from error
    if have != source.size:
        raise ModelError("The download stopped early. Try again and it will carry on from here.")
    if fingerprint(part) != source.sha256:
        part.unlink()
        raise ModelError("The downloaded file didn't match its fingerprint, so it was deleted.")
    os.replace(part, target)
    return target


def fingerprint(path: Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


# Reading and checking --------------------------------------------------------


def interface(path: Path) -> str:
    """How to talk to a model, read from its file: "systemone" when it has a decision head, otherwise "letters"."""
    facts = read_facts(path)
    if any(key.endswith(".decision.type") for key in facts):
        return "systemone"
    if "<|im_start|>" in str(facts.get("tokenizer.chat_template", "")):
        return "letters"
    raise ModelError("Caret doesn't know how to use this kind of model. It works with System One models, and with Qwen-style ones that answer by letter.")


def read_facts(path: Path) -> dict:
    """The short facts at the start of a .gguf file. Long lists are skipped."""
    kinds = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
    facts: dict = {}
    try:
        with open(path, "rb") as file:
            def number(kind: str):
                return struct.unpack("<" + kind, file.read(struct.calcsize(kind)))[0]

            def text() -> str:
                length = number("Q")
                if length > 10_000_000:
                    raise ValueError("text too long")
                return file.read(length).decode("utf-8", "replace")

            def value(kind: int, depth: int = 0):
                if kind == 8:
                    return text()
                if kind != 9:
                    return number(kinds[kind])
                inner, count = number("I"), number("Q")
                if count > 5_000_000 or depth > 2:
                    raise ValueError("list too long")
                if inner in kinds:
                    file.seek(count * struct.calcsize(kinds[inner]), 1)
                else:
                    for _ in range(count):
                        value(inner, depth + 1)
                return None

            if file.read(4) != b"GGUF":
                raise ValueError("not a GGUF file")
            number("I"), number("Q")
            entries = number("Q")
            if entries > 10_000:
                raise ValueError("too many facts")
            for _ in range(entries):
                key = text()
                facts[key] = value(number("I"))
    except (OSError, ValueError, KeyError, struct.error) as error:
        raise ModelError("That isn't a model file Caret can read.") from error
    return facts


_NOTHING_YET = ["nothing yet"]
_CHECKS = [
    (NEXT, {"task": "Print this note", "window": "Notes", "done so far": ["Opened the File menu"]}, ('MenuItem "Open"', 'MenuItem "Print"', 'MenuItem "Exit"'), 1),
    (NEXT, {"task": "Check if my PC has updates", "window": "Settings", "done so far": _NOTHING_YET}, ('ListItem "Accounts"', 'ListItem "Bluetooth"', 'ListItem "Windows Update"'), 2),
    (NEXT, {"task": "Reply to this message", "window": "Mail", "done so far": _NOTHING_YET}, ('Button "Reply"', 'Button "Delete"', 'Button "Archive"'), 0),
    (CLEAR, {"task": "Delete the old one", "window": "Files", "done so far": _NOTHING_YET}, None, False),
    (PRESENT, {"task": "Play the next song", "window": "Calculator", "done so far": _NOTHING_YET, "controls on this screen": ['Button "Seven"', 'Button "Plus"']}, None, False),
    (PRESENT, {"task": "Print this note", "window": "Notes", "done so far": _NOTHING_YET, "controls on this screen": ['MenuItem "Open"', 'MenuItem "Print"']}, None, True),
]


def check(model: LocalModel) -> Report:
    """Six easy decisions with known answers. It catches models that don't work, not ones that are only average:
    d3-lite gets all six but only 12 of 24 in benchmarks/pipeline.py."""
    model.start()
    right, started = 0, time.perf_counter()
    for question, state, options, wanted in _CHECKS:
        if options is None:
            right += (model.yes(state, question) >= 0.5) is wanted
        else:
            odds = model.ask(state, question, options)
            right += odds.index(max(odds)) == wanted
    return Report(right, len(_CHECKS), (time.perf_counter() - started) / len(_CHECKS))


# Choosing --------------------------------------------------------------------


def added() -> list[Source]:
    return [source for source in _read()["added"] if source.path.is_file()]


def chosen() -> Source:
    """The model to use. Falls back to the recommended one if the chosen file has gone."""
    state = _read()
    return next((source for source in state["added"] if source.sha256 == state["use"] and source.path.is_file()), RECOMMENDED)


def use(source: Source) -> None:
    others = [item for item in _read()["added"] if item != source]
    _write(others if source == RECOMMENDED else [*others, source], source.sha256)


def remove(source: Source) -> None:
    if source == RECOMMENDED:
        raise ModelError("The recommended model stays, so Caret always has one that works.")
    state = _read()
    source.path.unlink(missing_ok=True)
    _write([item for item in state["added"] if item != source], RECOMMENDED.sha256 if state["use"] == source.sha256 else state["use"])


def load(source: Source | None = None, device: str | None = "auto") -> LocalModel:
    source = source or chosen()
    if not source.path.is_file():
        raise ModelError("The recommended model isn't on this PC yet. Run: python -m caret model use recommended")
    return LocalModel(source.path, interface(source.path), device)


def _read() -> dict:
    try:
        saved = json.loads(CHOSEN.read_text(encoding="utf-8"))
        return {"added": [Source(**item) for item in saved["added"]], "use": str(saved["use"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"added": [], "use": RECOMMENDED.sha256}


def _write(items: list[Source], use_sha: str) -> None:
    CHOSEN.parent.mkdir(parents=True, exist_ok=True)
    temporary = CHOSEN.with_suffix(".tmp")
    temporary.write_text(json.dumps({"added": [asdict(item) for item in items], "use": use_sha}, indent=2), encoding="utf-8")
    os.replace(temporary, CHOSEN)


def _memory() -> int:
    total = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(total))
    return total.value * 1024 or 1 << 62
