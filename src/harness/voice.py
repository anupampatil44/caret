"""One-shot Windows dictation. Uses the speech engine that ships with Windows."""

from __future__ import annotations

import subprocess

from harness.errors import HarnessError


class VoiceError(HarnessError):
    exit_code = 1


_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
$engine.SetInputToDefaultAudioDevice()
$engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds(4)
$engine.BabbleTimeout = [TimeSpan]::FromSeconds(3)
$engine.EndSilenceTimeout = [TimeSpan]::FromSeconds(1)
$result = $engine.Recognize()
if ($result) { Write-Output $result.Text }
"""


def listen_once(timeout: float = 20) -> str:
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", _SCRIPT],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VoiceError("Listening timed out.") from exc
    except OSError as exc:
        raise VoiceError("Windows dictation could not start.") from exc
    text = (completed.stdout or "").strip()
    if text:
        return text
    detail = " ".join((completed.stderr or "").split())
    if detail:
        raise VoiceError(detail[:240])
    raise VoiceError("Didn't catch that.")
