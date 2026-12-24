"""Carries out one request.

    request -> steps -> for each step: a built-in action, a known recipe, or the decision model
                        choosing controls one at a time -> approval if risky -> do it -> check

The models only ever suggest. This file decides what needs approval, and does the work.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal, NoReturn, Protocol

from caret import actions, apps, hands, lookup, memory, planner, screen, sites, store
from caret.picker import Choice, Model, choose
from caret.screen import Control, Window

MOST_CLICKS = 5  # per step
GUESS = "This is Caret's best guess at what you mean."
FINISHED = ("Look at the task and what was done so far. Has the whole task been carried out?",
            "yes: what was done completes the task", "no: something in the task still has to be done")
# Never controlled, whatever the user's permissions say.
OFF_LIMITS = re.compile(r"1password|bitwarden|keepass|lastpass|dashlane|nordpass|protonpass|credential|taskmgr|regedit|mmc|cmd\.exe|conhost|powershell|pwsh", re.IGNORECASE)
RISKY = re.compile(r"\b(?:send|submit|post|publish|share|reply all|buy|pay|purchase|order|checkout|check out|book|subscribe|donate|transfer|delete|remove|erase|discard|clear all"
                   r"|empty|reset|format|uninstall|install|update now|restart|shut down|sign (?:in|out|up)|log (?:in|out)|allow|accept|agree|confirm|authorize|replace"
                   r"|overwrite|don['’]t save|yes|call|join)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Ask:
    """Something the user must answer. `answers` are (value, label) pairs, with "no" always available."""

    title: str
    facts: list[tuple[str, str]]
    answers: list[tuple[str, str]]
    no: str = "No"


@dataclass
class Result:
    status: Literal["done", "failed", "stopped"]
    message: str
    undo: list[Callable[[], None]] = field(default_factory=list)


class Stopped(Exception):
    pass


class CannotDo(Exception):
    """This step can't be done. The message is safe to show and says what to do next."""


class Confused(CannotDo):
    """Caret doesn't know what this means, so the user may get a question instead of an error.

    `words` might help in a web search. `name` means they are a name, which Caret can look up itself.
    """

    def __init__(self, message: str, words: str = "", name: bool = False):
        super().__init__(message)
        self.words, self.name = words, name


class Models(Protocol):
    def decide(self) -> Model: ...
    def write(self): ...


