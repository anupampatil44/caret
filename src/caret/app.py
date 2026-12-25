"""The desktop app: main window, floating bar, global shortcuts and tray icon."""

from __future__ import annotations

import contextlib
import ctypes
import json
import logging
import os
import sys
import threading
import time
import uuid
import winreg
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import comtypes
import webview

from caret import __version__, account, actions, apps, listen, lookup, memory, models, runtime, screen, store
from caret.agent import Ask, Task, Typed, _HALT, clear_reply
from caret.screen import kernel32, user32

WEB = Path(__file__).parent / "web"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"  # where Task Manager and Windows Settings turn startup apps off
SUGGESTIONS = ["Open Notepad and write hello", "Open Calculator and work out 45 times 12", "Turn on dark mode"]
# Not Ctrl+Alt first: dictation apps often react to those two keys alone, and Windows can't tell us so.
SPARE_KEYS = {"open_keys": ["alt+shift+space", "ctrl+alt+enter", "ctrl+alt+k"], "stop_keys": ["alt+shift+backspace", "ctrl+alt+backspace", "ctrl+alt+end"]}
log = logging.getLogger("caret")

user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
user32.MonitorFromPoint.argtypes, user32.MonitorFromPoint.restype = [wintypes.POINT, wintypes.DWORD], wintypes.HANDLE
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
user32.GetWindowLongW.argtypes, user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int], [wintypes.HWND, ctypes.c_int, wintypes.LONG]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
kernel32.CreateEventW.argtypes, kernel32.CreateEventW.restype = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]


