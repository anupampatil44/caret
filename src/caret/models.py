"""The two models Caret uses: one decides each click, one splits bigger requests into steps. You can change both.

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
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from caret import account
from caret.picker import CLEAR, NEXT, PRESENT
from caret.planner import split
from caret.runtime import BUILD, HOME, SERVER, LocalModel, ModelError, fits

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
        if self in BUILT_IN:
            return FOLDER / self.file
        return FOLDER / "added" / self.repo.replace("/", "--") / Path(self.file).name


RECOMMENDED = Source("mradermacher/OneJev1.6-4B-GGUF", "3465581343d8cbae3a63de5bb60629a5cd8387cb", "OneJev1.6-4B.Q4_K_M.gguf",
                     2708805024, "8a12b976e7d2ea60fb603720ce07e2ef5e85b9b8a2a5519cb0bf2cc72aacac8d", "apache-2.0")
SMALLER_DECIDER = Source("mradermacher/OneJev1.6-0.8B-GGUF", "6d88aee6cb19c7999924063be57ded2e27d022e0", "OneJev1.6-0.8B.Q8_0.gguf",
                 811844096, "1225c4f8d907636c2d4725ae5ca33a2ba32a64e84efc6a09052839790970b3ae", "apache-2.0")
PLANNER = Source("unsloth/gemma-4-E2B-it-GGUF", "0314792d7f1f7e229411f620751375812bb9faf2", "gemma-4-E2B-it-Q4_K_M.gguf",
                 3106738272, "740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8", "apache-2.0")
SMALLER_PLANNER = Source("unsloth/Qwen3.5-2B-GGUF", "f6d5376be1edb4d416d56da11e5397a961aca8ae", "Qwen3.5-2B-Q4_K_M.gguf",
                 1280835840, "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", "apache-2.0")
# Lets the recommended language model look at a picture.
EYES = Source("unsloth/gemma-4-E2B-it-GGUF", "0314792d7f1f7e229411f620751375812bb9faf2", "mmproj-F16.gguf",
              985654080, "140be8d7849741f88c50757d529b84373ee8e27052cc2236855b537f4a8215fa", "apache-2.0")
DEFAULT = {"decide": RECOMMENDED, "write": PLANNER}  # the job each model does
SMALLER = {"decide": SMALLER_DECIDER, "write": SMALLER_PLANNER}
BUILT_IN = (*DEFAULT.values(), *SMALLER.values(), EYES)
# This build has the processor and graphics card versions in one download.
ENGINE = (f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/llama-{BUILD}-bin-win-vulkan-x64.zip",
          31161472, "4e82d3af94b8f50085916fd837c54f2e1b9f5d15a3aba3fceeaec718d0e2d6ae")


@dataclass(frozen=True)
class Report:
    right: int
    total: int
    seconds: float

    @property
    def good(self) -> bool:
        return self.right >= self.total - 1


# Finding and downloading -----------------------------------------------------


@dataclass(frozen=True)
class Preview:
    """What Hugging Face says about a model, before anything is downloaded."""

    sources: list[Source]  # best size first
    maker: str
    made_from: str
    parameters: int
    downloads: int
    likes: int
    updated: str
    problem: str  # why it can't do this job, or nothing
    advice: str  # why it may not be a good choice, or nothing
    gate: str = ""  # for a model with terms to accept: one of account.SAY
    by_hand: bool = False  # its maker may approve each person


def preview(text: str, job: str) -> Preview:
    """Looks a model up. Takes a link, `owner/name` or `owner/name:Q4_K_M`."""
    repo, wanted = parse(text)
    info = _look_up(repo)
    try:
        sources = _files(info, repo, wanted)
    except ModelError as error:
        raise NoFile(str(error), None if wanted else _converted(info["id"])) from error
    facts, tags = info.get("gguf") or {}, set(info.get("tags", []))
    chat, decides = str(facts.get("chat_template") or ""), bool({"system-one", "decision-model"} & tags)
    problem = advice = ""
    if job == "decide" and not decides:
        if "<|im_start|>" not in chat:
            problem = "This isn't a decision model, and it uses a chat format Caret can't ask for single-letter answers."
        else:
            advice = "This is a general chat model. Models made for decisions usually click more accurately."
    elif job == "write" and not chat:
        problem = "This model can't follow instructions. Look for one with Instruct or it in its name."
    elif job == "write" and decides:
        advice = "This model is made for choosing, not for writing steps."
    made_from = next((tag.split(":")[-1] for tag in info.get("tags", []) if tag.startswith("base_model:")), "")
    return Preview(sources, str(info.get("author") or repo.split("/")[0]), made_from, int(facts.get("total") or 0), int(info.get("downloads") or 0),
                   int(info.get("likes") or 0), str(info.get("lastModified") or "")[:10], problem, advice,
                   account.access(info["id"]) if info.get("gated") and not problem else "", info.get("gated") == "manual")


class NoFile(ModelError):
    """There is nothing here Caret can run. `other` is someone's .gguf version of the same model, if there is one."""

    def __init__(self, message: str, other: dict | None):
        super().__init__(message)
        self.other = other