@dataclass
class Task:
    request: str
    window: Window | None  # the window the user was in when they asked
    models: Models
    tell: Callable[[str, str, str], None]  # (what happened, app, what was read)
    ask: Callable[[Ask], str]
    permission: Callable[[str], str]  # app -> "allow", "ask" or "never"
    remember: Callable[[str, str], None]
    stop: threading.Event
    every_step: bool = False
    web_help: str = "off"  # or the service that looks up unknown names
    ask_search: bool = False
    doing: Callable[[str], None] = lambda text: None  # what is happening right now

    def __post_init__(self):
        self.undo: list[Callable[[], None]] = []
        self.allowed: set[str] = set()
        self.said: list[str] = []
        self.opening: tuple[str, set[int]] | None = None
        self.in_app = self.typed = self.guess = self.asked = self.from_web = False
        self.original = " ".join(self.request.split())
        self.lesson: tuple[str, str] | None = None  # a note worth keeping, and the question to ask first
        self.notes = memory.for_model(self.original)

    def run(self) -> Result:
        try:
            if about := memory.asked(self.original):
                return self._note(*about)
            try:
                steps = self._steps()
            except Confused as error:
                picked = self._ask_back(error)  # the user read this in full before picking it
                steps, self.request = [picked] if picked == self.request else None, picked
                steps = steps or self._steps()
            for number, step in enumerate(steps):
                self._check()
                try:
                    finished = self._do(step)
                except Confused as error:
                    finished = self._do(self._ask_back(error))
                if not finished:
                    left = steps[number + 1 :]
                    self.said.append("Make the change there." + (f" I stopped before: {'; '.join(left)}." if left else ""))
                    break
            said = " ".join(self.said[-2:])
            self._learn(said)
            return Result("done", said, self.undo)
        except Stopped:
            return Result("stopped", "Stopped. Nothing more will happen.", self.undo)
        except Exception as error:
            # Every expected error carries a message written for the user. Anything else is a bug.
            known = isinstance(error, (CannotDo, actions.ActionError, hands.HandsError, planner.ModelError, memory.NoteError))
            return Result("failed", str(error) if known else f"Something went wrong inside Caret ({type(error).__name__}).", self.undo)

    # When Caret is confused ----------------------------------------------------

    def _ask_back(self, error: Confused) -> str:
        """One question about what the user meant, and the answer they picked. It then runs like any other step."""
        if self.asked:
            raise CannotDo(str(error)) from error
        self.asked, found = True, []
        online = self.web_help in lookup.SERVICES
        if error.words and not error.name:  # lost inside an app, where only the user can search for help
            if online:
                self._browser(error, error.words, str(error))
            raise CannotDo(str(error)) from error
        words = lookup.sendable(error.words, self.original) if online and error.name and not self._is_file(error.words) else ""
        if words and not (found := self._look_up(error, words)):
            self._browser(error, words, f"I couldn't find out what “{words}” is.")
        self.from_web = bool(found)
        try:
            question, answers = planner.clarify(self.models.write(), self.request, apps.allowed_names(), found, self.notes)
        except planner.ModelError:
            question, answers = "", []
        self._check()
        answers = good_answers(self.request, [*everyday_answers(self.request), *answers], found)
        browser = [("browser", "Search in my browser")] if found else []
        # Without a name to look up, it may be about the window the user was in.
        here = [(self.request, f"It's something in {app_name(self.window)}")] if self.window and not error.words else []
        if not answers and not here:
            if browser:
                self._browser(error, words, f"I couldn't find out what “{words}” is.")
            raise CannotDo(str(error)) from error
        facts = [("You said", self.request), *([("Looked up", f"“{words}” with {lookup.SERVICES[self.web_help]}")] if found else [])]
        choice = self.ask(Ask(good_question(question, words if found else ""), facts, [*((answer, answer[0].upper() + answer[1:]) for answer in answers), *here, *browser], "None of these"))
        self._check()
        if choice == "browser":
            self._search_browser(error, words)
        if choice not in [*answers, *(value for value, _ in here)]:
            raise CannotDo("Nothing was done. Try saying it another way.")
        if opening := _OPENING.fullmatch(choice):
            self._explained(opening[1])
        return choice

    def _look_up(self, error: Confused, words: str) -> list[str]:
        """Searches the web by itself. `words` is all that is sent, and Activity shows it."""
        service = lookup.SERVICES[self.web_help]
        if self.ask_search or self.every_step:
            choice = self.ask(Ask(str(error), [("Words to send", words), ("Send to", service)], [("look", f"Look it up with {service}"), ("browser", "Search in my browser")]))
            self._check()
            if choice == "browser":
                self._search_browser(error, words)
            if choice != "look":
                raise CannotDo(str(error)) from error
        self.doing(f"Searching the web for “{words}”")
        found = lookup.look_up(words, self.web_help, self.stop)
        self._told(f"Searched the web for “{words}” with {service}", "Web", "\n".join(found) or "Nothing useful came back.")
        self._check()
        return found

    def _is_file(self, name: str) -> bool:
        try:
            return bool(actions._find(name, list(actions.personal_folders().values()), seconds=1))
        except actions.ActionError:  # too many files to be sure
            return False

    def _browser(self, error: Confused, words: str, why: str) -> NoReturn:
        choice = self.ask(Ask(why, [("Words to send", words)], [("browser", "Search in my browser")]))
        self._check()
        if choice == "browser":
            self._search_browser(error, words)
        raise CannotDo(str(error)) from error

    def _search_browser(self, error: Confused, words: str) -> NoReturn:
        actions.web_search(words).run()
        self._told(f"Searched the web for “{words}”", "Browser", "")
        raise CannotDo("I didn't know how to do that, so I opened a web search for it.") from error

    # Remembering ---------------------------------------------------------------

    def _explained(self, name: str) -> None:
        """The user picked what "my journal" means, so it may be worth remembering."""
        mine, app = _PERSONAL.fullmatch(self.original), apps.resolve_app(name)
        if mine and app and app.name.casefold() != mine[1].casefold():
            self._offer(sites.everyday(mine[1]) or mine[1].casefold(), app.name)

    def _learn(self, said: str) -> None:
        """Offers to remember what the user just showed. Nothing is saved without a yes, or when the web helped."""
        if self.lesson is None or self.from_web:
            return
        (line, title), declined = self.lesson, store.settings()["declined"]
        if line in declined:
            return
        answer = self.ask(Ask(title, [("Done", said), ("Saves this note", line), ("Change it later", "Settings, Memory")], [("yes", "Always")]))
        if answer == "yes":
            memory.add(line)
        elif not self.stop.is_set():  # Stop isn't an answer
            store.save("declined", [*declined, line])

    def _offer(self, what: str, title: str, browser: str = "") -> None:
        where = f"{title} in {browser.title()}" if browser else title
        self.lesson = memory.sentence(what, title, browser), f"Always use {title} for websites?" if what == "browser" else f"Always open {where} for “{what}”?"

    def _note(self, what: str, text: str) -> Result:
        """Carries out "remember that…" and "forget…". Only the user's own request gets here, never a step from a model."""
        if what == "remember":
            earlier = {note.text for note in memory.notes() if note.replaced}
            undo = memory.add(text)
            if text in memory.unclear():
                try:
                    memory.learn(self.models.write(), text)
                except planner.ModelError:
                    pass  # it stays a hint
            note = next(note for note in memory.notes() if note.text == text)
            now = next((other.text for other in memory.notes() if other.replaced and other.text not in earlier), "")
            said = f"Saved “{text}” " + (f"Understood as: {note.means}." if note.means else note.problem or "Used as a hint, because it doesn't say what to open.")
            said += f" It replaces “{now}”" if now else ""
        else:
            everything = text.casefold() in {"everything", "all of it", "all my notes"}
            gone = memory.lines() if everything else memory.matching(text)
            if not gone:
                raise CannotDo(f"There's no note about “{text}”. You can see them all in Settings, under Memory.")
            if everything or self.every_step:
                self._approve(f"Forget {len(gone)} {'note' if len(gone) == 1 else 'notes'}?", [("Notes", " ".join(gone)[:300])], "This changes what Caret remembers.")
            undo = memory.remove(gone)
            said = f"Forgot {' '.join(f'“{line}”' for line in gone[:3])}" + (f" and {len(gone) - 3} more." if len(gone) > 3 else "")
        self._told(said, "Memory", "")
        return Result("done", self.said[-1], [undo])

    # Steps -------------------------------------------------------------------

    def _steps(self) -> list[str]:
        try:
            if actions.plan(self.request) is not None:
                return [self.request]
        except actions.ActionError:
            return [self.request]
        several = re.search(r"\b(?:and|then|after|before)\b|[,;]", self.request, re.IGNORECASE)
        if several and (steps := self._simple_steps()):
            return steps
        if not several and (recipe(self.request) or _CLICK.match(self.request) or (self.window and _ON_SCREEN.search(self.request))):
            return [self.request]
        unknown = _OPENING.fullmatch(self.request)
        if unknown and len(unknown[1].split()) < 3:
            return [self.request]  # a name nobody here knows. The model would open something else instead.
        try:
            steps = planner.split(self.models.write(), self.request, apps.allowed_names(), self.notes)
            if stops_short(self.request, steps):
                raise planner.Unsure("I'm not sure what to open for that, so I did nothing. Try naming the app or website.")
        except planner.Unsure as error:
            if several or not actions.plan_with_model(self.models.decide(), self.request):
                raise Confused(str(error)) from error
            return [self.request]
        if not several and not all(self._can_do(step) for step in steps):
            return [self.request]  # the model made up a command, so don't trust the rest
        self.guess = not several and steps != [self.request]
        return [self._usual(step) for step in steps]

    def _usual(self, step: str) -> str:
        """When the model chose the app, use the one the user prefers for that job.

        Telling the model about preferences instead made it swap apps the user had named (benchmarks/steps.py).
        """
        opening = _OPENING.fullmatch(step)
        app = apps.resolve_app(opening[1]) if opening else None
        if app is None and opening and (title := sites.site(opening[1])[0]) and not set(re.findall(r"\w{4,}", title.casefold())) & set(re.findall(r"\w+", self.request.casefold())):
            kind = next((kind for kind, (_, services) in sites.EVERYDAY.items() if title in services), "")
            return f"open my {kind}" if kind and memory.shortcut(kind) else step
        if app is None or set(re.findall(r"\w{4,}", app.name.casefold())) & set(re.findall(r"\w+", self.request.casefold())):
            return step
        kind = next((kind for kind, (_, fits) in apps.KINDS.items() if fits.fullmatch(app.name)), None)
        if kind and memory.shortcut(kind):
            return f"open my {kind}"
        mine = apps.windows_default(kind) if kind else None
        return f"open {mine.name}" if mine else step

    def _can_do(self, step: str) -> bool:
        try:
            return bool(recipe(step) or _CLICK.match(step) or actions.plan(step))
        except actions.ActionError:
            return True  # understood, but that file isn't there

    def _simple_steps(self) -> list[str]:
        """Split without a model when every part is something Caret already knows how to do."""
        parts = [part.strip() for part in re.split(r",?\s+(?:and then|and|then)\s+|,\s+", self.request, flags=re.IGNORECASE)]
        try:
            return parts if all(recipe(part) or _CLICK.match(part) or isinstance(actions.plan(part, part=True), actions.Plan) for part in parts) else []
        except actions.ActionError:  # "move it to Documents" needs the model to say what "it" is
            return []

    def _do(self, step: str) -> bool:
        """False when Caret could only get to the right place, and the user has to finish."""
        job = self._built_in(step)
        if job is None:
            self._in_app(step)
            return True
        # Opening the wrong thing is harmless, changing it isn't. A note may have given the model ideas, too.
        if (self.guess or self._from_a_note(step)) and not job.opens and not job.approve:
            job = replace(job, approve=GUESS)
        if job.approve or self.every_step:
            self._approve(f"{job.summary}?", [("Where", job.detail)] if job.detail else [], job.approve)
        self._check()
        before = {window.handle for window in screen.list_windows()}
        done = job.run()
        if job.opens:
            self.opening, self.in_app = (job.opens, before), True
        if done.undo:
            self.undo.insert(0, done.undo)
        self._told(done.message, job.opens or "Files", job.detail)
        if job.browser and re.search(rf"\b{job.browser}\b", self.original, re.IGNORECASE):  # the user's own word, not the model's
            app, usual = apps.resolve_app(job.browser), memory.shortcut("browser") or apps.windows_default("browser")
            noted = {apps.resolve_app(note.means.browser) for note in memory.notes() if note.means and note.means.browser}
            if app and self.lesson is None and app not in noted and app.name != (usual.title if isinstance(usual, memory.Shortcut) else usual and usual.name):
                self._offer("browser", app.name)
        return job.finishes

    def _built_in(self, step: str) -> actions.Plan | None:
        for _ in range(3):  # a rename or move can have two unclear names
            try:
                job = actions.plan(step)
            except actions.NotFound:
                if self.in_app and not re.search(r"\.\w{2,5}\b", step):
                    return None  # "delete the second row" is about the app, not a file
                raise
            if not isinstance(job, actions.Question):
                break
            choice = self.ask(Ask(job.text, [], [(option, option) for option in job.options]))
            self._check()
            if choice not in job.options:
                raise Stopped
            if job.kind:
                self._offer(job.kind, choice, job.browser)
            else:
                self._explained(choice)
            if job.again:
                step = job.again.replace("{}", choice)
                continue
            step = re.sub(re.escape(job.name), lambda _: f'"{choice}"', step, count=1, flags=re.IGNORECASE)
        else:
            raise CannotDo("There are too many items with that name. Say which folder it's in.")
        # The settings model has to pick something, so don't ask it about an app or site we don't know.
        opening = _OPENING.fullmatch(step) and not re.search(r"\bsettings?\b", step, re.IGNORECASE)
        if job is None and not self.in_app and not recipe(step) and not opening:
            job = actions.plan_with_model(self.models.decide(), step)
        return job

    # Working inside an app ----------------------------------------------------

    def _in_app(self, step: str) -> None:
        if (found := _OPENING.fullmatch(step)) and not self.in_app:
            raise Confused(f"I couldn't find an app or website called “{found[1]}”, or Caret isn't allowed to open it.", found[1], name=True)
        kind, *parts = recipe(step) or ("click",)
        if self._from_a_note(step):
            self._approve(f"{step[0].upper()}{step[1:]}?", [("Task", self.original)], GUESS)
        if kind == "close" and parts[0] and not self._choose_window(parts[0]):
            kind = "click"  # "close the sidebar" is a button, not a window
        window = self._window()
        self._permit(window)
        if self.every_step and kind in {"close", "sum", "search"}:  # the others ask with more detail below
            self._approve(f"{step[0].upper()}{step[1:]}?", [("App", app_name(window))])
        if kind == "close":
            return self._close(window)
        if kind == "sum" and "calc" in (window.process + window.title).casefold():
            return self._calculate(window, parts[0])
        if kind == "type":
            return self._type(window, step, parts[0], parts[1])
        if kind == "search":
            return self._search(window, step, parts[0])
        if kind == "press":
            return self._press(window, parts[0])
        if kind == "save":
            return self._save(window, parts[0])
        self._click(window, step)

    def _window(self) -> Window:
        if self.opening:
            (name, before), self.opening = self.opening, None
            self.window = self._wait_for(name, before)
        if self.window is None or not self.window.exists:
            raise CannotDo("Say which app to use, for example “open Notepad and…”.")
        return self.window

    def _wait_for(self, name: str, before: set[int]) -> Window:
        """The window an app just opened, or already had. Windows may leave it behind others, so bring it forward."""
        words = [word for word in re.findall(r"\w{3,}", name.casefold()) if word not in {"microsoft", "google", "www", "com", "org"}]
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            self._check()
            time.sleep(0.3)
            windows = [window for window in screen.list_windows() if window.pid != os.getpid()]
            named = [window for window in windows if any(word in (window.title + window.process).casefold() for word in words)]
            # Best first: new and named, then named (already open), then simply new, such as a browser showing a page.
            for window in [*(w for w in named if w.handle not in before), *named, *(w for w in windows if w.handle not in before)]:
                if self._read(window):
                    hands.focus(window)
                    return window
            front = screen.front_window()
            if "." in name and front and re.search(r"chrome|edge|firefox|brave|opera", front.process, re.IGNORECASE) and time.monotonic() > deadline - 9:
                return front  # a new tab in a browser that was already open
        raise CannotDo(f"{name} didn't open a window Caret can use.")

    def _permit(self, window: Window) -> None:
        app = app_name(window)
        if OFF_LIMITS.search(window.process) or apps.BLOCKED.search(app):
            raise CannotDo(f"Caret never controls {app}, to keep your PC safe.")
        answer = "allow" if app in self.allowed else self.permission(app)
        if answer == "never":
            raise CannotDo(f"You've set {app} to Never. Change it in Permissions if you want Caret to use it.")
        if answer == "ask":
            choice = self.ask(Ask(f"Let Caret use {app}?", [("Task", self.request)], [("once", "Allow once"), ("always", "Always allow")]))
            self._check()
            if choice not in {"once", "always"}:
                raise Stopped
            if choice == "always":
                self.remember(app, "allow")
        self.allowed.add(app)

    def _click(self, window: Window, step: str) -> None:
        done: list[str] = []
        for _ in range(MOST_CLICKS):
            controls = self._read(window)
            lines = [control.describe() for control in controls]
            exact = named(step, controls) if not done else None
            model = self.models.decide() if exact is None else None
            choice = choose(model, step, window.title, lines, done) if model else Choice("act", exact)
            self._check()
            if choice.kind == "ask":
                raise CannotDo("I'm not sure which item you mean. Say its exact name and try again.")
            if choice.index is None:
                if done:
                    self.said.append("I couldn't tell if that finished it, so please check.")
                    return
                raise Confused(f"I couldn't find that in {app_name(window)}. Try naming the button or field you can see.", f"how to {step} in {app_name(window)}")
            control = controls[choice.index]
            if control.kind in {"Edit", "Document"} and not done:
                raise CannotDo("I found a text field, but not what to type. Put the words in quotes.")
            if RISKY.search(control.name) or self.every_step:
                self._approve(f"Press “{control.name}”?", [("App", app_name(window)), ("Task", step)], "Caret always asks before this kind of button.")
            hands.click(window, control)
            done.append(f"Used {control.describe()}")
            self._told(f"Used “{control.name}”", app_name(window), "\n".join(lines))
            window = self.window = self._settle(window, lines)
            if model is None or model.yes({"task": step, "window": window.title, "done so far": done}, FINISHED) >= 0.5:
                return
        raise CannotDo("That took more steps than I expected, so I stopped. Try a smaller request.")

    def _type(self, window: Window, step: str, text: str, where: str) -> None:
        self._from_user(text)
        if "notepad" in window.process.casefold():
            window = self._empty_note(window)
        control = self._field(window, step, where)
        if self.every_step:
            self._approve("Type this?", [("App", app_name(window)), ("Text", text)])
        hands.fill(window, control, text)
        self.typed = True
        self._told(f"Typed {len(text)} characters", app_name(window), control.describe())

    def _search(self, window: Window, step: str, text: str) -> None:
        self._from_user(text)
        hands.fill(window, self._field(window, step, "search"), text)
        hands.press(window, "enter")
        self._told(f"Searched for “{text}”", app_name(window), "")

    def _press(self, window: Window, keys: str) -> None:
        hands.parse_keys(keys)
        # In a chat or a form, Enter sends what was just typed.
        if self.every_step or (self.typed and "enter" in keys.casefold() and "notepad" not in window.process.casefold()):
            self._approve(f"Press {keys}?", [("App", app_name(window))], "This may send what was typed.")
        hands.press(window, keys)
        self._told(f"Pressed {keys}", app_name(window), "")

    def _choose_window(self, name: str) -> bool:
        """Work in the open window with this name. False when there is none."""
        found = [window for window in screen.list_windows() if window.pid != os.getpid() and name.casefold() in f"{window.title} {window.process}".casefold()]
        if len(found) > 1 and self.window not in found:
            raise CannotDo(f"Several {name} windows are open. Click the one you mean, then ask again.")
        if found and self.window not in found:
            self.window, self.opening = found[0], None
        return bool(found)

    def _close(self, window: Window) -> None:
        hands.close(window)
        for _ in range(20):
            time.sleep(0.1)
            if not window.exists:
                self.window = None
                return self._told(f"Closed {app_name(window)}", app_name(window), "")
        raise CannotDo(f"{app_name(window)} is still open. It may be asking whether to save your work.")

    def _calculate(self, window: Window, keys: str) -> None:
        hands.press(window, "esc")
        hands.write(window, keys + "=")
        answer = ""
        for _ in range(20):
            time.sleep(0.1)
            shown = hands.auto.WindowControl(Handle=window.handle).TextControl(AutomationId="CalculatorResults", searchDepth=12)
            text = shown.Name if shown.Exists(0, 0) else ""
            if text and text == answer:
                break
            answer = text
        self._told(answer.replace("Display is", f"{keys} =") or f"Entered {keys}", app_name(window), answer)

    def _save(self, window: Window, name: str) -> None:
        """Save into Documents under a new name, and check the file is really there."""
        if not name:
            hands.press(window, "ctrl+s")
            self._told("Pressed Save", app_name(window), "")
            return
        self._from_user(name)
        folder = actions.personal_folders()["documents"]
        target = folder / actions._new_name(name)
        if any(item.stem.casefold() == target.stem.casefold() or item.name.casefold() == target.name.casefold() for item in folder.iterdir()):
            raise CannotDo(f"Documents already has something called {name}. Pick another name.")
        if self.every_step:
            self._approve("Save this?", [("App", app_name(window)), ("To", str(target))])
        for keys in ("ctrl+shift+s", "ctrl+s"):
            hands.press(window, keys)
            if (dialog := self._dialog(window)) is not None:
                break
        else:
            raise CannotDo(f"{app_name(window)} didn't show a Save window.")
        field = next((control for control in self._read(dialog) if control.kind == "Edit" and control.id == "1001"), None)
        if field is None:
            raise CannotDo("I couldn't find where to type the file name.")
        hands.fill(dialog, field, str(target))
        hands.press(dialog, "enter")
        for _ in range(40):
            time.sleep(0.1)
            if saved := next((item for item in folder.iterdir() if item.name.casefold() == target.name.casefold() or item.stem.casefold() == target.name.casefold()), None):
                self._told(f"Saved {saved.name} in {folder.name}", app_name(window), str(saved))
                return
        # Windows may be asking to replace a file. Answer No, then close the Save window.
        for _ in range(2):
            front = screen.front_window()
            if front and front.pid == window.pid and front.handle != window.handle:
                no = next((control for control in self._read(front) if control.id == "CommandButton_7"), None)
                hands.click(front, no) if no else hands.press(front, "esc")
                time.sleep(0.5)
        raise CannotDo("It couldn't be saved under that name, so nothing was replaced. Try another name.")

    # Helpers ------------------------------------------------------------------

    def _dialog(self, window: Window) -> Window | None:
        for _ in range(25):
            time.sleep(0.1)
            front = screen.front_window()
            if front and front.handle != window.handle and re.search(r"\bsave\b", front.title, re.IGNORECASE):
                return front
        return None

    def _empty_note(self, window: Window) -> Window:
        """Notepad reopens old notes, so start a new tab instead of adding to one of them."""
        page = next((control for control in self._read(window) if control.kind in {"Document", "Edit"}), None)
        if self.in_app and page is not None and page.value and not self.typed:
            hands.press(window, "ctrl+n")
            window = self.window = self._settle(window, [])
        return window

    def _field(self, window: Window, step: str, where: str) -> Control:
        fields = [control for control in self._read(window) if control.kind in {"Edit", "Document", "ComboBox"} and not control.password]
        named = [control for control in fields if where and where.casefold() in control.name.casefold()]
        if len(named) == 1 or len(fields) == 1:
            return (named or fields)[0]
        choice = choose(self.models.decide(), step, window.title, [control.describe() for control in named or fields]) if fields else None
        if choice is None or choice.index is None:
            raise CannotDo(f"I'm not sure where to type that in {app_name(window)}. Say the name of the field, such as “in the Subject field”.")
        return (named or fields)[choice.index]

    def _read(self, window: Window) -> list[Control]:
        try:
            return screen.read_controls(window)
        except Exception as error:  # Windows reports a closing window in several ways
            if window.exists:
                raise CannotDo(f"{app_name(window)} doesn't let other apps read it. It may be running as administrator.") from error
            raise CannotDo(f"{window.title} was closed.") from error

    def _settle(self, window: Window, before: list[str]) -> Window:
        """Wait for the click to take effect. Follows a dialog or new window from the same app."""
        deadline, last = time.monotonic() + 3, None
        while time.monotonic() < deadline:
            self._check()
            time.sleep(0.15)
            front = screen.front_window()
            if front and front.pid == window.pid:
                window = front
            now = [control.describe() for control in self._read(window)]
            if now == last and (now != before or time.monotonic() > deadline - 2):
                break
            last = now
        return window

    def _approve(self, title: str, facts: list[tuple[str, str]], why: str = "") -> None:
        answer = self.ask(Ask(title, [*facts, *([("Why ask", why)] if why else [])], [("yes", "Allow")]))
        self._check()
        if answer != "yes":
            raise Stopped

    def _from_a_note(self, step: str) -> bool:
        """True when a step may come from the user's notes, because this request never mentions it."""
        return bool(self.notes) and not words_in(step) <= words_in(self.request) | _USUAL_WORDS

    def _from_user(self, text: str) -> None:
        """The language model may only pass on words the user gave it."""
        if text.casefold() not in " ".join(self.request.split()).casefold():
            raise CannotDo("I wasn't sure what to type. Put the exact words in quotes.")

    def _told(self, message: str, app: str, read: str) -> None:
        self.said.append(message if message.endswith(".") else message + ".")
        self.tell(message, app, read)

    def _check(self) -> None:
        if self.stop.is_set():
            raise Stopped


