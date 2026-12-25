"""Runs a model with llama.cpp: one llama-server process that only this app can talk to.

It uses a separate graphics card when there is one with enough free memory, and the processor
otherwise. If the card fails, the model restarts on the processor by itself.
"""

from __future__ import annotations

import base64
import ctypes
import json
import math
import os
import re
import secrets
import socket
import subprocess
import time
import urllib.request
from collections.abc import Sequence
from ctypes import wintypes
from pathlib import Path
from typing import ClassVar

HOME = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Caret"
BUILD = "b13678"
SERVER = HOME / "runtime" / BUILD / "llama-server.exe"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
SYSTEM = ("Apply the question to the state. Choose exactly one of the listed options. "
          "Respond with only its uppercase letter, with no explanation or reasoning.")

PROCESSOR = "the processor"

# A yes/no question with what each answer means.
YesNo = tuple[str, str, str]


class ModelError(Exception):
    """The model is missing or did not work. The message is safe to show."""


def find_gpu(model_size: int = 0) -> tuple[str, str] | None:
    """A separate graphics card with room for the model: llama.cpp's id for it, and its name.

    Graphics built into the processor are skipped: on the test PC they took 8.6 s per decision,
    against 5.8 s on the processor itself.
    """
    return next(((device, name) for device, name, _, free in _cards() if free >= _needed(model_size)), None)


def _room_to_look(device: str, model_size: int) -> bool:
    """Whether the part that looks at pictures fits on the card too, about 1.1 GB, without pushing out the decision model."""
    return any(total >= 7500 and free >= _needed(model_size) + 1200 for name, _, total, free in _cards() if name == device)


def fits(model_size: int) -> str:
    """The graphics card that could hold this model when nothing else is using it, or nothing."""
    return next((name for _, name, total, _ in _cards() if total * 0.9 >= _needed(model_size)), "")


def _needed(model_size: int) -> float:
    return model_size * 1.1 / 2**20 + 800  # MiB, with room for the conversation