def _converted(repo: str) -> dict | None:
    """The most downloaded .gguf version that names this model as its original. That is its publisher's word, not a check."""
    query = urllib.parse.urlencode({"filter": f"base_model:quantized:{repo},gguf", "sort": "downloads", "direction": -1, "limit": 3})
    try:
        with urllib.request.urlopen(f"{SITE}/api/models?{query}", timeout=30) as reply:
            listed = json.load(reply)
        for item in listed:
            try:
                _files(_look_up(item["id"]), item["id"], "")
            except ModelError:
                continue
            return {"name": item["id"], "maker": item["id"].split("/")[0], "downloads": int(item.get("downloads") or 0), "madeFrom": repo}
    except (OSError, ValueError, KeyError, TypeError):  # only a suggestion
        pass
    return None


def room(source: Source) -> str:
    """Where this model would run on this PC: the card's name, "processor", or "none" when it can't."""
    return "none" if source.size > _memory() else fits(source.size) or "processor"


def _look_up(repo: str) -> dict:
    try:
        with urllib.request.urlopen(f"{SITE}/api/models/{repo}?blobs=true", timeout=30) as reply:
            info = json.load(reply)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403, 404):
            raise ModelError(f"Hugging Face has no public model called {repo}. Check the name. Caret can't use private models.") from error
        raise ModelError(account.BUSY) from error
    except (OSError, ValueError) as error:
        raise ModelError(account.OFFLINE) from error
    return info


def _files(info: dict, repo: str, wanted: str) -> list[Source]:
    terms = next((tag.split(":", 1)[1] for tag in info.get("tags", []) if tag.startswith("license:")), "not stated")
    found = []
    for item in info.get("siblings", []):
        name, stored = item.get("rfilename", ""), item.get("lfs") or {}
        # Skip image parts, and models split over several files.
        if not name.lower().endswith(".gguf") or re.search(r"mmproj|(?:^|/)mtp", name.lower()) or re.search(r"-\d{5}-of-\d{5}", name) or not stored.get("sha256"):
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
    if source.size > _memory():
        raise ModelError("That model is bigger than this PC's memory. Pick a smaller one.")
    address = f"{SITE}/{source.repo}/resolve/{source.revision}/{urllib.parse.quote(source.file)}"
    try:
        return _fetch(address, source.path, source.size, source.sha256, progress)
    except Gated:  # only now is the token needed
        if (gate := account.access(source.repo)) == "ready":
            return _fetch(address, source.path, source.size, source.sha256, progress, account.token())
        raise ModelError(account.SAY[gate]) from None


class Gated(ModelError):
    """Hugging Face wants to know who is asking before it hands over this file."""


