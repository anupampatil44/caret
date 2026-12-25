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
from difflib import SequenceMatcher
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal, NoReturn, Protocol

from caret import actions, apps, drawing, hands, lookup, memory, planner, screen, sight, sites, store
from caret.picker import Model, choose, shortlist
from caret.screen import Control, Window

MOST_QUESTIONS = 2  # about what the user meant: one, and one more when their own words are still unclear
# Per step, and only until the user says to carry on. The time doesn't count waiting for the user.
MOST_ACTIONS, MOST_SECONDS = 80, 600
OTHER = "Something else"
GUESS = "This is Caret's best guess at what you mean."
FINISHED = ("Look at the task and what was done so far. Has the whole task been carried out?",
            "yes: what was done completes the task", "no: something in the task still has to be done")
# Without this, "open davinci" got the question "Do you mean Close?". It told 17 of 18 good and silly guesses apart.
MEANT = ("Is this item what the request means?", "yes: the item's name is another way to say what they asked for", "no: the item is something else")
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
    box: bool = False  # the user may type an answer instead. Never for permission


class Typed(str):
    """An answer in the user's own words. It says what they meant, and never gives permission."""


@dataclass
class Result:
    status: Literal["done", "failed", "stopped"]
    message: str
    undo: list[Callable[[], None]] = field(default_factory=list)
    waited: float = 0.0  # seconds spent waiting for the user's answers
    answer: bool = False  # the message answers a question, and may repeat what was on screen


class Stopped(Exception):
    pass


class CannotDo(Exception):
    """This step can't be done. The message is safe to show and says what to do next."""