def _cards() -> list[tuple[str, str, int, int]]:
    """Separate graphics cards: llama.cpp's id, the name, and total and free memory in MiB."""
    try:
        listing = subprocess.run([str(SERVER), "--list-devices"], capture_output=True, text=True, timeout=30,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = re.findall(r"^\s*(\w+\d+): (.+) \((\d+) MiB, (\d+) MiB free\)", listing, re.MULTILINE)
    return [(device, name, int(total), int(free)) for device, name, total, free in found
            if re.search(r"NVIDIA|Radeon (RX|Pro)|Intel\(R\) Arc\(TM\) [AB]\d", name, re.IGNORECASE)]


def letters_prompt(state: dict, question: str, options: Sequence[str]) -> str:
    """OneJev's published format, for models that answer with an option letter."""
    labels = LETTERS[: len(options)]
    listed = "\n".join(f"{label}. {text}" for label, text in zip(labels, options))
    user = _plain(f"<state>\n{json.dumps(state, ensure_ascii=False, indent=2)}\n</state>\n\nQuestion: {question}\n\n"
                  f"Options:\n{listed}\n\nAnswer with one letter: {', '.join(labels)}.")
    return (f"<|im_start|>system\n{SYSTEM}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


class LocalModel:
    """Starts the server on first use. Call `close` when done.

    `interface` is "letters" for OneJev-style models, or "systemone" for models whose file
    carries a decision head that llama-server serves itself. `device` is "auto", a llama.cpp
    device id, or None for the processor. After starting, `runs_on` says what was used.
    """

    thinking: ClassVar[float] = 0.0  # seconds spent on answers by every model since Caret started

    def __init__(self, model: Path, interface: str = "letters", device: str | None = "auto", eyes: Path | None = None):
        self.model = model
        self.eyes = eyes  # the file that lets this model look at a picture
        self.interface = interface
        self.device = device
        self.runs_on = ""
        self.retired = False  # set when its memory was freed, so a late question can't start it again unseen
        self._process: subprocess.Popen | None = None
        self._job = None
        self._key = secrets.token_urlsafe(24)
        self._url = ""

    def ask(self, state: dict, question: str, options: Sequence[str]) -> list[float]:
        """The probability of each option, in the order given."""
        if self.interface == "letters":
            return self._letters(letters_prompt(state, question, options), LETTERS[: len(options)])
        # Two controls can share a name, but this interface needs every option to be different.
        names: list[str] = []
        for option in options:
            name, copy = _plain(option), 2
            while name in names:
                name, copy = f"{_plain(option)} ({copy})", copy + 1
            names.append(name)
        answer = self._decide(state, {"type": "choice", "instructions": question, "criteria": dict.fromkeys(names)})
        return [float(answer["probabilities"].get(name, 0.0)) for name in names]

    def yes(self, state: dict, question: YesNo) -> float:
        """The probability that the answer is yes."""
        if self.interface == "letters":
            return self.ask(state, question[0], question[1:])[0]
        return float(self._decide(state, {"type": "noul", "instructions": question[0], "criteria": {"true": question[1], "false": question[2]}})["noul"])

    def write(self, messages: list[dict], shape: dict, most: int = 500, picture: bytes = b"", think: bool = False, stream=None) -> str:
        """JSON text in the given shape, from a model that can write. It can look at a PNG `picture` if it has `eyes`.

        `stream`, if given, is called with the reasoning so far while the model is still thinking.
        """
        safe = [{**message, "content": _plain(message["content"])} for message in messages]
        if picture:
            safe[-1]["content"] = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(picture).decode()}}, {"type": "text", "text": safe[-1]["content"]}]
        body = {"messages": safe, "max_tokens": most + (400 if think else 0), "temperature": 0.0, "chat_template_kwargs": {"enable_thinking": think},
                "response_format": {"type": "json_schema", "json_schema": {"name": "reply", "strict": True, "schema": shape}}}
        if stream:
            return self._stream("/v1/chat/completions", {**body, "stream": True}, stream)
        reply = self._post("/v1/chat/completions", body)
        try:
            return str(reply["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as error:
            raise ModelError("The model gave an answer Caret can't use.") from error

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, timeout: float = 180) -> None:
        if self.running:
            return
        if self.retired:
            raise ModelError("Caret was freeing memory. Try again.")
        if not SERVER.is_file():
            raise ModelError("The model runtime isn't installed yet.")
        if not self.model.is_file():
            raise ModelError("That model isn't on this PC.")
        found = find_gpu(self.model.stat().st_size) if self.device == "auto" else (self.device, self.device) if self.device else None
        try:
            self._launch(found, timeout)
        except ModelError:
            if not self._leave_gpu():
                raise
            self._launch(None, timeout)

    def _leave_gpu(self) -> bool:
        """After a graphics card failure, stay on the processor. False when that is already the case."""
        if self.device != "auto" or self.runs_on == PROCESSOR:
            return False
        self.device = None
        return True

    def _launch(self, gpu: tuple[str, str] | None, timeout: float) -> None:
        self.close()
        self.runs_on = gpu[1] if gpu else PROCESSOR
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self._url = f"http://127.0.0.1:{port}"
        # On the card, the processor's threads only wait. By default 24 of them do that in a busy loop.
        where = ["--device", gpu[0], "-ngl", "99", "-t", "1", "--poll", "0"] if gpu else ["--device", "none", "-ngl", "0"]
        # The server saves a copy of every question in ordinary memory, up to 8 GB. No question comes back, so save none.
        where += ["--cache-ram", "0", "--ctx-checkpoints", "0"]
        # Decision heads need the whole question in one batch.
        batch = ["-b", "4096", "-ub", "4096"] if self.interface == "systemone" else []
        # Now and then Gemma thought until it ran out of room and never answered, although each question asks it not to.
        extra = ["--reasoning-budget", "0"] if self.interface == "letters" else []
        if self.eyes and self.eyes.is_file():
            extra += ["--mmproj", str(self.eyes)]
            if not (gpu and _room_to_look(gpu[0], self.model.stat().st_size)):
                # Looking takes 3 s on the processor and under 1 s on the card. With one thread it took 12 s.
                extra += ["--no-mmproj-offload", "-t", str(max(1, min(8, (os.cpu_count() or 2) // 2)))]
        self._process = subprocess.Popen(
            [str(SERVER), "-m", str(self.model), "--host", "127.0.0.1", "--port", str(port), "-c", "8192", "-np", "1", *where, *batch, *extra],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
            # Passed in the environment so the key does not show in the process list.
            env={**os.environ, "LLAMA_API_KEY": self._key},
        )
        self._job = _close_with_us(self._process)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise ModelError("The model stopped while starting. It may be too big for this PC, or a kind Caret can't run.")
            try:
                with urllib.request.urlopen(self._url + "/health", timeout=2) as reply:
                    if reply.status == 200:
                        return
            except OSError:
                time.sleep(0.1)
        self.close()
        raise ModelError("The model took too long to start.")

    def close(self) -> None:
        process, self._process = self._process, None  # first, so a question it was answering doesn't look like a crash
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
        if self._job:
            ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(self._job))
            self._job = None

    def __enter__(self) -> LocalModel:
        self.start()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def _letters(self, prompt: str, labels: str) -> list[float]:
        reply = self._post("/completion", {"prompt": prompt, "n_predict": 1, "n_probs": 200, "temperature": 0.0, "cache_prompt": True})
        try:
            found = {item["token"]: math.exp(item["logprob"]) for item in reply["completion_probabilities"][0]["top_logprobs"]}
        except (KeyError, IndexError, TypeError) as error:
            raise ModelError("The model gave an answer Caret can't use.") from error
        raw = [found.get(label, 0.0) for label in labels]
        if sum(raw) <= 0:
            raise ModelError("The model gave an answer Caret can't use.")
        return [value / sum(raw) for value in raw]

    def _decide(self, state: dict, question: dict) -> dict:
        safe = json.loads(_plain(json.dumps(state, ensure_ascii=False)))
        reply = self._post("/v1/systemone", {"state": safe, "questions": {"q": question}})
        try:
            answer = reply["answers"]["q"]
            answer["noul" if question["type"] == "noul" else "probabilities"]
        except (KeyError, TypeError) as error:
            raise ModelError("The model gave an answer Caret can't use.") from error
        return answer

    def _post(self, path: str, body: dict) -> dict:
        started = time.monotonic()
        try:
            return self._send(path, body)
        finally:
            LocalModel.thinking += time.monotonic() - started

    def _send(self, path: str, body: dict) -> dict:
        self.start()
        request = urllib.request.Request(self._url + path, json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"})
        try:
            with urllib.request.urlopen(request, timeout=120) as reply:
                return json.load(reply)
        except (OSError, ValueError) as error:
            if self._process is not None and self._process.poll() is not None and self._leave_gpu():
                return self._send(path, body)
            raise ModelError("The model didn't answer.") from error

    def _stream(self, path: str, body: dict, show) -> str:
        """The finished JSON text. Reasoning tokens are shown as they arrive, and are not kept."""
        started, thought, content = time.monotonic(), "", ""
        self.start()
        request = urllib.request.Request(self._url + path, json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"})
        try:
            with urllib.request.urlopen(request, timeout=120) as reply:
                for raw in reply:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        delta = json.loads(data)["choices"][0].get("delta") or {}
                    except (ValueError, KeyError, IndexError, TypeError):
                        continue
                    piece = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if piece:
                        thought += piece
                        show(thought)
                    content += delta.get("content") or ""
        except (OSError, ValueError) as error:
            if self._process is not None and self._process.poll() is not None and self._leave_gpu():
                return self._stream(path, body, show)
            raise ModelError("The model didn't answer.") from error
        finally:
            LocalModel.thinking += time.monotonic() - started
        if not content:
            raise ModelError("The model gave an answer Caret can't use.")
        return content


def _plain(text: str) -> str:
    """Text from other apps must not be able to end our message and start a new one."""
    return text.replace("<|", "< |")


class _BasicLimits(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _BasicLimits), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def _close_with_us(process: subprocess.Popen) -> int | None:
    """Ask Windows to end the model if Caret crashes, so it never keeps memory after we are gone."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    kernel32.AssignProcessToJobObject(job, int(process._handle))
    return job
