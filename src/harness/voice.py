"""Dictation inside this process. Parakeet turns the recording into words."""

from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

from harness.errors import HarnessError


class VoiceError(HarnessError):
    exit_code = 1


def dictate(cancel: threading.Event | None = None, on_update=None) -> str:
    """Record from the microphone and transcribe it with Parakeet on this PC."""
    update = on_update or (lambda *_args: None)
    pcm, heard = _record(cancel, update)
    if not pcm:
        raise VoiceError("The microphone did not record. Check Windows sound settings.")
    if not heard:
        raise VoiceError(
            "Microphone Array is silent. Unmute it in Windows sound settings, then try again."
        )
    update("phase", "Transcribing with Parakeet")
    from harness.parakeet import transcribe

    text = transcribe(pcm, on_update=update)
    if not text:
        raise VoiceError("Parakeet didn't return a transcript.")
    return text


def listen_once(timeout: float = 8, cancel: threading.Event | None = None) -> str:
    import comtypes.client

    class Handler:
        def __init__(self):
            self.text = ""

        def Recognition(self, _stream_number, _stream_position, _recognition_type, result):
            try:
                self.text = str(result.PhraseInfo.GetText() or "").strip()
            except Exception:
                self.text = ""

    handler = Handler()
    context = _in_process_context()
    from comtypes.gen import SpeechLib

    connection = comtypes.client.GetEvents(context, handler, interface=SpeechLib._ISpeechRecoContextEvents)
    grammar = context.CreateGrammar(0)
    try:
        grammar.DictationLoad()
        grammar.DictationSetState(1)
    except Exception as exc:
        raise VoiceError("Windows dictation could not start.") from exc
    try:
        deadline = time.time() + timeout
        while time.time() < deadline and not handler.text:
            if cancel is not None and cancel.is_set():
                raise VoiceError("Stopped.")
            _pump_messages()
            time.sleep(0.05)
    finally:
        try:
            grammar.DictationSetState(0)
        except Exception:
            pass
        del connection
    if not handler.text:
        raise VoiceError("Didn't catch that.")
    return handler.text


def pcm_to_wav(pcm: bytes, rate: int = 16000) -> bytes:
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm)
    return buf.getvalue()


def _record(cancel: threading.Event | None, update, seconds: float = 16.0) -> tuple[bytes, bool]:
    """Record 16 kHz mono until the square is pressed, speech ends, or time runs out."""
    winmm = ctypes.WinDLL("winmm")

    class WAVEFORMATEX(ctypes.Structure):
        _fields_ = [
            ("wFormatTag", wintypes.WORD),
            ("nChannels", wintypes.WORD),
            ("nSamplesPerSec", wintypes.DWORD),
            ("nAvgBytesPerSec", wintypes.DWORD),
            ("nBlockAlign", wintypes.WORD),
            ("wBitsPerSample", wintypes.WORD),
            ("cbSize", wintypes.WORD),
        ]

    class WAVEHDR(ctypes.Structure):
        _fields_ = [
            ("lpData", ctypes.c_void_p),
            ("dwBufferLength", wintypes.DWORD),
            ("dwBytesRecorded", wintypes.DWORD),
            ("dwUser", ctypes.c_size_t),
            ("dwFlags", wintypes.DWORD),
            ("dwLoops", wintypes.DWORD),
            ("lpNext", ctypes.c_void_p),
            ("reserved", ctypes.c_void_p),
        ]

    fmt = WAVEFORMATEX(1, 1, 16000, 32000, 2, 16, 0)
    device = wintypes.HANDLE()
    opened = winmm.waveInOpen(ctypes.byref(device), 0xFFFFFFFF, ctypes.byref(fmt), None, None, 0)
    if opened != 0:
        raise VoiceError(f"The microphone did not open ({opened}).")
    chunk = 3200
    headers: list[tuple[WAVEHDR, ctypes.Array]] = []
    pieces: list[bytes] = []
    heard = False
    quiet_at: float | None = None
    try:
        for _ in range(6):
            buf = ctypes.create_string_buffer(chunk)
            header = WAVEHDR(ctypes.addressof(buf), chunk, 0, 0, 0, 0, None, None)
            winmm.waveInPrepareHeader(device, ctypes.byref(header), ctypes.sizeof(header))
            winmm.waveInAddBuffer(device, ctypes.byref(header), ctypes.sizeof(header))
            headers.append((header, buf))
        winmm.waveInStart(device)
        deadline = time.time() + seconds
        while time.time() < deadline:
            if cancel is not None and cancel.is_set():
                break
            level = 0.0
            for header, buf in headers:
                if header.dwFlags & 1:  # WHDR_DONE
                    recorded = bytes(buf[: header.dwBytesRecorded])
                    pieces.append(recorded)
                    level = max(level, _rms(recorded))
                    header.dwFlags = 0
                    header.dwBytesRecorded = 0
                    winmm.waveInAddBuffer(device, ctypes.byref(header), ctypes.sizeof(header))
            update("level", level)
            if level > 0.008:
                heard = True
                quiet_at = None
            elif heard:
                quiet_at = quiet_at or time.time()
                if time.time() - quiet_at > 1.2:
                    break
            time.sleep(0.05)
    finally:
        winmm.waveInStop(device)
        winmm.waveInReset(device)
        for header, buf in headers:
            if header.dwBytesRecorded:
                pieces.append(bytes(buf[: header.dwBytesRecorded]))
            winmm.waveInUnprepareHeader(device, ctypes.byref(header), ctypes.sizeof(header))
        winmm.waveInClose(device)
    return b"".join(pieces), heard