_OPENING = re.compile(r"(?:open|launch|start|run|fire up|pull up|bring up)(?: up)? (?:the |my )?([\w .+-]+?)(?: app)?", re.IGNORECASE)
_PERSONAL = re.compile(r"(?:open|launch|start|run|fire up|pull up|bring up|show me|go to) my ([\w .+-]+?)(?: app)?[.!?]*", re.IGNORECASE)
_ON_SCREEN = re.compile(r"\b(?:(?:this|that|these|those)(?! (?:week|month|year|morning|afternoon|evening|weekend|pc|computer|laptop)\b)|here|(?:go )?back|next|previous|button|tab|menu|link|scroll)\b|zoom (?:in|out)", re.IGNORECASE)
_CLICK = re.compile(r"(?:click|tap|select|choose|press) ", re.IGNORECASE)


_USUAL_WORDS = set("open launch start go to visit search for google youtube type write enter work out click press the a an my in on it as this save and settings".split())
_VAGUE_WORDS = set("open launch start run go to the a an my up and then please i want need can you could me for some in on with using use get do have is are new window tab page look at see show "
                   "browse browser internet web online surf website websites site sites search engine something anything things stuff google chrome microsoft edge mozilla firefox brave bing duckduckgo com www".split())
_BARE = re.compile(rf"open (?:my |the |a )?(?:{sites.BROWSER}|(?:web )?browser|google|bing|duckduckgo|(?:www\.)?(?:google|bing)\.com)(?: in (?:{sites.BROWSER}))?", re.IGNORECASE)


