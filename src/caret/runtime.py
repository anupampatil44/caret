"""Runs the built-in model: one llama-server process that only this app can talk to."""

from __future__ import annotations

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
from ctypes import wintypes
from pathlib import Path

HOME = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Caret"
SERVER = HOME / "runtime" / "llama" / "llama-server.exe"
MODELS = HOME / "models"
# Best first. The larger one is clearly better at choosing; see benchmarks/results.
PICKERS = ("OneJev1.6-4B.Q4_K_M.gguf", "OneJev1.6-0.8B.Q8_0.gguf")


class ModelError(Exception):
    """The built-in model is missing or did not start. The message is safe to show."""


def find_picker() -> Path:
    for name in PICKERS:
        if (MODELS / name).is_file():
            return MODELS / name
    raise ModelError("The built-in model isn't installed yet.")


def find_gpu() -> str | None:
    """The name llama.cpp uses for a separate graphics card, or None to use the processor."""
    try:
        listing = subprocess.run([str(SERVER), "--list-devices"], capture_output=True, text=True, timeout=30,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for device, name in re.findall(r"^\s*(\w+\d+): (.+)$", listing, re.MULTILINE):
        if re.search(r"NVIDIA|Radeon (RX|Pro)|Intel\(R\) Arc\(TM\) [AB]\d", name, re.IGNORECASE):
            return device
    return None


class LocalModel:
    """Starts the server on first use. Call `close` when done."""

    def __init__(self, model: Path | None = None, device: str | None = "auto"):
        self.model = model or find_picker()
        self.device = find_gpu() if device == "auto" else device
        self._process: subprocess.Popen | None = None
        self._job = None
        self._key = secrets.token_urlsafe(24)
        self._url = ""

    def start(self, timeout: float = 120) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        if not SERVER.is_file():
            raise ModelError("The model runtime isn't installed yet.")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self._url = f"http://127.0.0.1:{port}"
        where = ["--device", self.device, "-ngl", "99"] if self.device else ["--device", "none", "-ngl", "0"]
        self._process = subprocess.Popen(
            [str(SERVER), "-m", str(self.model), "--host", "127.0.0.1", "--port", str(port), "-c", "8192", "-np", "1", *where],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
            # Passed in the environment so the key does not show in the process list.
            env={**os.environ, "LLAMA_API_KEY": self._key},
        )
        self._job = _close_with_us(self._process)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise ModelError("The built-in model stopped while starting. Your PC may be low on memory.")
            try:
                with urllib.request.urlopen(self._url + "/health", timeout=2) as reply:
                    if reply.status == 200:
                        return
            except OSError:
                time.sleep(0.1)
        self.close()
        raise ModelError("The built-in model took too long to start.")

    def score(self, prompt: str, labels: str) -> list[float]:
        """How strongly the model prefers each one-letter label as the answer. Sums to 1."""
        self.start()
        body = {"prompt": prompt, "n_predict": 1, "n_probs": 200, "temperature": 0.0, "cache_prompt": True}
        request = urllib.request.Request(self._url + "/completion", json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"})
        try:
            with urllib.request.urlopen(request, timeout=120) as reply:
                top = json.load(reply)["completion_probabilities"][0]["top_logprobs"]
        except (OSError, KeyError, IndexError, ValueError) as error:
            raise ModelError("The built-in model didn't answer.") from error
        found = {item["token"]: math.exp(item["logprob"]) for item in top}
        raw = [found.get(label, 0.0) for label in labels]
        total = sum(raw)
        if total <= 0:
            raise ModelError("The built-in model gave an answer Caret can't use.")
        return [value / total for value in raw]

    def close(self) -> None:
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(10)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
        if self._job:
            ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(self._job))
            self._job = None

    def __enter__(self) -> LocalModel:
        self.start()
        return self

    def __exit__(self, *_) -> None:
        self.close()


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