class Confused(CannotDo):
    """Caret doesn't know what this means, so the user may get a question instead of an error.

    `words` might help in a web search. `name` means they are a name, which Caret can look up itself.
    `answer` is what the user already typed when asked.
    """

    def __init__(self, message: str, words: str = "", name: bool = False, answer: str = ""):
        super().__init__(message)
        self.words, self.name, self.answer = words, name, answer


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
    permission: Callable[..., str]  # the names an app goes by -> "allow", "ask" or "never"
    remember: Callable[[str, str], None]
    stop: threading.Event
    every_step: bool = False
    web_help: str = "off"  # or the service that looks up unknown names
    ask_search: bool = False
    doing: Callable[[str], None] = lambda text: None  # what is happening right now
    super_user: Callable[[], bool] = lambda: False  # read each time, so turning it off works during a task
    just_done: str = ""  # the request before this one, so "add more" makes sense
    thought: Callable[[str], None] = lambda text: None  # the short plan shown on the card
    trail: tuple[str, ...] = ()  # the last few turns of this sitting, so a later follow-up still makes sense

    def __post_init__(self):
        self.undo: list[Callable[[], None]] = []
        self.allowed: set[str] = set()
        self.said: list[str] = []
        self.opening: tuple[str, set[int]] | None = None
        self.in_app = self.typed = self.guess = self.settled = self.replaced = self.from_web = self.unasked = False
        self.asked = 0
        self.original = self.own = " ".join(self.request.split())  # `own` grows with the user's answers
        self.seen = ""  # what looked right in a picture of the window, when its name didn't
        self.looked = False  # whether it has looked at a picture of the window
        self.unread = ""  # why a question about this window can't be answered
        self.unknown = self.described = ""  # the name Caret looked up, and that name with the user's description of it
        self.lost: tuple[Window, str, list[Control]] | None = None  # where Caret couldn't tell which control was meant
        self.start_with = ""  # the control the user picked when asked
        self.files: dict[str, tuple[list[Path], bool]] = {}  # what was found on this PC for some words
        self.nearby = False  # they said it's on this PC, so the web can't help
        self.read_up: dict[str, list[str]] = {}  # searches for how to do something, and what came back
        self.hosts: list[str] = []  # hosts from the last name lookup, kept off the model
        self.lesson: tuple[str, str] | None = None  # a note worth keeping, and the question to ask first
        self.clarified: list[str] = []  # what the user said a request meant
        self.notes = memory.for_model(self.original)
        self.waited, answer = 0.0, self.ask

        def ask(question: Ask) -> str:
            started = time.monotonic()
            try:
                return answer(question)
            finally:
                self.waited += time.monotonic() - started
        self.ask = ask

    def run(self) -> Result:
        result = self._run()
        result.waited = self.waited
        return result

    def _run(self) -> Result:
        try:
            if about := memory.asked(self.original):
                return self._note(*about)
            if _HALT.fullmatch(self.request):
                raise Stopped
            self._repair()
            if reply := planner.small_talk(self.request):
                return Result("done", reply, answer=True)
            stuck = planner.stuck(self.request)
            asked = stuck or self._is_question()
            if asked and (reply := self._answer()):
                return Result("done", reply, answer=True)
            switched = self._prefer_open()
            steps = [] if stuck or switched else self._for_a_question() if asked else self._understand()
            if not steps and not switched:
                return Result("done", self._no_answer(), answer=True)
            several = len(steps) > 1
            while steps:
                self._check()
                step, *left = steps
                try:
                    finished = self._do(step)
                except Confused as error:
                    steps = self._understand(error, step if several else "")
                    steps += [] if self.replaced else left
                    continue
                steps = left or left_out(self.request, [step])
                if not finished:
                    self.said.append("Make the change there." + (f" I stopped before: {'; '.join(left)}." if left else ""))
                    break
            for _ in range(3):
                if switched or self._done_alone() or not (more := self._continue()):
                    break
                for step in more:
                    self._check()
                    try:
                        if not self._do(step):
                            break
                    except Confused as error:
                        more = self._understand(error, step)
                        for again in more:
                            self._do(again)
                        break
            said = " ".join(self.said[-2:])
            self._learn(said)
            if summary := self._summarize():
                said = f"{said} {summary} Ask for the next step.".strip()
                return Result("done", said, self.undo, answer=True)
            return Result("done", said, self.undo)
        except Stopped:
            return Result("stopped", "Stopped. Nothing more will happen.", self.undo)
        except Exception as error:
            # Every expected error carries a message written for the user. Anything else is a bug.
            known = isinstance(error, (CannotDo, actions.ActionError, hands.HandsError, planner.ModelError, memory.NoteError))
            return Result("failed", str(error) if known else f"Something went wrong inside Caret ({type(error).__name__}).", self.undo)

    # Questions -----------------------------------------------------------------

    def _is_question(self) -> bool:
        """Something to answer, and not a request in the form of a question, such as "what is 600 divided by 4" for the calculator."""
        if not _QUESTION.fullmatch(self.request) or recipe(self.request) or any(is_command(part) for part in parts_of(self.request)[1:]):
            return False
        try:
            return actions.plan(self.request) is None
        except actions.ActionError:
            return False

    def _answer(self) -> str:
        """The answer, if it's in the window in front. This only reads: nothing is clicked, typed or sent."""
        if self.window is None or not self.window.exists:
            return ""
        try:
            self._permit(self.window)
        except CannotDo as error:  # an app Caret may not read
            self.unread = str(error)
            return ""
        app = app_name(self.window)
        self.doing(f"Reading {app}")
        part = sight.page(self.window, self._read(self.window))
        lines = screen.read_text(self.window, only_page=part is not None)
        self._check()
        model = self.models.write()
        picture = screen.photo(self.window, part=part) if getattr(model, "eyes", None) else b""  # another language model may not be able to look
        reply = planner.answer(model, self.request, self.window.title, lines, picture)
        self._check()
        self._told(f"Read {app} to answer you", app, "\n".join(lines))
        return reply

    def _summarize(self) -> str:
        """What is open and the main items on screen, or "" when the window can't be read."""
        try:
            if (self.window is None or not self.window.exists) and (front := screen.front_window()) and front.pid != os.getpid():
                self.window = front
            if self.window is None or not self.window.exists or self._never(self.window) or OFF_LIMITS.search(self.window.process):
                return ""
            names = app_names(self.window)
            if not self.super_user() and self.permission(*names) != "allow" and names[0] not in self.allowed:
                return ""  # a summary must not ask for permission the task never needed
            self._permit(self.window)
            part = sight.page(self.window, self._read(self.window))
            lines = screen.read_text(self.window, only_page=part is not None)
            model = self.models.write()
            picture = screen.photo(self.window, part=part) if getattr(model, "eyes", None) else b""
            if not lines and not picture:
                return ""
            return planner.answer(model, "Summarize what is open and the main items on screen.", self.window.title, lines, picture)
        except Exception:  # a summary is optional; the task itself already finished
            return ""

    def _for_a_question(self) -> list[str]:
        """Steps for a question the window can't answer, such as the weather. They may open or search for something, and nothing else."""
        def harmless(step: str) -> bool:
            if step == self.request or (re.match(r"search ", step, re.IGNORECASE) and re.search(r"\b(?:my|our)\b", self.request, re.IGNORECASE)):
                return False  # the web can't know what is theirs
            try:
                job = actions.plan(step)
            except actions.ActionError:
                return False
            return bool(isinstance(job, actions.Plan) and job.opens or isinstance(job, actions.Question) and job.kind)
        try:
            steps = self._steps()
        except (Confused, planner.ModelError):
            steps = []
        if steps and all(map(harmless, steps)):
            return steps
        search = f"search google for {self.request}"  # the web can't know what is theirs, or what was on screen
        return [search] if not re.search(r"\b(?:my|our|me|i|we|us|this|that|these|those|here|there)\b", self.request, re.IGNORECASE) and len(self.request.split()) > 2 and harmless(search) else []

    def _no_answer(self) -> str:
        if self.unread:
            return f"I can't answer that. {self.unread}"
        if self.window is not None and planner.stuck(self.request):
            return f"I don't see anything wrong in {place(self.window)}. What were you trying to do? Say it like “open my downloads” or “click Save”."
        if self.window is None:
            return "I can only answer from a window that's open. Open the one you mean, then ask again."
        return f"I can't see the answer in {app_name(self.window)}. I can only read what's on screen, so try scrolling to it and asking again."

    # When Caret is confused ----------------------------------------------------

    def _understand(self, error: Confused | None = None, unclear: str = "") -> list[str]:
        """The steps for the request, or for what the user says when asked about the `unclear` part of it."""
        while True:  # ends because _ask_back only asks a few times
            try:
                return self._ask_back(error, unclear or self.request) if error else self._steps()
            except Confused as again:
                error = again

    def _ask_back(self, error: Confused, unclear: str) -> list[str]:
        """One question about what the user meant, and the steps for their answer. They then run like any other steps."""
        if self.settled or self.asked >= MOST_QUESTIONS:
            raise CannotDo(str(error)) from error
        lost = bool(error.words and not error.name)  # inside an app
        if not lost and (hit := self._page_step(self.request)):
            return [hit]
        self.asked += 1
        self.unasked = False
        if error.answer:  # asked which one, they said something else
            return self._in_their_words(error.answer, str(error), error, unclear, {})
        asked_already = str(error).endswith("?")
        online, found, question, answers = self.web_help in lookup.SERVICES and not self.nearby, [], str(error) if lost or self.nearby or asked_already else "", []
        words = error.words if online and lost else lookup.sendable(error.words, self.described or self.original) if online and error.name and not self._is_file(error.words) and not self._own_name(error.words) and not words_in(error.words) <= _VAGUE_WORDS else ""
        if not lost and words == self.unknown:  # looked up already
            words = ""
        if words and not lost:
            self.unknown = self.unknown or words
            if not (found := self._look_up(error, words)):
                question = f"I couldn't find out what “{words}” is. What did you mean?"
        self.from_web = self.from_web or bool(found)
        likely = []
        if lost and self.lost:
            window, step, controls = self.lost
            found = self._how_to(window, step)
            if likely := self._likely(window, step, controls, found):
                question = f"I'm not sure how to do that in {place(window)}. Is it one of these?"
        if not question:
            try:
                question, answers = planner.clarify(self.models.write(), self.request, apps.allowed_names(), found, self.notes, self._here())
            except planner.ModelError:
                pass
            self._check()
            question, answers = good_question(question, self.unknown if found else ""), good_answers(self.request, [*everyday_answers(self.request), *answers], found)
        name = re.sub(rf"\s+(?:in|on|with|using)\s+(?:{sites.BROWSER})$", "", self.unknown or error.words, flags=re.IGNORECASE)
        if host := lookup.official(name, self.hosts):
            opening = self._open_found(host)
            answers = [opening, *[answer for answer in answers if answer != opening]]
            question = question if question.endswith("?") else f"Did you mean {self.unknown or error.words}?"
        # Without a name to look up, it may be about the window the user was in.
        here = [(self.request, f"It's something in {app_name(self.window)}")] if self.window and not error.words else []
        offered = dict([*((answer, plain_answer(answer)) for answer in answers), *((f"click {name}", name) for name in likely), *here, *([("browser", "Search in my browser")] if words else [])])
        choices = list(offered.items())
        while True:
            choice = self._ask_meaning(question, [("You said", self.request)], choices)
            if choice != "next":
                break
            choices = choices[1:]
            if not choices:
                raise Stopped
        if isinstance(choice, Typed):
            return self._in_their_words(choice, question, error, unclear, offered)
        return self._picked(choice, error, offered)

    def _open_found(self, host: str) -> str:
        browser = re.search(rf"\b({sites.BROWSER})\b", self.original, re.IGNORECASE)
        return f"open {host}" + (f" in {browser[1]}" if browser else "")

    def _ask_meaning(self, question: str, facts: list[tuple[str, str]], answers: list[tuple[str, str]]) -> str:
        """The answer the user picked, or `Typed` when they used their own words."""
        choice = self.ask(Ask(question, facts, answers, "Cancel", box=True))
        self._check()
        if isinstance(choice, Typed):
            self.own += f" {choice}"
            self.tell(f"You answered “{choice}” to “{question}”", "You", "")
            self.clarified.append(str(choice))
        elif choice not in {"yes", "no", "next", "once", "always", "look", "browser"}:
            self.clarified.append(str(choice))
        if isinstance(choice, Typed) and re.fullmatch(r"no(?:pe)?|nah", choice, re.IGNORECASE):
            return "next"
        if not isinstance(choice, Typed) and choice == "yes" and answers:
            return answers[0][0]
        if choice == "no" or (isinstance(choice, Typed) and _CANCEL.fullmatch(choice)):
            raise Stopped
        return choice

    def _picked(self, choice: str, error: Confused, offered: dict[str, str]) -> list[str]:
        if choice not in offered:
            raise CannotDo("Nothing was done. Try saying it another way.")
        if choice == "browser":
            self._search_browser(error, error.words)
        self.settled = True
        if self.lost and error.words and not error.name:  # begin with that one, and carry on until the step is done
            self.start_with = choice.removeprefix("click ")
            return [self.lost[1]]
        if choice == self.request:  # it's about the window they were in
            return [choice]
        self.own += f" {choice}"  # they read this in full before picking it
        return self._instead_do(choice)

    def _in_their_words(self, answer: str, question: str, error: Confused, unclear: str, offered: dict[str, str]) -> list[str]:
        """The steps for a typed answer: one of those offered, a new request, or what was missing from the unclear one."""
        self.replaced = bool(re.search(r"\b(?:just|only|instead)\b", answer, re.IGNORECASE))
        text = _LEAD_IN.sub("", answer).strip(" .!") or answer
        text = re.sub(r"[,.]?\s+yes$", "", text, flags=re.IGNORECASE).strip(" .!") or text
        if _LOOK_IT_UP.fullmatch(text):
            self._search_browser(error, error.words or self.request)
        same = [value for value, label in offered.items() if text.casefold() in {value.casefold(), label.casefold()}]
        choices = [value for value in offered if value != "browser"]
        confirming = bool(re.match(r"(?:did|do) you mean\b|what did you mean\b|is (?:it|that)\b", question, re.IGNORECASE))
        if not same and choices and _YES.fullmatch(_plain_answer(text)) and (len(choices) == 1 or confirming):
            first = choices[0]
            if len(choices) == 1 or (words_in(first) - _USUAL_WORDS) & (words_in(question) | words_in(self.request) | words_in(self.unknown)):
                same = [first]  # yes means the first suggestion, not Search in my browser
        if same:
            return self._picked(same[0], error, offered)
        if host := _HOST.search(text):
            return self._instead_do(self._open_found(host[1]))
        if browser := re.fullmatch(rf"(?:in|on|with|using) (?:google )?({sites.BROWSER})", text, re.IGNORECASE):
            target = next((value for value in choices if value.startswith("open ")), self.original.rstrip(" ."))
            return self._instead_do(target if re.search(sites.BROWSER, target, re.IGNORECASE) else f"{target} in {browser[1]}")
        if error.name and (steps := self._on_this_pc(text, error)):
            return steps
        if is_command(text):
            return self._instead_do(text)
        if not any(value.casefold().startswith(f"search {text.casefold()} ") for value in offered) and (opening := opening_with(unclear, text)):
            return self._instead_do(opening)
        # Part of a suggested web search isn't enough to open the browser, unless it's the whole name they are giving.
        whole = self.from_web and error.words.casefold() in text.casefold()
        fitting = [value for value, label in offered.items() if fits(text, label) and (whole or not error.name or not value.startswith("search "))]
        if len(fitting) == 1 or (fitting and self.from_web and error.name):  # answers from the web can only open or search
            return self._picked(fitting[0], error, offered)
        if error.words and not error.name:
            return [f"click {text}"]
        if error.name and self.unknown:  # a steer belongs on the original request, not in a new search for the name plus the answer
            if re.search(r"\b(?:my|our)\b", text, re.IGNORECASE):  # the web can't know what is theirs
                raise Confused(str(error), error.words, name=True)
            request = planner.reword(self.models.write(), self.original, question, text)
            self._check()
            return self._instead_do(request)
        request = planner.reword(self.models.write(), unclear, question, text)
        self._check()
        steps = self._instead_do(request)
        self.guess = True  # the model put it together, so changing something needs a yes
        if error.name and not re.search(r"\b(?:google|web|internet|online|search|look up)\b", text, re.IGNORECASE) and any(_WEB_SEARCH.match(step) for step in steps):
            raise Confused(str(error), error.words, name=True)  # they never asked for a search, and web help may be off
        return steps

    def _on_this_pc(self, text: str, error: Confused) -> list[str]:
        """Steps when the answer says which file or folder it is: its name, such as "the pdf resume", or only where it is, such as "in downloads"."""
        name, somewhere = actions.name_words(text), bool(_NEARBY.search(text))
        try:
            if name and (actions.plan(text) or opening_with(self.original, text)):  # "open chrome" is a request of its own
                return []
        except actions.ActionError:
            return []
        if not name and not somewhere:
            return []
        for words in ([text] if name else []) + [f"{error.words} {text}"]:
            if path := self._pick_file(words):
                return [f'open "{path}"']
        if somewhere:
            self.nearby = True
            raise Confused(f"I looked, but I can't find “{' '.join(name) or error.words}” there. What is it called?", error.words, name=True)
        return []

    def _instead_do(self, request: str) -> list[str]:
        self.request = request
        if opening := _OPENING.fullmatch(request):
            self._explained(opening[1])
        return self._steps()

    def _which(self, job: actions.Question) -> str:
        """The item the user picked, or named by part of its name or folder."""
        text, options = job.text, list(job.options)
        while self.asked < MOST_QUESTIONS:
            choice = self._ask_meaning(text, [], [(option, option) for option in options])
            if not isinstance(choice, Typed):
                if choice not in options:
                    raise Stopped
                return choice
            fitting = [option for option in options if option.casefold() == choice.casefold()] or [option for option in options if fits(choice, option)]
            if len(fitting) == 1:
                return fitting[0]
            if not fitting and (is_command(choice) or "\\" not in options[0]):  # they mean something that isn't in the list
                raise Confused(job.text, answer=choice)
            self.asked += 1
            text, options = "I can't tell which one that is. Which of these?", fitting or options
        raise CannotDo("I still can't tell which one you mean, so I did nothing.")

    def _look_up(self, error: Confused, words: str) -> list[str]:
        """Searches the web by itself. `words` is all that is sent, and Activity shows it."""
        service = lookup.SERVICES[self.web_help]
        if (self.ask_search or self.every_step) and not self._skip():
            choice = self.ask(Ask(str(error), [("Words to send", words), ("Send to", service)], [("look", f"Look it up with {service}"), ("browser", "Search in my browser")]))
            self._check()
            if choice == "browser":
                self._search_browser(error, words)
            if choice != "look":
                raise CannotDo(str(error)) from error
        return self._search_web(words)

    def _search_web(self, words: str) -> list[str]:
        service = lookup.SERVICES[self.web_help]
        self.doing(f"Searching the web for “{words}”")
        found, self.hosts = lookup.pages(words, self.web_help, self.stop)
        self._told(f"Searched the web for “{words}” with {service}", "Web", "\n".join(found) or "Nothing useful came back.")
        self._check()
        return found

    def _how_to(self, window: Window, step: str) -> list[str]:
        """What the web says about doing this here. Searches only when nothing private can be in the words, and never adds a question."""
        asks_first = (self.ask_search or self.every_step) and not self._skip()
        if self.web_help not in lookup.SERVICES or asks_first or not lookup.everyday(step) or place(window) not in {*apps.allowed_names(), website(window)}:
            return []
        words = how_to(window, step)
        if words not in self.read_up:
            self.read_up[words] = self._search_web(words)
        return self.read_up[words]

    def _likely(self, window: Window, step: str, controls: list[Control], found: list[str]) -> list[str]:
        """Up to three controls to offer as answers. Web text can change which ones, but they are always on screen and the user picks."""
        shown = [control for control in controls if control.kind not in {"Edit", "Document"} and 0 < len(control.name) <= 60]
        names = list(dict.fromkeys(shown[index].name for index in shortlist(step, [control.describe() for control in shown])))
        try:
            names = planner.likely(self.models.write(), step, window.title, names, found) if names else []
        except planner.ModelError:
            names = []
        self._check()
        return list(dict.fromkeys([*([self.seen] if 0 < len(self.seen) <= 60 and any(control.name == self.seen for control in shown) else []), *names]))[:3]

    def _files(self, text: str) -> tuple[list[Path], bool]:
        """Files on this PC that could be meant, and whether they're where the user is looking. Only their names are read."""
        if text not in self.files:
            here = screen.folder(self.window) if self.window and self.window.exists and not self._never(self.window) else None
            self.files[text] = actions.files_called(text, actions.personal_folders(), here)
            self._check()
        return self.files[text]

    def _pick_file(self, text: str) -> str:
        """The path of the file that is meant, or "". Asks unless exactly one fits and it's where the user is looking."""
        paths, sure = self._files(text)
        if not paths or (sure and len(paths) == 1):
            return str(paths[0]) if paths else ""
        choice = self._which(actions.Question("Which of these files do you mean?" if len(paths) > 1 else "Do you mean this file?", (*map(str, paths[:5]), OTHER), text))
        if choice == OTHER:
            self.files[text] = [], False
        return "" if choice == OTHER else choice

    def _on_screen(self, step: str, name: str) -> bool:
        """Looks for something Caret doesn't know in the window in front, by name and then in a picture. False when it isn't there."""
        window = self.window
        if window is None or not window.exists or not actions.name_words(name) or not (self.permission(*app_names(window)) == "allow" or self.super_user()):
            return False  # a question about permission would only confuse things
        try:
            self._permit(window)
            controls = [control for control in self._read(window) if control.kind not in {"Edit", "Document"} and control.name]
        except CannotDo:
            return False
        fitting = {control.name: control for control in reversed(controls) if actions.called(control.name, actions.name_words(name))}
        if not fitting:
            fitting = {shown: control for control in controls if (shown := control.name) and _on_page(shown, name)}
        if not fitting and (seen := self._by_sight(window, step)) and seen.name and self.models.decide().yes({"request": step, "item": seen.describe()}, MEANT) >= 0.5:  # both models have to agree
            fitting = {seen.name: seen}
        if not fitting:
            return False
        names = list(reversed(fitting))[:4]
        exact = [shown for shown in names if shown.casefold() == name.casefold()]
        if len(exact) != 1:
            choice = self._ask_meaning(f"Do you mean {'this' if len(names) == 1 else 'one of these'} in {place(window)}?", [("You said", self.request)], [(shown, shown) for shown in (*names, OTHER)])
            if isinstance(choice, Typed) and choice.casefold() not in {shown.casefold() for shown in (*names, OTHER)}:
                raise Confused("What did you mean?", name, name=True, answer=choice)
            exact = [shown for shown in names if shown.casefold() == choice.casefold()]
        if exact:
            self._act(window, step, "click", exact[0], fitting[exact[0]], controls, [])
        return bool(exact)

    def _page_step(self, step: str) -> str:
        """A click for something already on the page, or "" when the page does not answer the request."""
        window = self.window
        if window is None or not window.exists or self._never(window) or OFF_LIMITS.search(window.process):
            return ""
        names = app_names(window)
        if not names or (not self.super_user() and self.permission(*names) != "allow" and names[0] not in self.allowed):
            return ""
        wanted = self.just_done if self.just_done and re.search(r"\b(?:current|this) page\b", step, re.IGNORECASE) else step
        try:
            self._permit(window)
            controls = self._read(window)
        except CannotDo:
            return ""
        if (index := counted(wanted, controls)) is not None:
            return f"click {controls[index].name}"
        named_here = [control.name for control in controls if control.kind not in {"Edit", "Document"} and len(control.name) >= 3 and control.name.casefold() in wanted.casefold()]
        shown = list(dict.fromkeys(named_here)) or [control.name for control in controls if control.kind not in {"Edit", "Document"} and control.name and _on_page(control.name, wanted)]
        shown = list(dict.fromkeys(shown))
        if len(shown) > 1:
            choice = self._ask_meaning(f"Do you mean one of these in {place(window)}?", [("You said", self.request)], [(name, name) for name in shown[:4]])
            shown = [choice] if not isinstance(choice, Typed) and choice in shown else []
        return f"click {shown[0]}" if len(shown) == 1 else ""

    def _own_name(self, words: str) -> bool:
        """Whether these words hold the user's name, which is nobody else's business."""
        user = os.environ.get("USERNAME", "").casefold()
        return len(user) > 2 and user in words.casefold()

    def _is_file(self, name: str) -> bool:
        try:
            return bool(actions._find(name, list(actions.personal_folders().values()), seconds=1))
        except actions.ActionError:  # too many files to be sure
            return False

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
        """Saves what this task found that will help next time. It is not a log of every step, and web text is never saved."""
        if self.from_web:
            return
        found = [self.lesson[0]] if self.lesson else []
        for line in self.said:
            if match := re.fullmatch(r"(.+) isn't installed, so I opened it on the web\.", line):
                found.append(f"{match[1]} opens on the web.")
        if not self.lesson:
            for answer in self.clarified:
                answer = answer.strip(" .")
                if 2 < len(answer) < 80 and not re.fullmatch(r"yes|no|yeah|yep|nope", answer, re.IGNORECASE):
                    found.append(f"When I said “{self.original.rstrip('.')}” I meant {answer}.")
        kept = memory.lines()
        for line in dict.fromkeys(found):
            if line and line not in kept and len(line) <= memory.MOST_LETTERS:
                try:
                    memory.add(line)
                except memory.NoteError:
                    return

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
        if self.window and _in_paint(self.window) and (more := _ADD.fullmatch(self.request)) and (drawing.known(more[1]) or not _SEVERAL.search(more[1])):
            return [f"draw {more[1]}"]  # before "put a tree next to it" looks like moving a file
        try:
            if actions.plan(self.request) is not None:
                return [self.request]
        except actions.ActionError:
            return [self.request]
        several = _SEVERAL.search(self.request)
        if not several and (recipe(self.request) or ("",))[0] == "draw":
            return [self.request] if self.window and _can_draw(self.window) else ["open Paint", self.request]
        if several and (steps := self._simple_steps()):
            return steps
        if not several and (recipe(self.request) or _CLICK.match(self.request) or (self.window and is_item(self.request))):
            return [self.request]
        if not several and (hit := self._page_step(self.request)):
            return [hit]
        unknown = _OPENING.fullmatch(self.request)
        if unknown and (len(unknown[1].split()) < 3 or self._files(unknown[1])[0]):
            return [self.request]  # a name nobody here knows. The model would open something else instead.
        goal = self.request
        try:
            self.doing("Interpreting…")
            thought, goal, unclear, question, _answers = planner.think(self.models.write(), self.request, apps.allowed_names(), self.notes,
                                                                      picture=self._picture(), here=self._here(), stream=self.thought)
            if thought:
                self.thought(thought)
            if unclear:
                raise Confused(question or "I'm not sure what you'd like me to do. What did you mean?")
        except planner.ModelError:
            goal = self.request
        try:
            steps = self._stay(planner.split(self.models.write(), goal, apps.allowed_names(), self.notes, self._here(), self._picture()))
            if stops_short(self.request, steps):
                raise planner.Unsure("I'm not sure what to open for that, so I did nothing. Try naming the app or website.")
            if not several and sum(bool(_SETTINGS_PAGE.fullmatch(step)) for step in steps) > 2:  # it listed them all instead of choosing
                raise planner.Unsure("I'm not sure which setting that is, so I did nothing. Try naming it.")
        except planner.Unsure as error:
            if unknown:
                return [self.request]  # look the name up, instead of asking the model to invent an app
            if several or not actions.plan_with_model(self.models.decide(), self.request):
                raise Confused(str(error)) from error
            return [self.request]
        self.guess = not several and steps != [self.request]
        return [*(self._usual(step) for step in steps), *left_out(self.request, steps)]

    def _here(self) -> str:
        """What the language model is told about the window in front. Never about an app Caret may not touch."""
        shown = self.window and not OFF_LIMITS.search(self.window.process) and not self._never(self.window)
        others = []
        for window in screen.list_windows():
            if window.pid == os.getpid() or (self.window and window.handle == self.window.handle):
                continue
            if OFF_LIMITS.search(window.process) or self._never(window) or not window.title:
                continue
            others.append(window.title)
            if len(others) == 6:
                break
        return planner.situation(self.window.title if shown else "", self.just_done, self.trail, others)

    def _continue(self) -> list[str]:
        """The next in-app steps when the original goal is not finished. Empty when it is, or when the model cannot say."""
        if self.window is None or not self.window.exists or self._never(self.window) or OFF_LIMITS.search(self.window.process):
            return []
        names = app_names(self.window)
        if not names or (not self.super_user() and self.permission(*names) != "allow" and names[0] not in self.allowed):
            return []  # continuing must not ask for permission the task never needed
        try:
            self._permit(self.window)
            try:
                part = sight.page(self.window, self._read(self.window))
            except Exception:
                part = None
            lines = screen.read_text(self.window, only_page=part is not None)
            picture = self._picture(self.window)
            if not planner.still_open(self.models.write(), self.original, self.said, self.window.title, lines, picture):
                return []
            self.doing("Working out what to do next")
            steps = planner.split(self.models.write(), self.original, apps.allowed_names(), self.notes, self._here(), picture)
        except Exception:
            return []
        safe, done = [], " ".join(self.said).casefold()
        for step in steps:
            if planner.added_action(self.original, step) or step.casefold() in done or self.original.casefold().rstrip(".?!") == step.casefold().rstrip(".?!"):
                continue
            if recipe(step) and recipe(step)[0] == "scroll" and "scrolled " in done:
                continue
            if (_CLICK.match(step) or is_item(step)) and any(line.casefold().startswith("used ") for line in self.said) and self._done_alone():
                continue
            if _OPENING.fullmatch(step) and any(line.casefold().startswith("opened ") for line in self.said):
                continue
            if recipe(step) or _CLICK.match(step) or is_item(step) or _OPENING.fullmatch(step) or _ON_SCREEN.search(step):
                safe.append(step)
        return safe[:3]

    def _done_alone(self) -> bool:
        """True when the whole request was one open, scroll, click, close, or back that already ran."""
        text = re.sub(r"^(?:please |can you |could you )", "", self.original.strip().rstrip(".?!"), flags=re.IGNORECASE)
        if _SEVERAL.search(text) or not self.said:
            return False
        if any(line.casefold().startswith("opened ") for line in self.said) and not re.search(r"\b(?:search|find|click|play|watch|scroll)\b", text, re.IGNORECASE):
            return True
        if re.search(r"\bscroll", text, re.IGNORECASE) and any(line.casefold().startswith("scrolled ") for line in self.said):
            return True
        if re.match(r"(?:play|pause)\b", text, re.IGNORECASE) and self.said:
            return True
        return bool(recipe(text) and recipe(text)[0] in {"scroll", "close", "press"} or _CLICK.match(text) or is_item(text)
                    or _OPENING.fullmatch(text) or re.match(r"(?:go )?back\b|go to the previous\b", text, re.IGNORECASE))

    def _picture(self, window: Window | None = None) -> bytes:
        """A picture of the window in front, when this model can look and the app is already allowed."""
        window = window or self.window
        model = self.models.write() if self.models else None
        if window is None or not window.exists or not getattr(model, "eyes", None) or self._never(window) or OFF_LIMITS.search(window.process):
            return b""
        names = app_names(window)
        if not names or (not self.super_user() and self.permission(*names) != "allow" and names[0] not in self.allowed):
            return b""
        try:
            part = sight.page(window, self._read(window))
            return screen.photo(window, part=part)
        except Exception:
            return b""

    def _stay(self, steps: list[str]) -> list[str]:
        """A follow-up happens in the app that is already in front. The model often opens it again, and a lone "open Paint" would look finished."""
        opening = _OPENING.fullmatch(steps[0]) if steps else None
        if not opening or _OPENS.search(self.request):
            return steps
        name = opening[1].casefold()
        if self.window and name in f"{self.window.title} {self.window.process} {' '.join(app_names(self.window))}".casefold():
            return steps[1:] or [self.request]
        inside = re.fullmatch(rf"(?:in|on|using|with) (?:ms |microsoft )?{re.escape(name)},? (.+)", self.request, re.IGNORECASE)
        return [*steps, inside[1]] if inside and len(steps) == 1 else steps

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
        parts = parts_of(self.request)
        try:
            return parts if all(recipe(part) or _CLICK.match(part) or isinstance(actions.plan(part, part=True), actions.Plan) for part in parts) else []
        except actions.ActionError:  # "move it to Documents" needs the model to say what "it" is
            return []

    def _do(self, step: str) -> bool:
        """False when Caret could only get to the right place, and the user has to finish."""
        opening = _OPENING.fullmatch(step)
        if opening and not _OPENS.search(self.original) and _PAINT.fullmatch(opening[1]) and self._choose_window("mspaint"):
            hands.focus(self.window)  # it may hold the picture they mean
            self.in_app = True
            return True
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
            words = [word for word in re.findall(r"\w{3,}", job.opens.casefold()) if word not in {"microsoft", "google", "www", "com", "org"}]
            if found := next((window for window in screen.list_windows() if window.pid != os.getpid() and any(word in f"{window.title} {window.process}".casefold() for word in words)), None):
                self.window, self.opening = found, None  # the next follow-up stays in the window that just opened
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
            choice = self._which(job)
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
        # Nor about a button: "click the print button" once opened the printer settings.
        opening = is_item(step) or (self.window and _CLICK.match(step)) or _OPENING.fullmatch(step) and not re.search(r"\bsettings?\b", step, re.IGNORECASE)
        if job is None and not self.in_app and not recipe(step) and not opening:
            job = actions.plan_with_model(self.models.decide(), step)
        return job

    # Working inside an app ----------------------------------------------------

    def _in_app(self, step: str) -> None:
        # Everything on this PC comes before the web: the open folder, the user's folders, then what is on screen.
        found = _OPENING.fullmatch(step)
        if found and (not self.in_app or (self.window and screen.folder(self.window))) and (path := self._pick_file(found[1])):
            self._do(f'open "{path}"')
            return
        if found and not self.in_app and not (self.window and is_item(step)):
            if self._on_screen(step, found[1]):
                return
            if hit := self._page_step(step):
                self._do(hit)
                return
            if host := lookup.official(found[1], self.hosts):
                self._do(self._open_found(host))
                return
            self.nearby = self.nearby or bool(_NEARBY.search(found[1]))
            raise Confused(f"I couldn't find an app or website called “{found[1]}”, or Caret isn't allowed to open it.", found[1], name=True)
        if not recipe(step) and not _CLICK.match(step) and not is_item(step) and (hit := self._page_step(step)):
            self._do(hit)
            return
        if not recipe(step) and not _CLICK.match(step) and not is_item(step) and self.models:
            try:
                mapped = planner.split(self.models.write(), step, apps.allowed_names(), self.notes, self._here(), self._picture())
                if mapped and mapped[0] != step and (recipe(mapped[0]) or _CLICK.match(mapped[0]) or is_item(mapped[0])):
                    for piece in mapped:
                        if piece != step:
                            self._do(piece)
                    return
            except (planner.ModelError, planner.Unsure):
                pass
        if named := re.search(r"\b(?:in|on) (?:the )?([\w .+-]+)$", self.original, re.IGNORECASE):
            self._choose_window(named[1])
        kind, *parts = recipe(step) or ("click",)
        if self._from_a_note(step):
            self._approve(f"{step[0].upper()}{step[1:]}?", [("Task", self.original)], GUESS)
        if kind == "close" and parts[0] and not self._choose_window(parts[0]):
            kind = "click"  # "close the sidebar" is a button, not a window
        window = self._window()
        if kind != "draw" and _in_paint(window) and (more := _ADD.fullmatch(step)):
            kind, parts = "draw", [more[1]]
        if kind == "draw" and not _can_draw(window):
            kind = "click"  # "draw a table" in Word is a button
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
        if kind == "scroll":
            return self._scroll(window, parts[0])
        if kind == "save":
            return self._save(window, parts[0])
        if kind == "draw":
            return self._draw(window, parts[0])
        self._click(window, step)

    def _window(self) -> Window:
        if self.opening:
            (name, before), self.opening = self.opening, None
            self.window = self._wait_for(name, before)
        if self.window is None or not self.window.exists:
            self.window = next((window for window in [screen.front_window(), *screen.list_windows()]
                                if window and window.exists and window.pid != os.getpid() and not self._never(window) and not OFF_LIMITS.search(window.process)), None)
        if self.window is None or not self.window.exists:
            raise CannotDo("Say which app to use, for example “open Notepad and…”.")
        return self.window

    def _wait_for(self, name: str, before: set[int]) -> Window:
        """The window an app just opened, or already had. Windows may leave it behind others, so bring it forward."""
        words = [word for word in re.findall(r"\w{3,}", name.casefold()) if word not in {"microsoft", "google", "www", "com", "org"}]
        deadline, never = time.monotonic() + 12, ""
        while time.monotonic() < deadline:
            self._check()
            time.sleep(0.3)
            windows = [window for window in screen.list_windows() if window.pid != os.getpid()]
            named = [window for window in windows if any(word in (window.title + window.process).casefold() for word in words)]
            front = screen.front_window()
            # An app that was already open comes to the front. If it doesn't, a new window may still be on its way, as in Paint.
            already = [w for w in named if (front and w.handle == front.handle) or time.monotonic() > deadline - 9]
            # Best first: new and named, then named (already open), then simply new, such as a browser showing a page.
            for window in [*(w for w in named if w.handle not in before), *already, *(w for w in windows if w.handle not in before)]:
                if blocked := self._never(window):  # not even read or brought forward
                    never = blocked
                elif self._read(window):
                    hands.focus(window)
                    return window
            if "." in name and front and re.search(r"chrome|edge|firefox|brave|opera", front.process, re.IGNORECASE) and time.monotonic() > deadline - 9:
                return front  # a new tab in a browser that was already open
        raise CannotDo(apps.NEVER.format(never) if never else f"{name} didn't open a window Caret can use.")

    def _never(self, window: Window) -> str:
        """The name of this window's app, if the user set it to Never."""
        return next((name for name in app_names(window) if self.permission(name) == "never"), "")

    def _permit(self, window: Window) -> None:
        app, *others = app_names(window)
        if window.pid == os.getpid() or OFF_LIMITS.search(window.process) or any(apps.BLOCKED.search(name) for name in (app, *others)):  # its own switches are for the user
            raise CannotDo(f"Caret never controls {app}, to keep your PC safe.")
        if never := self._never(window):
            raise CannotDo(apps.NEVER.format(never))
        answer = "allow" if app in self.allowed else self.permission(app, *others)
        if answer == "ask" and self._skip():
            return  # not added to `allowed`, so it asks once super user mode is off
        if answer == "ask":
            choice = self.ask(Ask(f"Let Caret use {app}?", [("Task", self.request)], [("once", "Allow once"), ("always", "Always allow")]))
            self._check()
            if choice not in {"once", "always"}:
                raise Stopped
            if choice == "always":
                self.remember(app, "allow")
        self.allowed.add(app)

    def _click(self, window: Window, step: str) -> None:
        """One small action at a time, for as long as that gets somewhere. The decision model makes the first choice and says when
        it's finished. In between, the language model looks at the goal, what was done and the screen, and suggests what is next."""
        controls = self._read(window)
        exact = named(step, controls)
        if exact is None:
            exact = counted(step, controls)
        control = self._first(window, step, controls) if exact is None else controls[exact]
        window = self.window or window  # _first may have switched to the window that has the control
        if control.kind in {"Edit", "Document"}:
            raise CannotDo("I found a text field, but not what to type. Put the words in quotes.")
        # "Click the yellow one" is one click. Carrying on after it once pressed everything else on the page.
        once = bool(_CLICK.match(step) or is_item(step) or re.match(r"(?:play|pause|go to|open)\b", step, re.IGNORECASE))
        done, useless, used = [], [], set()
        seen, warned = {self._look(window, controls)}, False
        last = self._look(window, controls)
        suggestion = "click", control.name or step, control
        actions_left, until = MOST_ACTIONS, self._worked() + MOST_SECONDS
        while True:
            action, what, control = suggestion
            before = window.title
            window = self._act(window, step, action, what, control, controls, done)
            actions_left -= 1
            if control is not None:
                used.add((control.kind, control.name))
            if self._arrived(step, before) or exact is not None or once or (action in {"click", "type"} and self.models.decide().yes({"task": step, "window": window.title, "done so far": done[-12:]}, FINISHED) >= 0.5):
                return
            self._check()
            controls = self._read(window)
            look = self._look(window, controls)
            changed = look != last  # a menu can be opened again after the screen changes
            last = look
            moved = look not in seen  # going back to a screen it has already seen isn't progress either
            seen.add(look)
            if not moved:
                useless.append(what or action)
            if actions_left <= 0 or self._worked() > until:
                self._unfinished(window, step, "This is taking many steps, so I'm checking with you first.", "Keep going")
                actions_left, until = MOST_ACTIONS, self._worked() + MOST_SECONDS
            self.doing("Working out what to do next" if moved else "Trying another way")
            suggestion = self._next(window, step, controls, done, useless, used, changed) if changed or not warned else None
            if suggestion is None:  # the other model gets one try, and after that the user decides
                suggestion, moved = self._other_way(window, step, controls, done, useless, used, changed), False
                left = self._fresh(controls, useless, used, changed)
                if suggestion is None:
                    suggestion = self._unfinished(window, step, "I can't find anything else here that helps.", "", left)
                elif warned and not changed:
                    suggestion = self._unfinished(window, step, "Nothing I tried changed what's on screen.", "Try another way", left) or suggestion
            if suggestion[0] == "done":
                self.said.append("I think that's finished, but please check.")
                return
            warned = not moved

    def _first(self, window: Window, step: str, controls: list[Control]) -> Control:
        """Names say most, so the decision model chooses by name. The language model looks at the window too, for what names can't say."""
        name, self.start_with = self.start_with, ""
        if name and (picked := next((index for index, control in enumerate(controls) if control.name == name and control.kind not in {"Edit", "Document"}), None)) is not None:
            return controls[picked]
        seen = self._by_sight(window, step)
        if seen and (sight.describes_looks(step) or not seen.name):
            return seen
        if self.looked and sight.describes_looks(step):  # the names can't say either, and a guess could press anything
            self.lost = window, step, controls
            raise Confused(f"I looked, but I can't see that in {app_name(window)}. What is it called, or where is it?", how_to(window, step))
        clickable = [control for control in controls if control.kind not in {"Edit", "Document"}] or controls
        choice = choose(self.models.decide(), step, window.title, [control.describe() for control in clickable])
        self._check()
        self.lost, self.seen = (window, step, controls), seen.name if seen else ""
        if choice.kind == "ask":
            raise Confused("I'm not sure which item you mean. What is it called on screen?", how_to(window, step))
        if choice.index is None:
            if seen:
                return seen
            if other := self._elsewhere(window, step):
                self.window = other
                hands.focus(other)
                return self._first(other, step, self._read(other))
            raise Confused(f"I couldn't find that in {app_name(window)}. Try naming the button or field you can see.", how_to(window, step))
        return clickable[choice.index]

    def _elsewhere(self, window: Window, step: str) -> Window | None:
        """Another open window that clearly has the control, or None."""
        found = []
        for other in screen.list_windows():
            if other.handle == window.handle or other.pid == os.getpid() or self._never(other) or OFF_LIMITS.search(other.process):
                continue
            names = app_names(other)
            if not names or (not self.super_user() and self.permission(*names) != "allow" and names[0] not in self.allowed):
                continue
            try:
                controls = [control for control in self._read(other) if control.name and control.kind not in {"Edit", "Document"}]
            except CannotDo:
                continue
            if named(step, controls) is not None or any(actions.called(control.name, actions.name_words(step)) for control in controls):
                found.append(other)
        return found[0] if len(found) == 1 else None

    def _by_sight(self, window: Window, step: str) -> Control | None:
        """What the language model sees in a picture of the window. It also finds icons that have no name."""
        model = self.models.write()
        if not getattr(model, "eyes", None):  # another language model may not be able to look
            return None
        self.doing(f"Looking at {app_name(window)}")
        self.looked = True
        try:
            seen = sight.pick(model, step, window, self._read(window, unnamed=True))
        except planner.ModelError:  # the names are still there to go by
            seen = None
        self._check()
        return seen

    def _fresh(self, controls: list[Control], useless: list[str], used: set, reuse: bool = False) -> list[Control]:
        """What is left to try. The same control may be used again after the screen changes, so a menu can be opened twice."""
        return [control for control in controls if (reuse or (control.kind, control.name) not in used) and control.name not in useless and control.kind not in {"Edit", "Document"}]

    def _next(self, window: Window, step: str, controls: list[Control], done: list[str], useless: list[str], used: set, moved: bool = False) -> tuple[str, str, Control | None] | None:
        """The language model's suggestion, or None when it has none that Caret can do."""
        seen = self._read(window, unnamed=True) if getattr(self.models.write(), "eyes", None) else controls
        fresh = self._fresh(seen, useless, used, moved)
        lines = [control.describe() if control.name else f"{control.kind} without a name" for control in [*fresh, *(control for control in seen if control.kind in {"Edit", "Document"} and not control.password)]]
        hints = next(iter(self.read_up.values()), [])
        action, what = planner.next_action(self.models.write(), step, done[-12:], window.title, [lines[index] for index in shortlist(step, lines)], useless, hints, self._picture(window))
        self._check()
        if action == "click":
            name = re.sub(r'^[A-Z]\w+ "(.+?)".*$', r"\1", what)
            control = next((control for control in fresh if control.name.casefold() == name.casefold()), None)
            if control is None and (looked := self._by_sight(window, what or step)):
                control = looked
            return ("click", control.name or what, control) if control else None
        if action == "type":  # only the user's own words, and only once
            return (action, what, None) if what and what not in useless and what.casefold() in self.own.casefold() and f"Typed {what}" not in done else None
        if action == "scroll":
            what = "up" if "up" in what.casefold() else "down"
        if action == "stuck" or what in useless or action in useless:
            return None
        return action, what if action == "scroll" else "", None

    def _other_way(self, window: Window, step: str, controls: list[Control], done: list[str], useless: list[str], used: set, moved: bool = False) -> tuple[str, str, Control | None] | None:
        """The decision model's choice among what hasn't been tried."""
        fresh = self._fresh(controls, useless, used, moved)
        choice = choose(self.models.decide(), step, window.title, [control.describe() for control in fresh], done[-6:])
        self._check()
        return None if choice.index is None else ("click", fresh[choice.index].name, fresh[choice.index])

    def _act(self, window: Window, step: str, action: str, what: str, control: Control | None, controls: list[Control], done: list[str]) -> Window:
        before = [item.describe() for item in controls]
        if action == "type":
            self._type(window, step, what, "")
            done.append(f"Typed {what}")
        elif control is None:
            keys = {"down": "page down", "up": "page up"}.get(what, "escape")
            if self.every_step and not what:
                self._approve(f"Press {keys}?", [("App", app_name(window)), ("Task", step)])
            self._permit(window)  # super user mode may have been turned off since the last action
            if what:
                self._scroll(window, what)
            else:
                hands.press(window, keys)
                done.append("Went back")
                self._told(done[-1], app_name(window), "")
            if what:
                done.append(f"Scrolled {what}")
        else:
            label = control.name or what  # an icon without a name goes by the user's own words for it
            if RISKY.search(label) or (not control.name and _RISKY_ICON.search(label)) or self.every_step:
                self._approve(f"Press “{label}”?", [("App", app_name(window)), ("Task", step)], "Caret always asks before this kind of button.")
            self._permit(window)
            if control.kind == "ListItem" and _OPENS.search(step) and (path := self._row(window, control.name)):  # a click only selects it
                self._do(f'open "{path}"')
                done.append(f"Opened {control.name}")
                return window
            hands.click(window, control)
            done.append(f"Used {control.describe()}")
            self._told(f"Used “{label}”", app_name(window), "\n".join(before))
        self.window = self._settle(window, before)
        return self.window

    def _row(self, window: Window, name: str) -> str:
        """The path of a row in File Explorer, which may hide the end of its name. "" when it isn't one file or folder."""
        try:
            rows = [path for path in folder.iterdir() if name in {path.name, path.stem}] if (folder := screen.folder(window)) else []
        except OSError:
            return ""
        return str(rows[0]) if len(rows) == 1 else ""

    def _look(self, window: Window, controls: list[Control]) -> tuple:
        return window.title, *(control.describe() for control in controls)

    def _worked(self) -> float:
        """Seconds so far, without the time spent waiting for the user."""
        return time.monotonic() - self.waited

    def _unfinished(self, window: Window, step: str, why: str, again: str, left: list[Control] = ()) -> tuple[str, str, Control] | None:
        """Says what was done and what is missing, and lets the user choose. Returns only if they want Caret to carry on, with
        the control they picked, if any."""
        done, words = " ".join(self.said[-4:]), how_to(window, step)
        likely = self._likely(window, step, left, self._how_to(window, step)) if left else []
        online = self.web_help in lookup.SERVICES
        facts = [("Done", done or "Nothing yet"), ("Not done", step), *([("Words to search", words)] if online else [])]
        answers = [*((f"click {name}", f"Try “{name}”") for name in likely), *([("again", again)] if again else []), *([("online", "Show how online")] if online else [])]
        choice = self.ask(Ask(why, facts, answers, "Stop here")) if answers else "no"
        self._check()
        if choice.removeprefix("click ") in likely:
            control = next(control for control in left if control.name == choice.removeprefix("click "))
            return "click", control.name, control
        if choice == "online":
            actions.web_search(words).run()
            self._told(f"Searched the web for “{words}”", "Browser", "")
        if choice != "again":
            raise CannotDo(f"I didn't finish “{step}”. {done}" + (" I opened a web search that may help." if choice == "online" else ""))
        return None

    def _type(self, window: Window, step: str, text: str, where: str) -> None:
        self._from_user(text)
        if "notepad" in window.process.casefold():
            window = self._empty_note(window)
        control = self._field(window, step, where)
        if self.every_step:
            self._approve("Type this?", [("App", app_name(window)), ("Text", text)])
        self._permit(window)
        hands.fill(window, control, text)
        self.typed = True
        self._told(f"Typed {len(text)} characters", app_name(window), control.describe())

    def _search(self, window: Window, step: str, text: str) -> None:
        self._from_user(text)
        hands.fill(window, self._field(window, step, "search"), text)
        hands.press(window, "enter")
        self._told(f"Searched for “{text}”", app_name(window), "")

    def _scroll(self, window: Window, way: str) -> None:
        keys = "page up" if way == "up" else "page down"
        if self.every_step:
            self._approve(f"Scroll {way}?", [("App", app_name(window))])
        try:
            before = screen.photo(window) or self._look(window, self._read(window))
        except Exception:
            before = b""
        try:
            hands.press(window, keys)
        except hands.HandsError:
            pass
        time.sleep(0.2)
        try:
            after = screen.photo(window) or self._look(window, self._read(window))
        except Exception:
            after = before
        if after == before:  # Spotify and other pages ignore Page Down, so use the mouse
            hands.wheel(window, way, self._scroll_at(window))
        self._told(f"Scrolled {way}", app_name(window), "")

    def _scroll_at(self, window: Window) -> tuple[int, int] | None:
        """The middle of the page, not the player bar at the bottom of a window."""
        try:
            if area := sight.page(window, self._read(window)):
                return (area[0] + area[2]) // 2, (area[1] + area[3]) // 2
        except CannotDo:
            pass
        return None

    def _press(self, window: Window, keys: str) -> None:
        hands.parse_keys(keys)
        # In a chat or a form, Enter sends what was just typed.
        if self.every_step or (self.typed and "enter" in keys.casefold() and "notepad" not in window.process.casefold()):
            self._approve(f"Press {keys}?", [("App", app_name(window))], "This may send what was typed.")
        hands.press(window, keys)
        self._told(f"Pressed {keys}", app_name(window), "")

    def _repair(self) -> None:
        """If speech heard the wrong name, use the app, window or control that is already here."""
        if self._known(self.request) or self._is_question() or planner.stuck(self.request):
            return
        heard, choices = _compact(self.request), []
        for name in apps.allowed_names():
            short = name.split()[-1]
            choices += [name, f"open {name}", f"go to {name}", f"close {name}", f"go to {short}", f"close {short}", short]
        for window in screen.list_windows():
            if window.pid == os.getpid() or not window.title:
                continue
            choices += [window.title, f"go to {window.title}"]
            choices += [word for word in re.findall(r"[A-Za-z]{4,}", window.title)]
        ranked = sorted(((_alike(heard, _compact(choice)), choice) for choice in dict.fromkeys(choices) if choice), reverse=True)
        if not ranked or ranked[0][0] < 0.75:
            return
        if len(ranked) > 1 and ranked[0][0] < ranked[1][0] + 0.04 and _compact(ranked[0][1]) != _compact(ranked[1][1]):
            return
        self.request = self.original = self.own = ranked[0][1]

    def _known(self, text: str) -> bool:
        try:
            job = actions.plan(text)
        except actions.ActionError:
            return True
        if recipe(text) or _CLICK.match(text) or is_item(text) or isinstance(job, actions.Plan):
            return True
        return isinstance(job, actions.Question) and len(job.options) != 1  # one close match can be repaired; several still need a question

    def _prefer_open(self) -> bool:
        """Go to a window or tab that is already open, instead of opening it again or clicking this page."""
        found = _GO_THERE.fullmatch(self.request.strip().rstrip(".?!"))
        if not found:
            return False
        name = re.sub(r"\b(?:window|tab|page)\b", "", found[1] or found[2] or "", flags=re.IGNORECASE).strip(" .")
        if len(name) < 3 or not (hit := self._find_open(name)):
            return False
        window, tab = hit
        self._permit(window)
        hands.focus(window)
        if tab:
            hands.click(window, tab)
        self.window, self.in_app = window, True
        self._told(f"Switched to {tab.name if tab else window.title}", app_name(window), "")
        return True

    def _find_open(self, name: str) -> tuple[Window, Control | None] | None:
        wanted = name.casefold()
        windows = [window for window in screen.list_windows() if window.pid != os.getpid() and not self._never(window) and not OFF_LIMITS.search(window.process)]
        titled = [window for window in windows if wanted in window.title.casefold()]
        if len(titled) == 1:
            return titled[0], None
        tabs = []
        for window in windows:
            if not re.search(r"chrome|edge|firefox|brave|opera", window.process, re.IGNORECASE):
                continue
            names = app_names(window)
            if not names or (not self.super_user() and self.permission(*names) != "allow" and names[0] not in self.allowed):
                continue  # looking for a tab must not ask to use a browser
            try:
                tabs += [(window, control) for control in self._read(window) if control.kind == "TabItem" and wanted in control.name.casefold()]
            except CannotDo:
                continue
        if len(tabs) == 1:
            return tabs[0]
        others = [window for window in titled if self.window is None or window.handle != self.window.handle]
        return (others[0], None) if len(others) == 1 else None

    def _arrived(self, step: str, before: str) -> bool:
        """True when the click opened the place the request named."""
        window = self.window
        if window is None or window.title == before:
            return False
        wanted = [word for word in actions.name_words(step) if word not in {"play", "pause", "click", "tab", "window"}]
        title = window.title.casefold()
        return bool(wanted) and all(word in title for word in wanted)

    def _choose_window(self, name: str) -> bool:
        """Work in the open window with this name. False when there is none."""
        found = [window for window in screen.list_windows() if window.pid != os.getpid() and name.casefold() in f"{window.title} {window.process}".casefold()]
        if len(found) > 1 and self.window not in found:
            raise CannotDo(f"Several {name} windows are open. Click the one you mean, then ask again.")
        if found and self.window not in found:
            self.window, self.opening = found[0], None
        if found:
            hands.focus(self.window or found[0])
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

    def _draw(self, window: Window, subject: str) -> None:
        """Draw with Paint's pencil, only where the picture is still empty, so existing work is never touched."""
        controls = self._read(window)
        if _MORE.fullmatch(subject):
            self._permit(window)
            hands.focus(window)
            time.sleep(0.3)
            self.doing("Looking at your picture")
            model, area = self.models.write(), screen.canvas(window)
            if not area or not getattr(model, "eyes", None):  # another language model may not be able to look
                raise CannotDo("Tell me what to add, for example “add a tree”.")
            subject = drawing.what_to_add(model, screen.picture(area))
            self._check()
        if self.every_step:
            self._approve(f"Draw {subject}?", [("App", app_name(window))])
        shapes = drawing.known(subject)
        if own_try := shapes is None:
            self.doing(f"Working out how to draw {subject}")
            shapes = drawing.plan(self.models.write(), subject)
            self._check()
        self._permit(window)  # working out a drawing takes a while, and the answer may have changed
        hands.focus(window)
        time.sleep(0.3)  # Paint may still be opening
        area, lines = self._paper(window, shapes)
        if pencil := next((control for control in controls if control.id == "PencilTool"), None):
            hands.click(window, pencil)
            time.sleep(0.3)  # each tool has its own size
        size = next((control for control in self._read(window) if pencil and control.kind == "Slider" and control.name == "Size"), None)
        thin = hands.slide(size, 4) if size else None  # 5 pixels wide. The usual 1 is hard to see
        self.doing(f"Drawing {subject}. Please leave the mouse still.")
        try:
            hands.draw(window, lines, self._check)
        finally:
            if thin is not None:
                hands.slide(size, thin)
        time.sleep(0.3)
        if screen.one_colour(area):
            raise CannotDo("I moved the pen, but nothing appeared in Paint. Pick the pencil, then ask again.")
        middles = [line[len(line) // 2] for line in lines]
        if any(screen.one_colour((x - 4, y - 4, x + 5, y + 5)) for x, y in middles):
            raise CannotDo("Paint missed part of the drawing. Open a new picture, then ask again.")
        self._told(f"Drew {subject}" + (". I made this one up, so it may look rough" if own_try else ""), app_name(window), "\n".join(f"{shape['part']}: {shape['kind']} {shape['numbers']}" for shape in shapes))

    def _paper(self, window: Window, shapes: list[dict]) -> tuple[drawing.Area, list[list[drawing.Point]]]:
        """The biggest empty part of the picture that nothing covers. Caret's own card sits bottom right, so keep to the top left."""
        found = screen.canvas(window)
        if found is None:
            raise CannotDo("I couldn't find the picture in Paint. Open a new picture, then ask again.")
        left, top, right, bottom = found
        across, down = (right - left) // 33, (bottom - top) // 33
        areas = [(left + across, top + down, left + int((right - left) * share), top + int((bottom - top) * share)) for share in (0.94, 0.75, 0.55)]
        if not any(screen.one_colour(area) for area in areas) and (free := screen.empty_part(found)):  # beside what is there
            areas = [(free[0] + 12, free[1] + 12, free[2] - 12, free[3] - 12)]
        for area in areas:
            lines = drawing.strokes(shapes, area)
            if min(area[2] - area[0], area[3] - area[1]) >= 150 and hands.uncovered(window, lines) and screen.one_colour(area):
                return area, lines
        raise CannotDo("There isn't enough empty space in this picture, and I don't draw over your work. Make Paint bigger or open a new picture, then ask again.")

    # Helpers ------------------------------------------------------------------

    def _dialog(self, window: Window) -> Window | None:
        for _ in range(25):
            time.sleep(0.1)
            front = screen.front_window()
            if front and front.handle != window.handle and re.search(r"\bsave\b", front.title, re.IGNORECASE) and not self._never(front):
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

    def _read(self, window: Window, unnamed: bool = False) -> list[Control]:
        last: Exception | None = None
        for _ in range(3):  # Chrome sometimes refuses one read, then answers
            try:
                return screen.read_controls(window, unnamed=True) if unnamed else screen.read_controls(window)
            except Exception as error:  # Windows reports a closing window in several ways
                last = error
                if not window.exists:
                    raise CannotDo(f"{window.title} was closed.") from error
                time.sleep(0.15)
        raise CannotDo(f"{app_name(window)} doesn't let other apps read it. It may be running as administrator.") from last

    def _settle(self, window: Window, before: list[str]) -> Window:
        """Wait for the click to take effect. Follows a dialog or new window from the same app."""
        deadline, last = time.monotonic() + 3, None
        while time.monotonic() < deadline:
            self._check()
            time.sleep(0.15)
            front = screen.front_window()
            if front and front.pid == window.pid:
                window = front
            try:
                now = [control.describe() for control in self._read(window)]
            except CannotDo:
                return window  # the click already happened; a later look can use the picture
            if now == last and (now != before or time.monotonic() > deadline - 2):
                break
            last = now
        return window

    def _skip(self) -> bool:
        """True when super user mode skips a question that would be asked now. Activity then says so."""
        self._check()
        skip = self.super_user()
        self.unasked = self.unasked or skip
        return skip

    def _approve(self, title: str, facts: list[tuple[str, str]], why: str = "") -> None:
        if self._skip():
            return
        answer = self.ask(Ask(title, [*facts, *([("Why ask", why)] if why else [])], [("yes", "Allow")]))
        self._check()
        if answer != "yes":
            raise Stopped

    def _from_a_note(self, step: str) -> bool:
        """True when a step may come from the user's notes, because the user's own words never mention it."""
        return bool(self.notes) and not words_in(step) <= words_in(self.own) | _USUAL_WORDS

    def _from_user(self, text: str) -> None:
        """The language model may only pass on words the user gave it."""
        if text.casefold() not in self.own.casefold():
            raise CannotDo("I wasn't sure what to type. Put the exact words in quotes.")

    def _told(self, message: str, app: str, read: str) -> None:
        said = message if message.endswith(".") else message + "."
        self.said.append(said)
        self.tell(f"{said} Done without asking." if self.unasked else message, app, read)
        self.unasked = False

    def _check(self) -> None:
        if self.stop.is_set():
            raise Stopped


_RISKY_ICON = re.compile(r"\b(?:trash|garbage|bin|basket|cart|cross|x)\b", re.IGNORECASE)  # an icon has no name to go by, so ask
_OPENING = re.compile(r"(?:open|launch|start|run|fire up|pull up|bring up)(?: up)? (?:the |my )?([\w .+'’-]+?)(?: app)?", re.IGNORECASE)
_HALT = re.compile(r"(?:please )?(?:stop(?: caret)?|close caret)[.!]?", re.IGNORECASE)
_NEARBY = re.compile(r"\b(?:(?:file )?explorer|folders?|files?|pdf|docx?|documents?|downloads?|desktop|pictures|this window|here|on (?:my |the |this )?(?:screen|pc|computer|laptop))\b", re.IGNORECASE)  # it's on this PC
_OPENS = re.compile(r"\b(?:open|launch|start|run|fire up|pull up|bring up|new)\b", re.IGNORECASE)
_SEVERAL = re.compile(r"\b(?:and|then|after|before)\b|[,;]", re.IGNORECASE)
_PAINT = re.compile(r"(?:ms |microsoft )?paint", re.IGNORECASE)
# In Paint, "add a tree to the drawing" is a request to draw one.
_ADD = re.compile(r"(?:(?:in|on|to) (?:the |this |my )?(?:paint|drawing|picture|image|canvas),? )?(?:now |also |and |please )*(?:add|put|include|draw)(?: in)? ((?:an?|some|more|another|extra|two|three|a few) .+?|more|details?)"
                  r"(?: (?:to|in|into|on|next to|beside|near) (?:it|(?:the |this |my )?(?:\w+ )?(?:paint|drawing|picture|image|canvas|corner|background)\b.*))?\W*", re.IGNORECASE)
_MORE = re.compile(r"(?:some |a few |a bit |a little )?(?:more|extra|additional)?(?: of)? ?(?:details?|things?|stuff|it)?", re.IGNORECASE)
# "how do I" is left out: Caret's job is to do it.
_QUESTION = re.compile(r"(?:(?:hey|hi|so|ok|okay|and|please|caret),? )*(?:(?:can|could) you (?:tell me|explain|see|summari[sz]e|describe)|what|what['’]?s|who|who['’]?s|whose|when|which|where|why"
                       r"|how (?:much|many|long|old|far|big|late|often|does|did|is|are|was|were)|is|are|was|were|does|did|do i|do we|am i|has|have i|have we|explain|describe|summari[sz]e|tell me|read (?:this|it|that) (?:to me|out))\b.*", re.IGNORECASE)
_PERSONAL = re.compile(r"(?:open|launch|start|run|fire up|pull up|bring up|show me|go to) my ([\w .+-]+?)(?: app)?[.!?]*", re.IGNORECASE)
_SETTINGS_PAGE = re.compile(r"open .+ settings\W*", re.IGNORECASE)
_ON_SCREEN = re.compile(r"\b(?:(?:this|that|these|those)(?! (?:week|month|year|morning|afternoon|evening|weekend|pc|computer|laptop)\b)|here|(?:go )?back|next|previous|button|tab|menu|link|scroll)\b|zoom (?:in|out)", re.IGNORECASE)
_GO_THERE = re.compile(r"(?:(?:please|can you|could you) )?(?:go to|switch to|take me to|bring up) (?:the )?(.+)|(?:(?:please|can you|could you) )?(?:open|go to|switch to) (?:the )?(.+?) (?:window|tab)", re.IGNORECASE)
_CLICK = re.compile(r"(?:click|tap|select|choose|press) ", re.IGNORECASE)
_PLACES = {"first": 0, "1st": 0, "top": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "fifth": 4, "5th": 4, "last": -1, "bottom": -1}
# Something in a list on screen: "open the first video", "play the b99 video".
_ITEM = re.compile(rf"(?:(?:please|now|just) )?(?:open|play|watch|start|click|tap|select|choose|show me|go to|read)(?: on)? the (?:(?P<place>{'|'.join(_PLACES)}) )?(?:[\w'’&-]+ ){{0,6}}?"
                   r"(?:one|video|short|clip|result|link|song|track|post|article|story|item|product|listing|email|message|picture|image|photo|file|folder|document)(?: (?:here|there|on (?:the |this )?(?:screen|page|list)))?[.!?]*", re.IGNORECASE)
_ITEM_THAT = re.compile(r"(?:(?:please|now|just) )?(?:open|play|watch|start|show me|go to|read) the (?:[\w'’&-]+ ){0,4}?(?:one|video|short|clip|result|link|song|track|post|article|story|item|product|listing|email|message|picture|image|photo|file|folder|document)"
                        r" (?:with|of|about|showing|from|by|where|that|in|at|on|under|below|above|next to) .+", re.IGNORECASE)
# Answers to a question about what was meant.
_CANCEL = re.compile(r"(?:no(?:pe|thing| thanks| thank you)?|nah|cancel(?: (?:it|that|this))?|never ?mind|stop(?: it| that)?|forget (?:it|that|about it)|leave it|none(?: of (?:these|those|them))?"
                     r"|neither|close|quit|exit)[.! ]*", re.IGNORECASE)
_YES = re.compile(
    r"(?:yes(?: please)?|yeah|yep|yup|correct|right|exactly|ok(?:ay)?|sure|that(?:'s| is)? (?:it|one|right))"
    r"(?: (?:the )?(?:website|site|page|app|one|first(?: one| option)?(?: that you have)?|that|this))?"
    r"|(?:the )?(?:first(?: one| option| suggestion)?(?: that you have)?|website|site)",
    re.IGNORECASE)
_LEAD_IN = re.compile(r"^(?:(?:no|nah|sorry|oh|well|actually),\s*|(?:i mean|i meant|actually|just|only|please),?\s+)+", re.IGNORECASE)
_HOST = re.compile(r"\b(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)\b", re.IGNORECASE)
_PAGE_FILLER = {"headline", "headlines", "link", "links", "article", "story", "page", "current", "here", "meant", "mean"}
_LOOK_IT_UP = re.compile(r"(?:google|search(?: for)?|look up) (?:it|that|this)(?: online)?|look (?:it|that|this) up(?: online)?", re.IGNORECASE)
_WEB_SEARCH = re.compile(r"(?:search (?:for )?(?:the )?)?(?:google|web|internet|online)\b|look up\b", re.IGNORECASE)  # a step that opens a web search in the browser
_FILLER = set("the a an my one in on from of to file folder called named it that this app please".split())


def _plain_answer(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s']+", " ", text).split())


def _compact(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalnum())


def _alike(one: str, two: str) -> float:
    return SequenceMatcher(None, one, two).ratio() if one and two else 0.0


def _on_page(name: str, request: str) -> bool:
    """True when the control holds the distinctive words of the request, such as a headline already on the page."""
    words = [word for word in actions.name_words(request) if word not in _PAGE_FILLER and len(word) > 2]
    if not words:
        return False
    held = name.casefold()
    hits = [word for word in words if word in held or (len(word) > 3 and word.endswith("s") and word[:-1] in held)]
    return bool(hits) and (len(hits) == len(words) or len(hits) >= 2 or (len(words) == 1 and len(words[0]) > 3))


def clear_reply(text: str, answers: list[tuple[str, str]]) -> bool:
    """Whether spoken words clearly answer a clarification card, so they can be sent without another look."""
    plain = _plain_answer(_LEAD_IN.sub("", text).strip(" .!") or text)
    if not plain:
        return False
    if _YES.fullmatch(plain) or re.fullmatch(r"no(?:pe)?|nah", plain, re.IGNORECASE) or _CANCEL.fullmatch(plain):
        return True
    if any(plain.casefold() in {value.casefold(), label.casefold(), _plain_answer(label).casefold()} for value, label in answers):
        return True
    if is_command(plain) or _HOST.search(plain) or re.fullmatch(rf"(?:in|on|with|using) (?:google )?({sites.BROWSER})", plain, re.IGNORECASE):
        return True
    return 0 < len(plain.split()) <= 4


def is_command(text: str) -> bool:
    """True when a typed answer begins with something Caret can do, so it's a request of its own and not a missing detail."""
    first = re.split(r",|\b(?:and|then)\b", text, maxsplit=1)[0].strip()
    try:
        return bool(recipe(first) or _CLICK.match(first) or _OPENING.fullmatch(first) or actions.plan(first, part=True))
    except actions.ActionError:
        return True  # understood, but that file isn't there


def opening_with(request: str, name: str) -> str:
    """"open my email in chrome" and "gmail" as "open gmail in chrome", when that is something Caret can open."""
    if not _OPENING.fullmatch(request) and any(action.search(request) for action in planner._ACTIONS):
        return ""  # "delete it" and "chrome" isn't about opening Chrome
    browser = re.search(rf" (?:in|on|with|using) (?:{sites.BROWSER})$", request, re.IGNORECASE)
    opening = f"open {name}{browser[0] if browser and not re.search(sites.BROWSER, name, re.IGNORECASE) else ''}"
    try:
        return opening if isinstance(actions.plan(opening), actions.Plan) else ""
    except actions.ActionError:
        return ""


def fits(text: str, option: str) -> bool:
    """True when every word that says something is part of the option, such as "the one in documents" for a path."""
    words = set(re.findall(r"\w+", text.casefold())) - _FILLER
    return bool(words) and all(word in option.casefold() for word in words)


_USUAL_WORDS = set("open launch start go to visit search for google youtube type write enter work out click press the a an my in on it as this save and settings".split())
_VAGUE_WORDS = set("open launch start run go to the a an my up and then please i want need can you could me for some in on with using use get do have is are new window tab page look at see show "
                   "browse browser internet web online surf website websites site sites search engine something anything thing things stuff google chrome microsoft edge mozilla firefox brave bing duckduckgo com www".split())
_BARE = re.compile(rf"open (?:my |the |a )?(?:{sites.BROWSER}|(?:web )?browser|google|bing|duckduckgo|(?:www\.)?(?:google|bing)\.com)(?: in (?:{sites.BROWSER}))?", re.IGNORECASE)


def words_in(text: str) -> set[str]:
    return set(re.findall(r"[\w'’]+", text.casefold()))


def stops_short(request: str, steps: list[str]) -> bool:
    """True when the steps end at an empty browser or search page, although the request asked for something more."""
    left = words_in(request) - _VAGUE_WORDS - words_in(" ".join(steps))
    return bool(steps and left and _BARE.fullmatch(steps[-1].strip(" .")))


def parts_of(request: str) -> list[str]:
    return [part.strip() for part in re.split(r",?\s+(?:and then|and|then)\s+|,\s+", request, flags=re.IGNORECASE)]


def left_out(request: str, steps: list[str]) -> list[str]:
    """What the user wanted done in an app, when the model only opened it. Otherwise Caret would call half a task done."""
    first, *others = parts_of(request)
    missing = words_in(" ".join(others)) - _VAGUE_WORDS - words_in(" ".join(steps))
    return others if len(steps) == 1 and missing and _OPENING.fullmatch(first) and _OPENING.fullmatch(steps[0]) else []


def everyday_answers(request: str) -> list[str]:
    """What the user most likely means when the request mentions something everyday, such as "any new emails?"."""
    browser = re.search(rf"\b(?:{sites.BROWSER})\b", request, re.IGNORECASE)
    kinds = dict.fromkeys(kind for word in re.findall(r"[\w-]+", request) if (kind := sites.everyday(word)) and sites.EVERYDAY[kind][1])
    return [f"open my {kind}" + (f" in {browser[0]}" if browser else "") for kind in kinds][:2]


def plain_answer(answer: str) -> str:
    """The suggestion as a person would read it, not as a command."""
    text = re.sub(r"^open ", "", answer, flags=re.IGNORECASE)
    text = re.sub(r"^search google for ", "Search for ", text, flags=re.IGNORECASE)
    text = re.sub(r"^search youtube for ", "Search YouTube for ", text, flags=re.IGNORECASE)
    return text[:1].upper() + text[1:] if text else answer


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
            if found and job is None and (name := _OPENING.fullmatch(answer)) and not apps.BLOCKED.search(answer) and not _SEVERAL.search(answer):
                job = actions.plan(f"search google for {name[1]}")  # a looked-up name may be opened after a yes; the address itself is never taken from the web text
        except actions.ActionError:
            continue
        if isinstance(job, actions.Plan) and (job.opens or not found) or isinstance(job, actions.Question) and job.kind and not found:
            good.append(answer)
    return good[:3]


def _in_paint(window: Window) -> bool:
    return window.process.casefold() == "mspaint.exe"


def _can_draw(window: Window) -> bool:
    """True when this window has a picture Caret can draw on. Paint is the usual one, not the only possible one."""
    try:
        return screen.canvas(window) is not None or _in_paint(window)
    except Exception:
        return _in_paint(window)


def app_name(window: Window) -> str:
    return app_names(window)[0]


def website(window: Window) -> str:
    """The website in a browser's title, if it's one Caret knows by name, such as "Gmail"."""
    if app_name(window).casefold() not in sites.BROWSERS:
        return ""
    return next((name for part in reversed(window.title.split(" - ")) if "." not in part and (name := sites.site(part)[0])), "")


def place(window: Window) -> str:
    return website(window) or app_name(window)


def how_to(window: Window, step: str) -> str:
    return f"how to {step} in {place(window)}"


def app_names(window: Window) -> list[str]:
    """Its Start menu name first, then its program's name. Many Store apps share one Windows program, so those go by their title."""
    ids, path = screen.app_ids(window)
    if window.process.casefold() == "applicationframehost.exe":
        return apps.names(ids, "", window.title.split(" - ")[-1])
    return apps.names(ids, path, window.process.removesuffix(".exe").removesuffix(".EXE").capitalize() or window.title)


def named(step: str, controls: list[Control]) -> int | None:
    """The control in "click X", when exactly one on screen is called X."""
    found = re.fullmatch(r"(?:click|press|choose|select|tap)(?: on)? (?:the )?(.+?)(?: (?:button|tab|link|menu|option))?", step.strip().rstrip("."), re.IGNORECASE)
    wanted = found[1].strip("\"“”'").casefold() if found else ""
    matches = [index for index, control in enumerate(controls) if wanted and control.name.casefold() == wanted]  # some controls have no name
    return matches[0] if len(matches) == 1 else None


def is_item(step: str) -> bool:
    """Something on the page rather than an app, such as "open the first video" or "play the one with the car"."""
    return bool(_ITEM.fullmatch(step) or _ITEM_THAT.fullmatch(step))


def counted(step: str, controls: list[Control]) -> int | None:
    """The control for "the second video". Counting is exact, so no model has to guess.

    On a web page the results are the links with a real title. Menus and channel names are shorter.
    """
    found = _ITEM.fullmatch(step)
    if not found or not found["place"]:
        return None
    page = next((control.rect for control in controls if control.kind == "Document"), None)
    if page:
        rows = [index for index, control in enumerate(controls) if control.kind == "Hyperlink" and len(control.name) >= 25 and not re.match(r"skip to|go to|sign in", control.name, re.IGNORECASE)
                and page[0] <= control.rect[0] and page[1] <= control.rect[1] < page[3]]
        # In a grid everything is equally wide, and there a short title counts as well.
        links = [index for index, control in enumerate(controls) if control.kind == "Hyperlink" and control.name and control.rect[2] - control.rect[0] >= 150 and control.rect[3] - control.rect[1] >= 60
                 and page[0] <= control.rect[0] and page[1] <= control.rect[1] < page[3]]

        def wide(index: int) -> int:
            return controls[index].rect[2] - controls[index].rect[0]

        rows = sorted({*rows, *(index for index in links if sum(abs(wide(index) - wide(other)) <= 4 for other in links) >= 3)})
    else:
        rows = [index for index, control in enumerate(controls) if control.kind in {"ListItem", "DataItem"}]
    titles: dict[str, int] = {}
    for index in rows:
        titles.setdefault(controls[index].name, index)  # a playing preview repeats its title
    rows, place = list(titles.values()), _PLACES[found["place"].casefold()]
    return rows[place] if len(rows) > max(place, 0) else None


def recipe(step: str) -> tuple[str, ...] | None:
    """Steps with a known way to do them, so no model has to choose."""
    text = step.strip().rstrip(".?!")
    if expression := arithmetic(text):
        return "sum", expression
    if found := re.fullmatch(r"(?:draw|sketch|doodle)(?: me)? (.+?)(?: (?:in|on|with|using) (?:ms |microsoft )?paint)?\W*", text, re.IGNORECASE):
        return "draw", found[1]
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
    if found := re.fullmatch(r"(?:please |now |can you |could you )?(?:scroll|page)(?: (down|up))?(?: (?:the |this )?(?:page|window|screen|list))?(?: .*)?", text, re.IGNORECASE):
        return "scroll", (found[1] or "down").casefold()
    if re.search(r"\bscroll", text, re.IGNORECASE) and not re.search(r"\b(?:click|play|open|type|press)\b", text, re.IGNORECASE):
        return "scroll", "up" if re.search(r"\bup\b", text, re.IGNORECASE) else "down"
    return None


def arithmetic(text: str) -> str | None:
    """"work out 45 times 12" as "45*12"."""
    text = re.sub(r"^(?:work out|calculate|compute|what(?:'s| is)|type|enter)\s+", "", text.casefold()).rstrip("?= ")
    for words, sign in ((r"times|multiplied by|x|×", "*"), (r"divided by|over|÷", "/"), (r"plus|add", "+"), (r"minus|less", "-")):
        text = re.sub(rf"(?<=[\d)])\s*(?:{words})\s*(?=[\d(])", sign, text)
    text = text.replace(" ", "").replace(",", "")
    return text if re.fullmatch(r"\d+(?:\.\d+)?(?:[-+*/]\d+(?:\.\d+)?)+", text) else None