def words_in(text: str) -> set[str]:
    return set(re.findall(r"[\w'’]+", text.casefold()))


def stops_short(request: str, steps: list[str]) -> bool:
    """True when the steps end at an empty browser or search page, although the request asked for something more."""
    left = words_in(request) - _VAGUE_WORDS - words_in(" ".join(steps))
    return bool(steps and left and _BARE.fullmatch(steps[-1].strip(" .")))


def everyday_answers(request: str) -> list[str]:
    """What the user most likely means when the request mentions something everyday, such as "any new emails?"."""
    browser = re.search(rf"\b(?:{sites.BROWSER})\b", request, re.IGNORECASE)
    kinds = dict.fromkeys(kind for word in re.findall(r"[\w-]+", request) if (kind := sites.everyday(word)) and sites.EVERYDAY[kind][1])
    return [f"open my {kind}" + (f" in {browser[0]}" if browser else "") for kind in kinds][:2]


def good_question(question: str, words: str) -> str:
    """A question about the name that was looked up, even if the web made the model ask about something else."""
    if words and words.casefold() not in question.casefold():
        return f"What did you mean by “{words}”?"
    return question or "What did you mean?"


def good_answers(request: str, answers: list[str], found: list[str]) -> list[str]:
    """The suggested answers Caret would really carry out. Web text may only lead to opening or searching for something."""
    good: list[str] = []
    topic = set(re.findall(r"\w{3,}", " ".join([request, *found]).casefold())) - {"open", "launch", "start", "search", "google", "youtube", "for"}
    for answer in answers:
        # Never an address, file or path that the user didn't write themselves.
        if answer in good or re.search(r"[\[\]<>{}]", answer) or planner.added_action(request, answer) or any(word.casefold() not in request.casefold() for word in re.findall(r"\S*[\\/@:]\S*|\S+\.\w+", answer)):
            continue
        # A search for an everyday word, or an empty browser, helps nobody.
        if stops_short(request, [answer]) or (search := re.fullmatch(r"search \w+ for (.+)", answer, re.IGNORECASE)) and all(word in _VAGUE_WORDS or sites.everyday(word) for word in words_in(search[1])):
            continue
        if found and not topic & set(re.findall(r"\w{3,}", answer.casefold())):
            continue  # filler that has nothing to do with the name
        try:
            job = actions.plan(answer)
            if found and job is None and (name := _OPENING.fullmatch(answer)) and not apps.BLOCKED.search(answer):  # not installed, so the web is the next best place
                answer = f"search google for {name[1]}"
                job = actions.plan(answer)
        except actions.ActionError:
            continue
        if isinstance(job, actions.Plan) and (job.opens or not found) or isinstance(job, actions.Question) and job.kind and not found:
            good.append(answer)
    return good[:3]


