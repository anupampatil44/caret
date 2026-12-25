"""Turns speech into a request, on this PC.

The microphone is recorded only while the command bar is listening. The audio
stays in memory, is transcribed here, and is then thrown away. Nothing is sent
anywhere.
"""

from __future__ import annotations

import array
import ctypes
import shutil
import tarfile
import tempfile
import threading
import time
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from caret import models, store
from caret.runtime import HOME

FOLDER = HOME / "speech"
SECONDS = 20  # one request, not a meeting
REST = 180  # same idle time as the other models
PAUSE = 2.0  # silence after speech ends the request
PARTIAL = 0.4  # how often live words are refreshed
LOUD = 400  # RMS of the last 100 ms; a quiet room sits well below this
RATE, CHUNK, BUFFERS = 16000, 3200, 8  # 16-bit mono, 100 ms each
SITE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
WAVE_MAPPER, CALLBACK_NULL, WHDR_DONE, WHDR_PREPARED = 0xFFFFFFFF, 0, 1, 2
winmm = ctypes.WinDLL("winmm")

_ready = None
_until = 0.0
_lock = threading.Lock()
_decode = threading.Lock()


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD), ("nSamplesPerSec", wintypes.DWORD),
                ("nAvgBytesPerSec", wintypes.DWORD), ("nBlockAlign", wintypes.WORD), ("wBitsPerSample", wintypes.WORD),
                ("cbSize", wintypes.WORD)]


class WAVEHDR(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD), ("dwBytesRecorded", wintypes.DWORD),
                ("dwUser", ctypes.c_void_p), ("dwFlags", wintypes.DWORD), ("dwLoops", wintypes.DWORD),
                ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_void_p)]


winmm.waveInOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.POINTER(WAVEFORMATEX), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
winmm.waveInOpen.restype = wintypes.UINT
winmm.waveInPrepareHeader.argtypes = [wintypes.HANDLE, ctypes.POINTER(WAVEHDR), wintypes.UINT]
winmm.waveInPrepareHeader.restype = wintypes.UINT
winmm.waveInUnprepareHeader.argtypes = [wintypes.HANDLE, ctypes.POINTER(WAVEHDR), wintypes.UINT]
winmm.waveInUnprepareHeader.restype = wintypes.UINT
winmm.waveInAddBuffer.argtypes = [wintypes.HANDLE, ctypes.POINTER(WAVEHDR), wintypes.UINT]
winmm.waveInAddBuffer.restype = wintypes.UINT
winmm.waveInStart.argtypes = [wintypes.HANDLE]
winmm.waveInStart.restype = wintypes.UINT
winmm.waveInStop.argtypes = [wintypes.HANDLE]
winmm.waveInStop.restype = wintypes.UINT
winmm.waveInReset.argtypes = [wintypes.HANDLE]
winmm.waveInReset.restype = wintypes.UINT
winmm.waveInClose.argtypes = [wintypes.HANDLE]
winmm.waveInClose.restype = wintypes.UINT


@dataclass(frozen=True)
class Speech:
    """One speech model Caret can download and run."""

    id: str
    name: str
    kind: str
    archive: str
    size: int
    sha256: str
    files: tuple[str, ...]
    family: str
    license: str = "cc-by-4.0"

    @property
    def folder(self) -> Path:
        return FOLDER / self.id

    @property
    def url(self) -> str:
        return f"{SITE}/{self.archive}"

    def here(self) -> bool:
        return all((self.folder / name).is_file() for name in self.files)


