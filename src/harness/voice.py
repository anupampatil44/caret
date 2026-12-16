"""Dictation through Windows SAPI, inside this process. No console window is created."""

from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

from harness.errors import HarnessError


class VoiceError(HarnessError):
    exit_code = 1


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