def app_name(window: Window) -> str:
    """Store apps all run inside one Windows process, so those go by their title."""
    if window.process.casefold() == "applicationframehost.exe":
        return window.title.split(" - ")[-1]
    return window.process.removesuffix(".exe").removesuffix(".EXE").capitalize() or window.title


def named(step: str, controls: list[Control]) -> int | None:
    """The control in "click X", when exactly one on screen is called X."""
    found = re.fullmatch(r"(?:click|press|choose|select|tap)(?: on)? (?:the )?(.+?)(?: (?:button|tab|link|menu|option))?", step.strip().rstrip("."), re.IGNORECASE)
    wanted = found[1].strip("\"“”'").casefold() if found else ""
    matches = [index for index, control in enumerate(controls) if control.name.casefold() == wanted]
    return matches[0] if len(matches) == 1 else None


def recipe(step: str) -> tuple[str, ...] | None:
    """Steps with a known way to do them, so no model has to choose."""
    text = step.strip().rstrip(".")
    if expression := arithmetic(text):
        return "sum", expression
    if found := re.fullmatch(r"(?:type|write|enter|(?:put|fill in)(?= [\"“'])) (?:the (?:words?|text) )?(.+?)(?: (?:in|into) (?:the )?([\w ]+?) (?:box|field|bar))?", text, re.IGNORECASE):
        words = found[1]
        if (quoted := re.fullmatch(r"[\"“'](.+)[\"”'](?: in .+)?", words)) is not None:
            words = quoted[1]
        return "type", words, found[2] or ""
    if found := re.fullmatch(r"(?:close|quit|exit)(?: (?:this|it|(?:this |the )?(?:window|app)|(?:this |the )?([\w .+-]+?)(?: window| app)?))?", text, re.IGNORECASE):
        return ("press", "ctrl+w") if (found[1] or "").casefold() == "tab" else ("close", found[1] or "")
    if found := re.fullmatch(r"search (?:for )?(.+?)(?: (?:in|on) (?:the )?[\w ]+)?", text, re.IGNORECASE):
        return "search", found[1].strip("\"“”'")
    if found := re.fullmatch(r"(?:press|hit) ((?:(?:ctrl|control|shift|alt)\s*\+\s*)*[\w ]+)", text, re.IGNORECASE):
        try:
            hands.parse_keys(found[1])
            return "press", found[1]
        except hands.HandsError:
            return None  # "press the blue button"
    if found := re.fullmatch(r"save(?: (?:it|this|(?:the|my) [\w ]+?))?(?: (?:as|to a file called) (.+?))?(?: in (?:my )?documents)?", text, re.IGNORECASE):
        return "save", (found[1] or "").strip("\"“”'")
    return None


def arithmetic(text: str) -> str | None:
    """"work out 45 times 12" as "45*12"."""
    text = re.sub(r"^(?:work out|calculate|compute|what(?:'s| is)|type|enter)\s+", "", text.casefold()).rstrip("?= ")
    for words, sign in ((r"times|multiplied by|x|×", "*"), (r"divided by|over|÷", "/"), (r"plus|add", "+"), (r"minus|less", "-")):
        text = re.sub(rf"(?<=[\d)])\s*(?:{words})\s*(?=[\d(])", sign, text)
    text = text.replace(" ", "").replace(",", "")
    return text if re.fullmatch(r"\d+(?:\.\d+)?(?:[-+*/]\d+(?:\.\d+)?)+", text) else None