RECOMMENDED = Speech("parakeet-v2", "Parakeet TDT 0.6B", "recommended",
                     "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2", 482499464,
                     "a9f4d77966a4e739464084347424dbaf284f905534cf9864b76bdeb684de4bcc",
                     ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"), "transducer")
SMALLER = Speech("parakeet-110m", "Parakeet CTC 110M", "smaller",
                 "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2", 104337827,
                 "17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b",
                 ("model.int8.onnx", "tokens.txt"), "ctc")
CHOICES = (RECOMMENDED, SMALLER)
# Kept so older tests and leftover files still have a name for the recommended files.
FILES = RECOMMENDED.files


class ListenError(Exception):
    """The microphone or the speech model couldn't be used. The message is safe to show."""


def choices() -> tuple[Speech, ...]:
    return CHOICES


def chosen() -> Speech:
    wanted = store.settings().get("speech_model", RECOMMENDED.id)
    return next((model for model in CHOICES if model.id == wanted), RECOMMENDED)


def named(model_id: str) -> Speech:
    found = next((model for model in CHOICES if model.id == model_id), None)
    if found is None:
        raise ListenError("That speech model isn't one Caret can use.")
    return found


def installed(model: Speech | None = None) -> bool:
    _migrate()
    return (model or chosen()).here()


def install(progress: Callable[[int, int], None] = lambda done, size: None, model: Speech | None = None) -> None:
    """Downloads the chosen speech model once. Later calls do nothing if the files are already here."""
    _migrate()
    model = model or chosen()
    if model.here():
        return
    model.folder.mkdir(parents=True, exist_ok=True)
    archive = models._fetch(model.url, model.folder / "model.tar.bz2", model.size, model.sha256, progress)
    with tarfile.open(archive, "r:bz2") as bundle:
        for member in bundle.getmembers():
            name = Path(member.name).name
            if name in model.files and member.isfile():
                source = bundle.extractfile(member)
                if source is None:
                    continue
                (model.folder / name).write_bytes(source.read())
    archive.unlink(missing_ok=True)
    if not model.here():
        raise ListenError("The speech model didn't unpack. Try downloading it again.")


def use(model_id: str, progress: Callable[[int, int], None] = lambda done, size: None) -> None:
    """Downloads the model if needed, then makes it the one the mic uses."""
    model = named(model_id)
    close()
    before = chosen().id
    store.save("speech_model", model.id)
    try:
        install(progress, model)
    except Exception:
        store.save("speech_model", before)
        raise


def remove(model_id: str | None = None) -> None:
    close()
    model = named(model_id) if model_id else chosen()
    shutil.rmtree(model.folder, ignore_errors=True)
    if model == RECOMMENDED:  # files from before each model had its own folder
        for name in (*model.files, "parakeet.tar.bz2"):
            (FOLDER / name).unlink(missing_ok=True)
    if chosen() == model:
        store.save("speech_model", RECOMMENDED.id)


def warm() -> None:
    """Loads the speech model while the user is still speaking."""
    if not installed():
        return
    try:
        _recognizer()
    except Exception:
        pass  # hear() will show the same error


def rest() -> None:
    if _ready is not None and time.monotonic() > _until:
        close()


def leave(seconds: float = 30) -> None:
    """Nobody asked for anything after all, so don't hold the memory for long."""
    global _until
    _until = min(_until, time.monotonic() + seconds)


def close() -> None:
    global _ready
    with _lock:
        _ready = None


def forget() -> None:
    """Deletes leftover recordings from older copies that wrote a WAV file."""
    Path(tempfile.gettempdir(), "caret-heard.wav").unlink(missing_ok=True)
    (FOLDER / "heard.wav").unlink(missing_ok=True)


def transcribe(samples: array.array, rate: int = RATE) -> str:
    """The words in the recorded samples, or "" when nothing was said."""
    if not installed():
        raise ListenError("The speech model isn't on this PC yet.")
    if not samples:
        return ""
    with _decode:
        recognizer = _recognizer()
        stream = recognizer.create_stream()
        stream.accept_waveform(rate, [sample / 32768.0 for sample in samples])
        recognizer.decode_stream(stream)
        return " ".join(stream.result.text.split())


def loud(samples: array.array) -> bool:
    """Whether the last 100 ms is speech rather than room noise."""
    window = samples[-RATE // 10 :]
    return bool(window) and (sum(sample * sample for sample in window) / len(window)) ** 0.5 >= LOUD


class Recorder:
    """Records the default microphone into memory until `stop` is set, 2 seconds of silence follow speech, or 20 seconds pass."""

    def __init__(self):
        self.stop = threading.Event()
        self.paused = self.spoke = False

    def record(self, on_audio: Callable[[array.array], None] = lambda samples: None) -> array.array:
        handle = wintypes.HANDLE()
        form = WAVEFORMATEX(1, 1, RATE, RATE * 2, 2, 16, 0)
        if winmm.waveInOpen(ctypes.byref(handle), WAVE_MAPPER, ctypes.byref(form), None, None, CALLBACK_NULL):
            raise ListenError("Caret couldn't use the microphone. Check Windows microphone permission, then try again.")
        held = [(ctypes.create_string_buffer(CHUNK), WAVEHDR()) for _ in range(BUFFERS)]
        heard = bytearray()
        try:
            for data, header in held:
                header.lpData = ctypes.cast(data, ctypes.c_void_p)
                header.dwBufferLength = CHUNK
                if winmm.waveInPrepareHeader(handle, ctypes.byref(header), ctypes.sizeof(header)):
                    raise ListenError("Caret couldn't start recording. Check Windows microphone permission, then try again.")
                if winmm.waveInAddBuffer(handle, ctypes.byref(header), ctypes.sizeof(header)):
                    raise ListenError("Caret couldn't start recording. Check Windows microphone permission, then try again.")
            if winmm.waveInStart(handle):
                raise ListenError("Caret couldn't start recording. Check Windows microphone permission, then try again.")
            deadline = time.monotonic() + SECONDS
            spoke, quiet_from = False, None
            while not self.stop.wait(0.02) and time.monotonic() < deadline:
                _collect(handle, held, heard)
                samples = array.array("h")
                samples.frombytes(heard[: len(heard) - len(heard) % 2])
                on_audio(samples)
                if loud(samples):
                    self.spoke, spoke, quiet_from = True, True, None
                elif spoke:
                    quiet_from = quiet_from or time.monotonic()
                    if time.monotonic() - quiet_from >= PAUSE:
                        self.paused = True
                        break
            winmm.waveInStop(handle)
            winmm.waveInReset(handle)
            _collect(handle, held, heard, done_only=False)
        finally:
            winmm.waveInReset(handle)
            for _, header in held:
                if header.dwFlags & WHDR_PREPARED:
                    winmm.waveInUnprepareHeader(handle, ctypes.byref(header), ctypes.sizeof(header))
            winmm.waveInClose(handle)
        samples = array.array("h")
        samples.frombytes(heard[: len(heard) - len(heard) % 2])
        return samples


def hear(stop: threading.Event, progress: Callable[[int, int], None] = lambda done, size: None, *,
         update: Callable[[str], None] = lambda text: None, silence: threading.Event | None = None) -> str:
    """Download the model if needed, record until `stop` or a pause, and return the words."""
    install(progress)
    threading.Thread(target=warm, daemon=True).start()
    recorder = Recorder()
    recorder.stop = stop
    busy, last = threading.Lock(), [0.0]

    def live(samples: array.array) -> None:
        if len(samples) < RATE // 3 or not loud(samples) or time.monotonic() - last[0] < PARTIAL or not busy.acquire(blocking=False):
            return
        last[0] = time.monotonic()
        snapshot = array.array("h", samples)

        def work():
            try:
                text = transcribe(snapshot)
                if text:
                    update(text)
            except ListenError:
                pass
            finally:
                busy.release()
        threading.Thread(target=work, daemon=True).start()

    samples = recorder.record(live)
    try:
        progress(-1, -1)  # recording finished; transcription is next
        if not recorder.spoke and not any(loud(samples[at:at + RATE // 10]) for at in range(0, len(samples), RATE // 10)):
            return ""  # silence often becomes a filler word such as Okay
        with busy:
            text = transcribe(samples)
        if recorder.paused and silence is not None:
            silence.set()
        return text
    finally:
        samples = array.array("h")
        forget()


def _collect(handle, held, heard: bytearray, done_only: bool = True) -> None:
    for data, header in held:
        if done_only and not header.dwFlags & WHDR_DONE:
            continue
        if header.dwBytesRecorded:
            heard.extend(data.raw[: header.dwBytesRecorded])
        if done_only:
            header.dwBytesRecorded = 0
            header.dwFlags &= WHDR_PREPARED
            winmm.waveInAddBuffer(handle, ctypes.byref(header), ctypes.sizeof(header))


def _migrate() -> None:
    """Moves a speech model saved before each one had its own folder."""
    dest = RECOMMENDED.folder
    if not all((FOLDER / name).is_file() for name in RECOMMENDED.files):
        return
    dest.mkdir(parents=True, exist_ok=True)
    for name in RECOMMENDED.files:
        target = dest / name
        if target.is_file():
            (FOLDER / name).unlink(missing_ok=True)
        else:
            (FOLDER / name).replace(target)


def _recognizer():
    global _ready, _until
    with _lock:
        _until = time.monotonic() + REST
        if _ready is None:
            try:
                import sherpa_onnx
            except ImportError as error:
                raise ListenError("Speech input isn't available in this copy of Caret.") from error
            model = chosen()
            folder = model.folder
            if model.family == "ctc":
                _ready = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
                    model=str(folder / "model.int8.onnx"),
                    tokens=str(folder / "tokens.txt"),
                    num_threads=2,
                )
            else:
                _ready = sherpa_onnx.OfflineRecognizer.from_transducer(
                    encoder=str(folder / "encoder.int8.onnx"),
                    decoder=str(folder / "decoder.int8.onnx"),
                    joiner=str(folder / "joiner.int8.onnx"),
                    tokens=str(folder / "tokens.txt"),
                    num_threads=2,
                    model_type="nemo_transducer",
                )
        return _ready