class Api:
    """What the screens can call. Names starting with an underscore are hidden from them."""

    def __init__(self):
        memory.move_old_choices()
        listen.forget()
        self._settings = store.settings()
        self._engine = models.Engine(self._settings["gpu"], lambda: self._quitting or self._push(loaded=self._engine.loaded()))
        # Windows' accessibility interface belongs to one thread, so every task runs on this one.
        self._worker = ThreadPoolExecutor(1, "desk", initializer=comtypes.CoInitialize)
        self._stop, self._answered, self._answer = threading.Event(), threading.Event(), "no"
        self._target: screen.Window | None = None
        self._current: dict | None = None
        self._reads: dict[str, list[str]] = {}
        self._found: dict[str, models.Source] = {}  # files in the model card on screen
        self._undo: list = []
        self._busy = threading.Lock()  # one task or model change at a time
        self._keys = Hotkeys({"open_keys": self.show_bar, "stop_keys": self.stop})
        self._told_problems: list[str] = []
        self._main = self._float = None
        self._quitting = False
        self._drawn = threading.Event()  # the bar's page answered after drawing a frame
        self._listen_stop, self._listen_silence, self._heard, self._listen_error, self._listening = threading.Event(), threading.Event(), "", "", False
        self._trail: list[str] = []
        self._follow = ""

    # State -------------------------------------------------------------------

    def state(self) -> dict:
        return {"version": __version__, "settings": self._settings, "startup": _starts_with_windows(), "suggestions": SUGGESTIONS, "runs": store.history()[::-1][:200],
                "current": self._current, "installed": models.installed(), "models": self._models(), "loaded": self._engine.loaded(), "card": self._card(), "keyProblems": self._keys.problems,
                "keyDefaults": {name: store.DEFAULTS[name] for name in self._keys.actions},
                "notes": self._notes, "apps": self._apps, "connected": bool(account.token()), "speech": listen.installed(), "speeches": self._speeches(), "listening": "",
                "canUndo": bool(self._undo), "followUp": self._follow}

    def _push(self, **changes) -> None:
        for window in (self._main, self._float):
            try:
                window.evaluate_js(f"App.set({json.dumps(changes)})")
            except Exception:
                if not self._quitting:  # then the window is only closing
                    log.warning("a screen couldn't be updated", exc_info=True)

    def _card(self) -> str:
        card = runtime.find_gpu(models.chosen().size) if runtime.SERVER.is_file() else None
        return card[1] if card else ""

    def _models(self) -> list[dict]:
        return [{"id": source.sha256, "job": job, "name": source.repo, "file": source.file, "size": source.size, "license": source.license, "used": source == models.chosen(job),
                 "kind": "recommended" if source == models.DEFAULT[job] else "smaller" if source == models.SMALLER[job] else "added", "here": source.path.is_file()}
                for job in models.DEFAULT for source in models.choices(job)]

    def _speeches(self) -> list[dict]:
        listen.installed()  # moves a model saved in the old folder layout
        current = listen.chosen()
        return [{"id": model.id, "name": model.name, "size": model.size, "license": model.license, "kind": model.kind,
                 "used": model == current, "here": model.here()} for model in listen.choices()]

    # Tasks -------------------------------------------------------------------

    def show_bar(self) -> None:
        if self._current and self._current["status"] in {"working", "asking"}:
            self._place("pill")
            if (self._current["ask"] or {}).get("box"):
                self.take_keys()
            return
        front = screen.front_window()
        if front is None or front.pid == os.getpid():  # opened from Caret's own window, so use the one behind it
            front = next((window for window in screen.list_windows() if window.pid != os.getpid() and not user32.IsIconic(wintypes.HWND(window.handle))), None)
        if front:
            self._target = front
        self._current = None
        self._push(current=None)
        self._place("bar")
        threading.Thread(target=self._warm, daemon=True).start()
        if self._settings["voice_input"] and self._settings["mic_on"]:
            self.start_listen()

    def _look_at_apps(self) -> None:
        """Runs on the desk thread. Notices apps added or removed since last time."""
        apps.load_apps.cache_clear()
        self._apps = sorted(set(apps.allowed_names()))
        self._push(apps=self._apps)
        self._show_notes()

    def _warm(self) -> None:
        if not self._busy.locked():
            self._worker.submit(self._look_at_apps)
        if self._busy.locked() or not models.installed():
            return
        try:
            self._engine.warm(self._worker.submit(apps.allowed_names).result())
        except models.ModelError:
            log.info("warming up failed", exc_info=True)  # a task that needs the model will show the reason
        if self._current is None and not self._shown:  # the bar was closed again while they loaded
            self._engine.leave()
            listen.leave()

    def hide_bar(self) -> None:
        """Park the window off screen. A page that is really hidden stops drawing and comes back blank."""
        self._shown, handle = False, self._handle()
        if self._target and self._target.exists and user32.GetForegroundWindow() == handle:
            _bring_forward(self._target.handle)
        user32.SetWindowPos(handle, None, -32000, -32000, 0, 0, 0x0015)  # keep size and order, no activate
        if self._current is None:
            self._engine.leave()
            listen.leave()
        self._listen_stop.set()

    def dismiss(self) -> None:
        self.hide_bar()
        self._current = None

    def run(self, request: str) -> None:
        request = " ".join(str(request).split())[:1000]
        if _HALT.fullmatch(request):
            self.stop() if self._busy.locked() else self.dismiss()
            return
        if not request or not models.installed() or not self._busy.acquire(blocking=False):
            return
        if not self._settings["ready"]:
            self.save_setting("ready", True)  # used the shortcut before finishing the welcome screen
        if self._late.is_alive():  # a shortcut was being changed, and Stop must work during a task
            self.resume_keys()
        self._stop.clear()
        self._follow = ""
        self._used = time.time()
        self._undo = []
        self._current = {"id": uuid.uuid4().hex[:12], "task": request, "status": "working", "started": time.time(), "steps": [], "message": "", "ask": None, "undo": False, "thought": ""}
        self.hide_bar()  # gives the keyboard back to the app the user was in
        self._push(current=self._current)
        self._place("pill")
        self._worker.submit(self._work, request)

    def _work(self, request: str) -> None:
        current, thought = self._current, runtime.LocalModel.thinking
        try:
            target = self._target
            if target is None or not target.exists:
                front = screen.front_window()
                if front is None or front.pid == os.getpid():
                    front = next((window for window in screen.list_windows() if window.pid != os.getpid() and not user32.IsIconic(wintypes.HWND(window.handle))), None)
                target = front
            task = Task(request, target, self._engine, self._told, self._ask, store.permission, self._remember, self._stop, self._settings["every_step"],
                        self._settings["web_help"], self._settings["ask_search"], self._doing, lambda: store.settings()["super_user"], self._just_done if time.time() - self._done_at < 600 else "", self._thought, tuple(self._trail))
            result = task.run()
            self._undo = result.undo
            if task.opening:
                try:
                    task._window()
                except Exception:
                    pass
            if task.window and task.window.exists:
                self._target = task.window
            if result.status == "done":
                self._just_done, self._done_at = request, time.time()
                window = self._target.title if self._target else ""
                self._trail = [*self._trail, f"{request} → {result.message}" + (f" ({window})" if window else "")][-6:]
            seconds = round(time.time() - current["started"], 1)
            current.update(status=result.status, message=result.message, seconds=seconds, ask=None, undo=bool(result.undo), answer=result.answer)
            self._follow = result.message if result.status == "done" else ""
            # An answer can repeat a message or an amount from the screen, so it's shown once and never saved.
            kept = "Answered on the card. Answers aren't saved." if result.answer else result.message
            store.add_run({"id": current["id"], "at": datetime.now().astimezone().isoformat(timespec="seconds"), "task": request, "status": result.status, "message": kept,
                           "seconds": seconds, "waited": round(result.waited, 1), "thinking": round(runtime.LocalModel.thinking - thought, 1), "device": self._engine.runs_on(), "steps": current["steps"]})
        except Exception:
            log.exception("task failed")
            current.update(status="failed", message="Something went wrong inside Caret. The details are in caret.log.", seconds=0, ask=None)
        finally:
            self._busy.release()
        self._push(current=current, runs=store.history()[::-1][:200], canUndo=bool(self._undo), followUp=self._follow)
        self._show_notes()  # the task may have remembered something
        self._worker.submit(self._read_notes)
        if current and current["status"] == "stopped" and not self._quitting:
            self.dismiss()  # Stop gets Caret out of the way, so the PC is usable again
            self._push(current=None)
        elif current and current["status"] in {"done", "failed"} and not self._quitting:
            self._place("pill")
            if self._settings["voice_input"] and self._settings["mic_on"]:
                self.start_listen()

    def _doing(self, text: str) -> None:
        self._current["doing"] = text
        self._push(current=self._current)

    def _thought(self, text: str) -> None:
        self._current["thought"] = text
        self._push(current=self._current)

    def _told(self, title: str, app: str, read: str) -> None:
        self._current["doing"] = ""
        self._current["steps"].append({"title": title, "app": app, "at": round(time.time() - self._current["started"], 1)})
        self._reads.setdefault(self._current["id"], []).append(read)
        while len(self._reads) > 50:
            self._reads.pop(next(iter(self._reads)))
        self._push(current=self._current)

    def _ask(self, question: Ask) -> str:
        self._answered.clear()
        self._answer = "no"
        self._current.update(status="asking", ask={"title": question.title, "facts": question.facts, "answers": question.answers, "no": question.no, "box": question.box})
        self._front = user32.GetForegroundWindow()
        # The box may only take the keyboard when nobody has touched it or the mouse since they last used Caret.
        # A key pressed in the first second was still meant for the other app, so the page gives the keyboard back.
        free = question.box and _last_input() <= self._used + 0.5
        self._current["ask"]["guard"] = time.time() + 1.2 if free else 0
        self._push(current=self._current)
        self._place("pill")
        if question.box and self._settings["voice_input"] and self._settings["mic_on"]:
            self.start_listen()
        if free:
            _bring_forward(self._handle())
        while not self._answered.wait(15):  # nobody may be there, so don't hold the memory until they are
            self._engine.rest()
            listen.rest()
        if question.box:
            self.give_keys_back()
        self._used = time.time()
        self._current.update(status="working", ask=None)
        self._push(current=self._current)
        return self._answer

    def take_keys(self) -> None:
        """The user clicked the box or pressed the shortcut. This window doesn't get the keyboard from a click alone."""
        _bring_forward(self._handle())

    def give_keys_back(self) -> None:
        if self._front and user32.GetForegroundWindow() == self._handle():
            _bring_forward(self._front)

    def answer(self, value: str) -> None:
        self._answer = str(value)
        self._answered.set()

    def type_answer(self, text: str) -> None:
        """The user's own words. Only for a question about what they meant, so typing can never give permission."""
        text, asked = " ".join(str(text).split())[:300], (self._current or {}).get("ask")
        if text and asked and asked["box"]:
            self._answer = Typed(text)
            self._answered.set()

    def stop(self) -> None:
        self._stop.set()
        self.answer("no")
        if self._current and self._current["status"] in {"working", "asking"}:
            self._push(stopping=True)

    def undo(self) -> None:
        def work():
            try:
                for step in self._undo:
                    step()
                if self._current:
                    self._current.update(message="Undone.", undo=False)
            except Exception as error:
                if self._current:
                    self._current.update(status="failed", message=str(error) if isinstance(error, (actions.ActionError, memory.NoteError)) else "That couldn't be undone.", undo=False)
            self._undo = []
            self._push(current=self._current, canUndo=False)
            self._show_notes()
        self._worker.submit(work)

    def open_run(self, run: str) -> None:
        self.dismiss()
        self.show_main(f"activity/{run}")

    def reads(self, run: str) -> list[str] | None:
        """What Caret read at each step. Kept in memory only, so None after a restart."""
        return self._reads.get(run)

    # Settings ----------------------------------------------------------------

    def set_super_user(self, on: bool) -> None:
        """For the switch in Caret's own window. Tasks only read this setting, and it can't be turned on while one is running."""
        if on is not True or not (self._current and self._current["status"] in {"working", "asking"}):
            store.save("super_user", on is True)
            self._settings = store.settings()
        self._push(settings=self._settings)

    def save_setting(self, key: str, value) -> None:
        if key == "super_user":
            raise ValueError(key)  # only set_super_user may change it
        store.save(key, value)
        self._settings = store.settings()
        if key == "gpu":
            self._engine.device = "auto" if value else None
            self._worker.submit(self._engine.close)
        if key == "mic_on" and not value:
            self._listen_stop.set()
        self._push(settings=self._settings)

    def set_mic(self, on: bool) -> str:
        """Turns the mic on or off and remembers that for the next time the bar opens."""
        store.save("mic_on", bool(on))
        self._settings = store.settings()
        self._push(settings=self._settings)
        if self._settings["mic_on"] and self._settings["voice_input"]:
            return self.start_listen()
        self._listen_stop.set()
        return ""

    def clear_sitting(self) -> None:
        """Forgets this sitting's follow-ups. Activity stays."""
        self._trail, self._just_done, self._done_at, self._follow = [], "", 0.0, ""
        self._push(followUp="")

    def start_listen(self) -> str:
        """Starts recording on a side thread. The bar calls `stop_listen` when the user clicks the mic again."""
        if not self._settings["voice_input"]:
            return "Voice input is off. Turn it on in Settings."
        if not self._settings["mic_on"]:
            return ""
        if self._listening:
            return ""
        self._listen_stop.clear()
        self._listen_silence.clear()
        self._heard = self._listen_error = ""
        self._listening = True
        self._push(heard="", heardError="", voiceTyped=False)

        asking_at_start = bool(self._current and self._current.get("status") == "asking" and (self._current.get("ask") or {}).get("box"))

        def work():
            auto = False
            try:
                if not listen.installed():
                    self._push(listening="Downloading the speech model…")
                    listen.install(lambda done, size: self._push(listening=f"Downloading the speech model, {done * 100 // max(size, 1)}%"))
                if self._listen_stop.is_set():
                    return
                threading.Thread(target=listen.warm, daemon=True).start()
                self._push(listening="Listening…", speech=True)
                self._heard = listen.hear(self._listen_stop, lambda done, size: self._push(
                    listening="Working out what you said…" if done < 0 else f"Downloading the speech model, {done * 100 // max(size, 1)}%"),
                    update=lambda text: self._push(heard=text), silence=self._listen_silence)
                auto = self._listen_silence.is_set() and not self._listen_stop.is_set()
            except (listen.ListenError, models.ModelError) as error:
                self._listen_error = str(error)
                self._push(heardError=self._listen_error)
            finally:
                self._listening = False
                self._push(listening="", heard=self._heard)
            asking = self._current and self._current.get("status") == "asking" and (self._current.get("ask") or {}).get("box")
            if asking_at_start:
                if asking and self._heard and not self._listen_error and (auto or self._listen_stop.is_set()):
                    answers = [tuple(answer) for answer in (self._current.get("ask") or {}).get("answers") or []]
                    if clear_reply(self._heard, answers):
                        self.type_answer(self._heard)
            elif auto and self._heard and not self._listen_error:
                self.run(self._heard)
        threading.Thread(target=work, daemon=True).start()
        return ""

    def stop_listen(self) -> str:
        self._listen_stop.set()
        deadline = time.monotonic() + 25
        while self._listening and time.monotonic() < deadline:
            time.sleep(0.05)
        return self._listen_error or self._heard

    def use_speech(self, model: str) -> None:
        def work():
            listen.use(str(model), self._progress(listen.named(str(model)).name))
            self._push(speech=listen.installed(), speeches=self._speeches())
        self._job(work)

    def remove_speech(self, model: str = "") -> None:
        def work():
            listen.remove(str(model) or None)
            self._push(speech=listen.installed(), speeches=self._speeches())
        self._job(work)

    def pause_keys(self) -> None:
        """Lets the page see every key while the user presses new ones. If the page never says it has finished, the shortcuts come back by themselves."""
        def late():
            self.resume_keys()
            self._push(recording=None)
        self._late.cancel()
        if self._current and self._current["status"] in {"working", "asking"}:
            return  # Stop must work during a task
        self._keys.set({})
        self._late = threading.Timer(20, late)
        self._late.daemon = True
        self._late.start()

    def resume_keys(self) -> None:
        self._late.cancel()
        self._keys.set({name: self._settings[name] for name in self._keys.actions})

    def _keep_keys(self) -> None:
        """Another app can have a shortcut for just a moment, so ask for them again now and then, and say so while one is missing."""
        if self._late.is_alive():
            return  # the user is changing one
        self.resume_keys()
        if self._keys.problems != self._told_problems:
            self._told_problems = self._keys.problems
            log.warning("shortcuts another app has: %s", ", ".join(self._told_problems) or "none any more")
            self._push(keyProblems=self._told_problems)

    def record_keys(self, name: str, held: list[str], code: int) -> None:
        last = next((key for key, number in Hotkeys.KEYS.items() if number == code), "")
        self._use_keys(name, "+".join([*held, last]))

    def reset_keys(self, name: str) -> None:
        self._use_keys(name, store.DEFAULTS[name])

    def _use_keys(self, name: str, keys: str) -> None:
        """Saves a shortcut only if it works, and tells the page what happened."""
        label, wanted = Hotkeys.label(keys), {name: self._settings[name] for name in self._keys.actions}
        problem = Hotkeys.refuse(keys)
        if not problem and Hotkeys.parse(keys) in [Hotkeys.parse(used) for other, used in wanted.items() if other != name]:
            problem = f"{label} is already Caret's other shortcut. Try a different key."
        if not problem:
            self._keys.set({**wanted, name: keys})
            if name in self._keys.problems:
                problem = f"Another app already uses {label}. Try a different key."
            else:
                store.save(name, keys)
                self._settings = store.settings()
        self.resume_keys()
        note = problem or ("" if len(keys.split("+")) > 2 else f"Saved. Other apps won't get {label} while Caret is running.")
        self._push(settings=self._settings, keyProblems=self._keys.problems, keyNote={"name": name, "text": note, "bad": bool(problem)})

    def forget(self) -> None:
        memory.save("")
        store.save("declined", [])
        self.notes()

    def save_notes(self, text: str) -> str:
        """Returns what is wrong, or ""."""
        try:
            memory.save(str(text))
        except memory.NoteError as error:
            return str(error)
        except OSError:
            log.warning("notes not saved", exc_info=True)
            return "The notes file couldn't be saved. Is it open in another app?"
        self.notes()
        return ""

    def notes(self) -> None:
        """Look at the notes again. They may have been changed in another app."""
        self._worker.submit(self._show_notes)
        self._worker.submit(self._read_notes)

    def open_notes(self) -> None:
        if not memory.FILE.is_file():
            memory.save("")
        os.startfile(memory.FILE)

    def _show_notes(self) -> None:
        """Runs on the desk thread, because it looks up apps."""
        self._notes, self._settings = memory.view(), store.settings()
        self._push(notes=self._notes, settings=self._settings)

    def _read_notes(self) -> None:
        """Lets the language model read notes with a wording that the rules don't know. A waiting task goes first."""
        try:
            for line in memory.unclear():
                if self._busy.locked() or not models.installed():
                    return
                memory.learn(self._engine.write(), line)
                self._show_notes()
        except Exception:  # the note stays a hint
            log.warning("a note couldn't be read", exc_info=True)

    def set_permission(self, app: str, answer: str) -> None:
        self._remember(app, answer)

    def _remember(self, app: str, answer: str) -> None:
        store.set_permission(app, answer)
        self._settings = store.settings()
        self._push(settings=self._settings)

    def set_startup(self, on: bool) -> None:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                command = f'"{sys.executable}"' if getattr(sys, "frozen", False) else f'"{Path(sys.executable).with_name("pythonw.exe")}" -m caret'
                winreg.SetValueEx(key, "Caret", 0, winreg.REG_SZ, command + " --hidden")
                with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as approved:
                    winreg.DeleteValue(approved, "Caret")
            elif _starts_with_windows():
                winreg.DeleteValue(key, "Caret")
        self._push(startup=_starts_with_windows())

    def export_history(self) -> dict:
        try:
            return {"note": f"Saved {store.export(actions.personal_folders()['downloads']).name} in Downloads.", "noteBad": False}
        except OSError:
            return {"note": "The file couldn't be saved in Downloads.", "noteBad": True}

    def delete_history(self) -> None:
        store.delete_history()
        self._reads.clear()
        self.clear_sitting()
        self._push(runs=[])

    # Models ------------------------------------------------------------------

    def free_memory(self) -> None:
        def work():
            self._worker.submit(self._engine.close).result()
            listen.close()
        self._job(work)

    def install(self) -> None:
        def work():
            models.install(self._progress("Caret's models"))
            self._push(installed=True, card=self._card(), models=self._models())
        self._job(work)

    def find_model(self, name: str, job: str) -> dict:
        """A card about a model on Hugging Face. Nothing is downloaded until the user chooses a file."""
        try:
            found = models.preview(str(name), job)
        except models.ModelError as error:
            return {"error": str(error), "other": getattr(error, "other", None)}
        self._found = {source.sha256: source for source in found.sources}
        files = [{"id": source.sha256, "file": Path(source.file).name, "size": source.size, "room": models.room(source)} for source in found.sources[:5]]
        return {"name": found.sources[0].repo, "link": f"{models.SITE}/{found.sources[0].repo}", "maker": found.maker, "madeFrom": found.made_from, "parameters": found.parameters,
                "downloads": found.downloads, "likes": found.likes, "updated": found.updated, "license": found.sources[0].license, "problem": found.problem, "advice": found.advice, "files": files,
                "gate": found.gate, "gateText": account.SAY.get(found.gate, ""), "byHand": found.by_hand}

    def connect(self, token: str) -> str:
        """Saves a Hugging Face token. Returns what went wrong, or nothing."""
        try:
            account.connect(str(token))
        except models.ModelError as error:
            return str(error)
        self._push(connected=True)
        return ""

    def disconnect(self) -> None:
        def work():
            account.disconnect()
            self._push(connected=False)
        self._job(work)

    def add_model(self, model: str, job: str) -> None:
        self._job(lambda: self._try_model(self._found[model], job))

    def open_link(self, link: str) -> None:
        if str(link).startswith(models.SITE + "/") or link in lookup.LINKS:
            os.startfile(link)

    def use_model(self, model: str, job: str) -> None:
        self._job(lambda: self._try_model(self._source(model, job), job))

    def keep_model(self) -> None:
        """Use a model that did badly in the quick check, because the user said so."""
        def work():
            models.use(*self._offered)
            self._push(models=self._models())
        self._job(work)

    def remove_model(self, model: str, job: str) -> None:
        def work():
            source = self._source(model, job)
            self._worker.submit(self._engine.close).result()
            models.remove(source, job)
            self._push(models=self._models())
        self._job(work)

    def _source(self, model: str, job: str) -> models.Source:
        return next(source for source in models.choices(job) if source.sha256 == model)

    def _try_model(self, source: models.Source, job: str) -> None:
        models.download(source, self._progress(source.repo))
        self._push(job={"title": f"Checking {source.repo}"})

        def test() -> models.Report:
            self._engine.close()  # make room
            with models.load(source, self._engine.device, job) as model:
                return models.check(model) if job == "decide" else models.check_steps(model)
        report = self._worker.submit(test).result()
        self._offered = (source, job)
        if report.good:
            models.use(source, job)
        self._push(models=self._models(), checked={"name": source.repo, "right": report.right, "total": report.total, "seconds": round(report.seconds, 2), "good": report.good})

    def _job(self, work) -> None:
        """Run a download or model change in the background, with one place for errors."""
        def run():
            if not self._busy.acquire(blocking=False):
                return self._push(jobError="Caret is busy. Try again when it has finished.")
            try:
                self._push(jobError="", checked=None)
                work()
            except (models.ModelError, listen.ListenError) as error:
                self._push(jobError=str(error))
            except Exception:
                log.exception("model job failed")
                self._push(jobError="Something went wrong. The details are in caret.log.")
            finally:
                self._busy.release()
                self._push(job=None)
        threading.Thread(target=run, daemon=True).start()

    def _progress(self, title: str):
        last = [0.0]

        def progress(done: int, total: int) -> None:
            if time.monotonic() - last[0] > 0.25 or done == total:
                last[0] = time.monotonic()
                self._push(job={"title": f"Downloading {title}", "done": done, "total": total})
        return progress

    # Windows -----------------------------------------------------------------

    def title_bar(self, dark: bool) -> None:
        """Without this it follows Windows, even when Caret's own theme is different."""
        if self._main:
            screen.dwmapi.DwmSetWindowAttribute(int(self._main.native.Handle.ToInt64()), 20, ctypes.byref(ctypes.c_int(dark)), 4)

    def resize(self, height: int) -> None:
        self._height = max(60, min(int(height), 900))
        if self._shown:
            self._place(self._shape, focus=False)

    def show_main(self, page: str = "") -> None:
        self._main.show()
        self._main.restore()
        _bring_forward(int(self._main.native.Handle.ToInt64()))
        if page:
            self._push(page=page)

    def quit(self) -> None:
        self._quitting = True
        self.stop()
        self._engine.close(wait=2)
        listen.close()
        for window in list(webview.windows):  # includes a search that is still open
            window.destroy()

    _height, _shape, _shown, _offered = 330, "bar", False, (models.RECOMMENDED, "decide")
    _late = threading.Timer(0, print)  # brings the shortcuts back, see pause_keys
    _notes = {"text": "", "file": str(memory.FILE), "lines": []}
    _apps = []
    _just_done, _done_at = "", 0.0  # what a follow-up such as "add more" is about
    _used, _front = 0.0, None  # when the user last used Caret, and the window they were in before a question

    def _handle(self) -> int:
        return int(self._float.native.Handle.ToInt64())

    def _place(self, shape: str, focus: bool = True) -> None:
        """The bar sits above the taskbar and takes the keyboard. The pill sits bottom right and must not."""
        opening, changed = not self._shown, self._shape != shape
        self._shape, self._shown = shape, True
        handle, point, info = self._handle(), wintypes.POINT(), (wintypes.DWORD * 10)(40)
        user32.GetCursorPos(ctypes.byref(point))
        user32.GetMonitorInfoW(user32.MonitorFromPoint(point, 2), info)
        left, top, right, bottom = (ctypes.c_long(value).value for value in info[5:9])
        scale = user32.GetDpiForWindow(handle) / 96
        width, height = int((680 if shape == "bar" else 440) * scale), int(self._height * scale)
        x = left + (right - left - width) // 2 if shape == "bar" else right - width - int(16 * scale)
        y = bottom - height - int(16 * scale)  # both shapes keep their bottom edge, so the bar grows upward
        # One pixel too tall when opening. The page answers with its real height, and that resize makes Windows show a fresh picture.
        user32.SetWindowPos(handle, wintypes.HWND(-1), x, y, width, height + opening, 0x0010)  # no activate
        if opening or changed:  # before asking the page for anything, because a stuck page never answers
            threading.Thread(target=self._check_drawn, daemon=True).start()
        if focus and shape == "bar":
            _bring_forward(handle)
            self._float.evaluate_js("App.focusBar()")

    def drawn(self) -> None:
        self._drawn.set()

    def _check_drawn(self) -> None:
        """Makes sure the bar isn't a blank box: its page must answer after drawing a frame, or it is loaded again, once."""
        self._drawn.clear()
        for last in (False, True):
            end = time.monotonic() + (15 if last else 3)
            while self._shown and not self._quitting and time.monotonic() < end:
                threading.Thread(target=self._ask_drawn, daemon=True).start()  # asking a stuck page never returns
                if self._drawn.wait(1) and not self._blank():
                    return
                self._drawn.clear()
                time.sleep(0.05)
            if not self._shown or self._quitting:
                return
            log.warning("The bar still draws nothing after loading it again." if last else "The bar drew nothing for 3 seconds. Loading it again.")
            if not last:
                self._reload_bar()

    def _blank(self) -> bool:
        try:
            return screen.blank(self._handle())
        except Exception:
            return False

    def _ask_drawn(self) -> None:
        try:
            self._float.evaluate_js("App.state && App.drawn()")
        except Exception:  # still loading
            log.info("the bar's page didn't answer", exc_info=True)

    def _reload_bar(self) -> None:
        from System import Action
        form = self._float.native
        form.BeginInvoke(Action(form.browser.webview.Reload))

    def _ready(self, hidden: bool) -> None:
        """Runs once the windows exist."""
        for window in (self._main, self._float):
            window.events.loaded.wait(30)
        handle = self._handle()
        user32.ShowWindow(handle, 0)  # the taskbar only notices the new style when the window reappears
        user32.SetWindowLongW(handle, -20, user32.GetWindowLongW(handle, -20) & ~0x40000 | 0x80)  # no taskbar button
        user32.ShowWindow(handle, 4)
        screen.dwmapi.DwmSetWindowAttribute(handle, 33, ctypes.byref(ctypes.c_int(2)), 4)  # rounded corners on Windows 11
        self.hide_bar()
        self._tray()
        self.resume_keys()
        for name, spare in SPARE_KEYS.items():
            for keys in spare:  # another app has the usual shortcut, so take the next free one
                if name in self._keys.problems and self._settings[name] in spare:
                    self._use_keys(name, keys)
        self._push(keyProblems=self._keys.problems, keyNote=None)
        if not hidden or not models.installed():
            self.show_main()
        self._worker.submit(self._look_at_apps)  # also makes the first "open…" quick
        while not self._quitting:
            time.sleep(15)
            self._keep_keys()
            self._worker.submit(self._engine.rest)
            listen.rest()

    def _tray(self) -> None:
        import clr
        clr.AddReference("System.Windows.Forms")
        clr.AddReference("System.Drawing")
        from System import Action
        from System.Drawing import Icon
        from System.Windows.Forms import ContextMenuStrip, MouseButtons, NotifyIcon

        def later(work):  # menu clicks arrive on the window thread, which must not wait for the page
            return lambda *_: threading.Thread(target=work, daemon=True).start()

        def build():
            icon, menu = NotifyIcon(), ContextMenuStrip()
            for label, work in (("Ask Caret", self.show_bar), ("Open Caret", self.show_main), ("Quit", self.quit)):
                menu.Items.Add(label).Click += later(work)
            icon.Icon, icon.Text, icon.ContextMenuStrip, icon.Visible = Icon(str(WEB / "caret.ico")), "Caret", menu, True
            icon.MouseClick += lambda _, event: later(self.show_main)() if event.Button == MouseButtons.Left else None
            self._main.events.closed += lambda: icon.Dispose()
            self._icon = icon
        self._main.native.Invoke(Action(build))

    def _closing(self) -> bool:
        if not self._quitting:
            self._main.hide()  # keep running in the tray
            threading.Thread(target=self.resume_keys, daemon=True).start()
            if not self._settings["told_tray"]:
                self._icon.ShowBalloonTip(10000, "Caret is still running", "It's in the tray, next to the clock, so your shortcut keeps working. To close it completely, right-click its icon and choose Quit.", self._icon.BalloonTipIcon)
                threading.Thread(target=self.save_setting, args=("told_tray", True), daemon=True).start()  # updates the page, which this thread has to draw
        return self._quitting