def _rms(pcm: bytes) -> float:
    if len(pcm) < 2:
        return 0.0
    count = len(pcm) // 2
    total = 0
    for index in range(0, count * 2, 2):
        sample = int.from_bytes(pcm[index : index + 2], "little", signed=True)
        total += sample * sample
    return (total / count) ** 0.5 / 32768


def _sapi_listen(cancel, update, timeout: float) -> str:
    import comtypes.client

    class Handler:
        def __init__(self):
            self.text = ""

        def Hypothesis(self, _stream_number, _stream_position, result):
            try:
                update("partial", str(result.PhraseInfo.GetText() or "").strip())
            except Exception:
                return

        def Recognition(self, _stream_number, _stream_position, _recognition_type, result):
            try:
                self.text = str(result.PhraseInfo.GetText() or "").strip()
            except Exception:
                self.text = ""

    handler = Handler()
    context = _in_process_context()
    from comtypes.gen import SpeechLib

    connection = comtypes.client.GetEvents(context, handler, interface=SpeechLib._ISpeechRecoContextEvents)
    grammar = context.CreateGrammar(0)
    try:
        grammar.DictationLoad()
        grammar.DictationSetState(1)
    except Exception as exc:
        raise VoiceError("Windows dictation could not start.") from exc
    try:
        deadline = time.time() + timeout
        while time.time() < deadline and not handler.text:
            if cancel is not None and cancel.is_set():
                raise VoiceError("Stopped.")
            _pump_messages()
            time.sleep(0.05)
    finally:
        try:
            grammar.DictationSetState(0)
        except Exception:
            pass
        del connection
    if not handler.text:
        raise VoiceError("Didn't catch that.")
    return handler.text


def _in_process_context():
    """Own the microphone inside this process. The shared recognizer opens Windows speech UI."""
    import comtypes.client

    recognizer = comtypes.client.CreateObject("SAPI.SpInprocRecognizer")
    inputs = recognizer.GetAudioInputs()
    if inputs.Count < 1:
        raise VoiceError("No microphone is available.")
    recognizer.AudioInput = inputs.Item(0)
    return recognizer.CreateRecoContext()


def _pump_messages() -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    message = wintypes.MSG()
    while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))
