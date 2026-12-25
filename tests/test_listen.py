import array
import io
import tarfile
import threading
from pathlib import Path

from caret import listen, store


def _archive(path: Path, names: tuple[str, ...]) -> None:
    with tarfile.open(path, "w:bz2") as bundle:
        for name in (*names, "README.md"):
            data = name.encode()
            info = tarfile.TarInfo(f"model/{name}")
            info.size = len(data)
            bundle.addfile(info, io.BytesIO(data))


def test_speech_model_starts_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    assert not listen.installed()


def test_install_keeps_only_the_needed_files(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    archive = tmp_path / "model.tar.bz2"

    def fetch(address, target, size, sha256, progress):
        _archive(archive, listen.chosen().files)
        target.write_bytes(archive.read_bytes())
        return target

    monkeypatch.setattr(listen.models, "_fetch", fetch)
    listen.install()
    assert listen.installed() and not (listen.chosen().folder / "README.md").exists()


def test_an_old_speech_folder_is_moved_into_place(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    for name in listen.RECOMMENDED.files:
        (tmp_path / name).write_text("x")
    assert listen.installed()
    assert listen.RECOMMENDED.here() and not (tmp_path / "encoder.int8.onnx").exists()


def test_hear_returns_the_transcript_from_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    folder = tmp_path / listen.RECOMMENDED.id
    folder.mkdir()
    for name in listen.RECOMMENDED.files:
        (folder / name).write_text("x")
    samples = array.array("h", [2000] * listen.RATE)

    class Fake(listen.Recorder):
        def record(self, on_audio=None):
            return samples

    monkeypatch.setattr(listen, "Recorder", Fake)
    monkeypatch.setattr(listen, "warm", lambda: None)
    monkeypatch.setattr(listen, "transcribe", lambda heard, rate=listen.RATE: "open notepad")
    assert listen.hear(threading.Event()) == "open notepad"
    assert list(tmp_path.glob("*.wav")) == []


def test_a_failed_transcription_does_not_write_a_recording(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    folder = tmp_path / listen.RECOMMENDED.id
    folder.mkdir()
    for name in listen.RECOMMENDED.files:
        (folder / name).write_text("x")

    class Fake(listen.Recorder):
        def record(self, on_audio=None):
            return array.array("h", [0] * 160)

    monkeypatch.setattr(listen, "Recorder", Fake)
    monkeypatch.setattr(listen, "warm", lambda: None)

    def boom(heard, rate=listen.RATE):
        raise listen.ListenError("no")

    monkeypatch.setattr(listen, "transcribe", boom)
    try:
        listen.hear(threading.Event())
    except listen.ListenError:
        pass
    assert list(tmp_path.glob("*.wav")) == []


def test_switching_speech_models_downloads_the_one_chosen(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    fetched = []

    def fetch(address, target, size, sha256, progress):
        fetched.append(address)
        _archive(target, listen.SMALLER.files)
        return target

    monkeypatch.setattr(listen.models, "_fetch", fetch)
    listen.use(listen.SMALLER.id)
    assert store.settings()["speech_model"] == listen.SMALLER.id
    assert listen.chosen() == listen.SMALLER and listen.installed()
    assert fetched == [listen.SMALLER.url]
    listen.remove(listen.SMALLER.id)
    assert store.settings()["speech_model"] == listen.RECOMMENDED.id
    assert not listen.SMALLER.here()


def test_stop_listen_does_not_run_the_request(monkeypatch):
    from caret.app import Api
    api = Api()
    api._settings["voice_input"] = True
    ran = []
    monkeypatch.setattr(api, "run", lambda request: ran.append(request))
    monkeypatch.setattr(listen, "installed", lambda: True)
    monkeypatch.setattr(listen, "hear", lambda stop, progress=None, **_: (stop.wait(1), "open calculator")[1])
    assert api.start_listen() == ""
    assert api.stop_listen() == "open calculator" and ran == []


def test_recording_stays_in_memory(monkeypatch):
    opened = []

    def wave_in_open(handle, device, form, callback, instance, flags):
        opened.append(True)
        return 0

    monkeypatch.setattr(listen.winmm, "waveInOpen", wave_in_open)
    monkeypatch.setattr(listen.winmm, "waveInPrepareHeader", lambda *args: 0)
    monkeypatch.setattr(listen.winmm, "waveInAddBuffer", lambda *args: 0)
    monkeypatch.setattr(listen.winmm, "waveInStart", lambda handle: 0)
    monkeypatch.setattr(listen.winmm, "waveInStop", lambda handle: 0)
    monkeypatch.setattr(listen.winmm, "waveInReset", lambda handle: 0)
    monkeypatch.setattr(listen.winmm, "waveInUnprepareHeader", lambda *args: 0)
    monkeypatch.setattr(listen.winmm, "waveInClose", lambda handle: 0)
    recorder = listen.Recorder()
    recorder.stop.set()
    assert recorder.record() == array.array("h") and opened == [True]


def test_live_words_are_sent_while_recording(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    folder = tmp_path / listen.RECOMMENDED.id
    folder.mkdir()
    for name in listen.RECOMMENDED.files:
        (folder / name).write_text("x")
    samples = array.array("h", [2000] * listen.RATE)
    seen = []

    class Fake(listen.Recorder):
        def record(self, on_audio=None):
            on_audio(samples)
            return samples

    monkeypatch.setattr(listen, "Recorder", Fake)
    monkeypatch.setattr(listen, "warm", lambda: None)
    monkeypatch.setattr(listen, "PARTIAL", 0)
    monkeypatch.setattr(listen, "transcribe", lambda heard, rate=listen.RATE: "open notepad")
    assert listen.hear(threading.Event(), update=seen.append) == "open notepad"
    assert "open notepad" in seen


def test_silence_is_not_transcribed_as_okay(tmp_path, monkeypatch):
    monkeypatch.setattr(listen, "FOLDER", tmp_path)
    folder = tmp_path / listen.RECOMMENDED.id
    folder.mkdir()
    for name in listen.RECOMMENDED.files:
        (folder / name).write_text("x")

    class Fake(listen.Recorder):
        def record(self, on_audio=None):
            return array.array("h", [0] * listen.RATE)

    monkeypatch.setattr(listen, "Recorder", Fake)
    monkeypatch.setattr(listen, "warm", lambda: None)
    monkeypatch.setattr(listen, "transcribe", lambda heard, rate=listen.RATE: "Okay")
    assert listen.hear(threading.Event()) == ""


def test_speech_is_louder_than_a_quiet_room():
    assert not listen.loud(array.array("h", [80] * 1600))
    assert listen.loud(array.array("h", [2000] * 1600))


def test_the_speech_model_rests_when_nobody_uses_it(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(listen.time, "monotonic", lambda: clock[0])
    listen._ready, listen._until = object(), clock[0] + listen.REST
    clock[0] += listen.REST - 1
    listen.rest()
    assert listen._ready is not None
    clock[0] += 2
    listen.rest()
    assert listen._ready is None
    listen._ready, listen._until = object(), clock[0] + listen.REST
    listen.leave(30)
    clock[0] += 31
    listen.rest()
    assert listen._ready is None