class Hotkeys:
    """Global shortcuts. Windows delivers them to the thread that asked, so they get their own."""

    # No Tab or Escape: Windows needs them with every held key.
    # shortcut: the signs are named as on a US keyboard, ask Windows for the names if that confuses people.
    KEYS = {"space": 0x20, "enter": 0x0D, "backspace": 0x08, "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
            "pause": 0x13, "scroll lock": 0x91, ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0, "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
            **{f"f{n}": 0x6F + n for n in range(1, 25)}, **{f"num {n}": 0x60 + n for n in range(10)}, **{key: ord(key.upper()) for key in "abcdefghijklmnopqrstuvwxyz0123456789"}}
    EXTRA = {f"f{n}" for n in range(13, 25)}  # only on special keyboards, so no app needs them
    ONE_HELD = {"space", "pause", "scroll lock", *(f"f{n}" for n in range(1, 13) if n != 4)}  # enough with Ctrl or Alt alone
    HELD = {"alt": 1, "ctrl": 2, "shift": 4}

    def __init__(self, actions: dict):
        self.actions, self.problems, self._wanted = actions, [], {}
        self._done, self._thread, self._lock = threading.Event(), None, threading.Lock()

    def set(self, wanted: dict[str, str]) -> None:
        with self._lock:
            self._wanted = wanted
            self._done.clear()
            if self._thread is None:
                self._thread = threading.Thread(target=self._loop, daemon=True)
                self._thread.start()
            else:
                user32.PostThreadMessageW(self._thread.native_id, 0x8000, 0, 0)
            self._done.wait(3)

    @staticmethod
    def label(keys: str) -> str:
        return "+".join(key.capitalize() for key in keys.split("+"))

    @classmethod
    def refuse(cls, keys: str) -> str:
        """Why these keys can't be a shortcut and what to try, or nothing when they can."""
        *held, last = keys.split("+")
        if set(held) - set(cls.HELD):
            return "Windows keeps shortcuts with the Windows key for itself. Try Ctrl, Alt or Shift."
        if last not in cls.KEYS:
            return "Caret can't use that key. Try a letter or a number, such as Alt+Shift+K."
        if len(set(held)) > 1 or last in cls.EXTRA or (last in cls.ONE_HELD and set(held) & {"ctrl", "alt"}):
            return ""
        return f"Other apps need {cls.label(keys)}. Try {cls.label(f'alt+shift+{last}')}."

    @classmethod
    def parse(cls, keys: str) -> tuple[int, int] | None:
        *held, last = keys.split("+")
        return None if cls.refuse(keys) else (sum(cls.HELD[name] for name in set(held)), cls.KEYS[last])

    def _loop(self) -> None:
        self._register()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x8000:
                self._register()
            elif message.message == 0x0312:
                threading.Thread(target=list(self.actions.values())[message.wParam], daemon=True).start()

    def _register(self) -> None:
        self.problems = []
        for number, name in enumerate(self.actions):
            user32.UnregisterHotKey(None, number)
        for number, name in enumerate(self.actions):
            if name not in self._wanted:
                continue  # paused
            keys = self.parse(self._wanted[name])
            if keys is None or not user32.RegisterHotKey(None, number, keys[0] | 0x4000, keys[1]):
                self.problems.append(name)
        self._done.set()