def _fetch(address: str, target: Path, size: int, sha256: str, progress: Callable[[int, int], None], secret: str = "") -> Path:
    if target.is_file() and target.stat().st_size == size and fingerprint(target) == sha256:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.is_file() else 0
    if have > size:
        part.unlink()
        have = 0
    if shutil.disk_usage(target.parent).free < size - have + 1_000_000_000:
        raise ModelError("There isn't enough free disk space for that model.")
    if have < size:
        request = urllib.request.Request(address, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(account.sign(request, secret) if secret else request, timeout=60) as reply:
                if have and reply.status != 206:
                    have = 0
                with open(part, "ab" if have else "wb") as file:
                    while block := reply.read(1 << 20):
                        have += len(block)
                        if have > size:
                            raise ModelError("That download didn't match what Hugging Face lists.")
                        file.write(block)
                        progress(have, size)
        except OSError as error:
            if isinstance(error, urllib.error.HTTPError) and error.headers.get("X-Error-Code") == "GatedRepo":
                raise Gated("Hugging Face hasn't given your account access to this model.") from error
            raise ModelError("The download stopped. Try again and it will carry on from here.") from error
    if have != size:
        raise ModelError("The download stopped early. Try again and it will carry on from here.")
    if fingerprint(part) != sha256:
        part.unlink()
        raise ModelError("The downloaded file didn't match its fingerprint, so it was deleted.")
    os.replace(part, target)
    return target


def fingerprint(path: Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def installed() -> bool:
    return SERVER.is_file() and all(source.path.is_file() for source in _needed())


def _needed() -> list[Source]:
    return [*map(chosen, DEFAULT), *([EYES] if chosen("write") == PLANNER else [])]


def install(progress: Callable[[int, int], None] = lambda done, size: None) -> None:
    """Everything the first run needs, as one download with one progress bar."""
    parts = [source for source in _needed() if not source.path.is_file()]
    total, before = sum(source.size for source in parts) + (0 if SERVER.is_file() else ENGINE[1]), 0
    if not SERVER.is_file():
        archive = _fetch(ENGINE[0], HOME / "runtime" / "engine.zip", *ENGINE[1:], lambda done, _: progress(done, total))
        unpacked = SERVER.parent.with_name("unpacking")
        shutil.rmtree(unpacked, ignore_errors=True)
        with zipfile.ZipFile(archive) as file:
            file.extractall(unpacked)
        os.replace(unpacked, SERVER.parent)  # so a half-unpacked engine is never used
        archive.unlink()
        before = ENGINE[1]
    for source in parts:
        download(source, lambda done, _, before=before: progress(before + done, total))
        before += source.size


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

_STEP_CHECKS = [
    ("delete notes.txt", ["notes.txt"]),
    ("turn on dark mode then open Spotify", ["dark mode", "spotify"]),
    ("open Calculator and work out 45 times 12", ["calculator", "45"]),
    ("copy budget.xlsx to the desktop, then delete old.xlsx", ["budget.xlsx", "old.xlsx"]),
]


def check_steps(model: LocalModel) -> Report:
    """Four easy requests to split. Like `check`, it only catches models that don't work."""
    model.start()
    right, started = 0, time.perf_counter()
    for request, wanted in _STEP_CHECKS:
        try:
            steps = split(model, request)
        except ModelError:
            continue
        right += len(steps) == len(wanted) and all(word in step.casefold() for word, step in zip(wanted, steps))
    return Report(right, len(_STEP_CHECKS), (time.perf_counter() - started) / len(_STEP_CHECKS))


def check(model: LocalModel) -> Report:
    """Six easy decisions with known answers. It catches models that don't work, not ones that are only average:
    d3-lite gets all six but only 12 of 24 in benchmarks/picker.py."""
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


class Engine:
    """Keeps up to two models ready, and frees their memory when nobody has used them for a while."""

    # Loading both again takes about 6 s, mostly hidden because it starts when the bar opens.
    REST = 180

    def __init__(self, use_gpu: bool = True, changed: Callable[[], None] = lambda: None):
        self.device, self.changed = "auto" if use_gpu else None, changed
        self._running: dict[str, LocalModel] = {}
        self._until = 0.0  # when to free the memory
        self._lock = threading.RLock()  # warm() runs beside the task

    def warm(self, apps: Sequence[str]) -> None:
        """Get ready while the user is still typing, which hides most of the start-up time."""
        if _memory() > 15 * 2**30:  # both models at once would crowd a smaller PC
            self.decide()
        split(self.write(), "open Paint and draw a circle", apps)  # so the model has already read the instructions

    def decide(self) -> LocalModel:
        return self._ready("decide")

    def write(self) -> LocalModel:
        return self._ready("write")

    def _ready(self, job: str) -> LocalModel:
        with self._lock:
            source = chosen(job)
            self._until = time.monotonic() + self.REST
            model = self._running.get(job)
            if model is None or model.model != source.path:
                if model is not None:
                    model.close()
                model = self._running[job] = load(source, self.device, job)
                model.start()
                self.changed()
            model.start()
            return model

    def runs_on(self) -> str:
        return " and ".join(dict.fromkeys(model.runs_on for model in list(self._running.values()) if model.runs_on))  # a full card can leave one model on the processor

    def rest(self) -> None:
        if self._running and time.monotonic() > self._until:
            self.close()

    def leave(self, seconds: float = 30) -> None:
        """Nobody asked for anything after all, so don't hold the memory for long."""
        self._until = min(self._until, time.monotonic() + seconds)

    def loaded(self) -> dict | None:
        """What the Models page shows: the size of the loaded models and where they run."""
        running = [model for model in list(self._running.values()) if model.running]
        return {"size": sum(model.model.stat().st_size for model in running), "on": self.runs_on()} if running else None

    def close(self, wait: float = -1) -> None:
        if self._lock.acquire(timeout=wait):  # when quitting, Windows ends a model that is still starting
            try:
                running = list(self._running.values())
                self._running.clear()
                for model in running:
                    model.retired = True
                    model.close()
                if running:
                    self.changed()
            finally:
                self._lock.release()


def added(job: str = "decide") -> list[Source]:
    return [source for source in _read()[job]["added"] if source.path.is_file()]


def choices(job: str = "decide") -> list[Source]:
    return [DEFAULT[job], SMALLER[job], *added(job)]


def chosen(job: str = "decide") -> Source:
    """The model to use. Falls back to the recommended one if the chosen file has gone."""
    wanted = _read()[job]["use"]
    return next((source for source in choices(job)[1:] if source.sha256 == wanted and source.path.is_file()), DEFAULT[job])


def use(source: Source, job: str = "decide") -> None:
    state = _read()
    others = [item for item in state[job]["added"] if item != source]
    state[job] = {"added": others if source in BUILT_IN else [*others, source], "use": source.sha256}
    _write(state)


def remove(source: Source, job: str = "decide") -> None:
    if source in BUILT_IN:
        raise ModelError("The recommended model stays, so Caret always has one that works.")
    state = _read()
    state[job]["added"] = [item for item in state[job]["added"] if item != source]
    if state[job]["use"] == source.sha256:
        state[job]["use"] = DEFAULT[job].sha256
    if not any(source in kept["added"] for kept in state.values()):  # the other job may use the same file
        source.path.unlink(missing_ok=True)
    _write(state)


def load(source: Source | None = None, device: str | None = "auto", job: str = "decide") -> LocalModel:
    source = source or chosen(job)
    if not source.path.is_file():
        raise ModelError("Caret's model isn't on this PC yet. Open Caret to download it.")
    if job == "decide":
        return LocalModel(source.path, interface(source.path), device)
    if not read_facts(source.path).get("tokenizer.chat_template"):
        raise ModelError("That model can't follow instructions. Pick a chat model, usually with Instruct or it in its name.")
    return LocalModel(source.path, device=device, eyes=EYES.path if source == PLANNER else None)


def _read() -> dict[str, dict]:
    try:
        saved = json.loads(CHOSEN.read_text(encoding="utf-8"))
        return {job: {"added": [Source(**item) for item in saved[job]["added"]], "use": str(saved[job]["use"])} for job in DEFAULT}
    except (OSError, ValueError, KeyError, TypeError):
        return {job: {"added": [], "use": source.sha256} for job, source in DEFAULT.items()}


def _write(state: dict[str, dict]) -> None:
    CHOSEN.parent.mkdir(parents=True, exist_ok=True)
    temporary = CHOSEN.with_suffix(".tmp")
    temporary.write_text(json.dumps({job: {"added": [asdict(item) for item in kept["added"]], "use": kept["use"]} for job, kept in state.items()}, indent=2), encoding="utf-8")
    os.replace(temporary, CHOSEN)


def _memory() -> int:
    total = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(total))
    return total.value * 1024 or 1 << 62