def _bring_forward(handle: int) -> None:
    user32.keybd_event(0xE8, 0, 0, None)  # see hands.focus
    user32.keybd_event(0xE8, 0, 2, None)
    user32.SetForegroundWindow(handle)


def _last_input() -> float:
    """When the keyboard or mouse was last used, by the user or by Caret, on the clock of time.time()."""
    info = (wintypes.UINT * 2)(8)
    user32.GetLastInputInfo(info)
    return time.time() - ((kernel32.GetTickCount() - info[1]) & 0xFFFFFFFF) / 1000


def _starts_with_windows() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if not winreg.QueryValueEx(key, "Caret")[0]:
                return False
    except OSError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as key:
            return not winreg.QueryValueEx(key, "Caret")[0][0] & 1  # an odd first byte means turned off
    except (OSError, IndexError):
        return True


def check() -> int:
    """Loads the real page in a hidden window, and tries the language model if it's here. Proves that a packaged copy has everything it needs."""
    api, worked = Api(), []
    window = webview.create_window("Caret check", (WEB / "index.html").as_uri() + "#main", js_api=api, hidden=True)

    def look():
        if window.events.loaded.wait(60):
            for _ in range(50):
                time.sleep(0.2)
                if window.evaluate_js("document.querySelector('#root').childElementCount") and api._worker.submit(apps.load_apps).result():
                    worked.append(True)
                    break
        window.destroy()
    webview.start(look)
    if not worked:
        return 1
    if models.installed():
        with models.load(job="write") as model:
            return 0 if models.check_steps(model).good else 2
    return 0


def start(hidden: bool = False) -> int:
    # A second launch asks the running copy to open its window, then exits.
    wake = kernel32.CreateEventW(None, False, False, "Local\\CaretOpen")
    if ctypes.get_last_error() == 183:
        kernel32.SetEvent(wake)
        return 0
    runtime.HOME.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=runtime.HOME / "caret.log", filemode="w", level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    api = Api()
    page = (WEB / "index.html").as_uri()
    api._main = webview.create_window("Caret", page + "#main", js_api=api, width=1040, height=720, min_size=(560, 480), hidden=True)
    api._float = webview.create_window("Caret bar", page + "#float", js_api=api, x=-32000, y=-32000, width=680, height=330, min_size=(100, 40), frameless=True, easy_drag=False, on_top=True, focus=False)
    api._main.events.closing += api._closing

    def listen():
        while True:
            kernel32.WaitForSingleObject(wake, 0xFFFFFFFF)
            api.show_main()
    threading.Thread(target=listen, daemon=True).start()
    webview.start(api._ready, (hidden,), icon=str(WEB / "caret.ico"))
    api._engine.close(wait=2)
    listen.close()
    os._exit(0)  # don't wait for a download or a model that is still answering
