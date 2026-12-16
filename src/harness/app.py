"""Desktop shell. Settings, dictation, and chat stay in this window."""

from __future__ import annotations

import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from harness.agent import probe_model
from harness.chat import ChatEvent, ChatSession
from harness.config import DEFAULT_MODELS, PROVIDERS
from harness.execute import WindowsDesktop
from harness.observe import Target, foreground_window, list_windows, other_window_lines
from harness.providers import build_provider
from harness.routing import choose_window
from harness.settings import Preferences, has_credentials, load_preferences, runtime_settings, save_preferences, write_stored_key
from harness.voice import listen_once

BG = "#f4f1ea"
INK = "#1c1915"
MUTED = "#6f685f"
LINE = "#e4ddd2"
ACCENT = "#0f6e56"
ACCENT_DARK = "#0c5946"
USER = "#e5f3ee"
RING = "#e85d04"
CARD = "#fffdf9"


class Highlighter:
    def __init__(self, root: tk.Tk):
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.configure(bg="magenta")
        try:
            self.top.attributes("-transparentcolor", "magenta")
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.top, bg="magenta", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.top.withdraw()
        self._hide_job = None

    def flash(self, rect: tuple[int, int, int, int] | None) -> None:
        if not rect or rect[2] <= rect[0] or rect[3] <= rect[1]:
            return
        left, top, right, bottom = rect
        pad = 8
        width = max(right - left + pad * 2, 24)
        height = max(bottom - top + pad * 2, 24)
        self.top.geometry(f"{width}x{height}+{left - pad}+{top - pad}")
        self.canvas.configure(width=width, height=height)
        self.canvas.delete("all")
        self.canvas.create_oval(4, 4, width - 4, height - 4, outline=RING, width=4)
        self.top.deiconify()
        self.top.lift()
        if self._hide_job is not None:
            self.top.after_cancel(self._hide_job)
        self._hide_job = self.top.after(1400, self.top.withdraw)


class ChatApp:
    def __init__(self, root: tk.Tk, start_poll: bool = True):
        self.root = root
        self.session = ChatSession()
        self.prefs = load_preferences()
        self.cancel: threading.Event | None = None
        self.busy = False
        self.listening = False
        self.followed: tuple[int, str] | None = None
        self.pinned: tuple[int, str] | None = None
        self.windows: list = []
        self._last_escape = 0.0
        self._build()
        self._show_setup(not has_credentials())
        if start_poll:
            self.root.after(400, self._poll)

    def _build(self) -> None:
        root = self.root
        root.title("CU")
        root.configure(bg=BG)
        root.minsize(420, 560)
        screen_w = root.winfo_screenwidth()
        root.geometry(f"440x680+{max(screen_w - 480, 20)}+36")
        root.protocol("WM_DELETE_WINDOW", root.destroy)

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=16, pady=(14, 6))
        tk.Label(header, text="CU", bg=BG, fg=INK, font=("Segoe UI", 18, "bold")).pack(side="left")
        tk.Label(header, text="drives the app you name", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(8, 0), pady=(6, 0)
        )
        self.settings_button = tk.Button(
            header, text="Settings", command=self._open_settings, relief="flat", bg=BG, fg=ACCENT, font=("Segoe UI", 9)
        )
        self.settings_button.pack(side="right")

        self.body = tk.Frame(root, bg=BG)
        self.body.pack(fill="both", expand=True)
        self._build_setup()
        self._build_chat()
        self._apply_ontop()

    def _build_setup(self) -> None:
        self.setup = tk.Frame(self.body, bg=BG)
        card = tk.Frame(self.setup, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=16, pady=8)
        tk.Label(card, text="Connect a model", bg=CARD, fg=INK, font=("Segoe UI", 14, "bold")).pack(
            anchor="w", padx=16, pady=(16, 4)
        )
        tk.Label(
            card,
            text="The key stays in your Windows profile. It is not saved in the repository.",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=360,
            justify="left",
        ).pack(anchor="w", padx=16, pady=(0, 12))
        self.provider_var = tk.StringVar(value=self.prefs.provider)
        self.model_var = tk.StringVar(value=self.prefs.model)
        self.base_var = tk.StringVar(value=self.prefs.base_url)
        self.key_var = tk.StringVar()
        self._field(card, "Provider", self._provider_box(card))
        self._field(card, "Model", self._entry(card, self.model_var))
        self._field(card, "API key", self._entry(card, self.key_var, secret=True))
        self._field(card, "Server URL", self._entry(card, self.base_var))
        actions = tk.Frame(card, bg=CARD)
        actions.pack(fill="x", padx=16, pady=16)
        tk.Button(actions, text="Check", command=self._check_connection, relief="flat", bg=LINE, fg=INK, padx=12).pack(
            side="left"
        )
        tk.Button(
            actions, text="Save", command=self._save_settings, relief="flat", bg=ACCENT, fg="white", padx=14
        ).pack(side="left", padx=(8, 0))
        self.setup_status = tk.Label(card, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 9), wraplength=360, justify="left")
        self.setup_status.pack(anchor="w", padx=16, pady=(0, 16))

    def _build_chat(self) -> None:
        self.chat = tk.Frame(self.body, bg=BG)
        target_row = tk.Frame(self.chat, bg=BG)
        target_row.pack(fill="x", padx=16, pady=(0, 6))
        tk.Label(target_row, text="Window", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.target = ttk.Combobox(target_row, state="readonly")
        self.target.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.target.bind("<<ComboboxSelected>>", self._pin_selected)
        self._set_targets(["App in front"])

        options = tk.Frame(self.chat, bg=BG)
        options.pack(fill="x", padx=16)
        self.do_it = tk.BooleanVar(value=self.prefs.act)
        self.ontop = tk.BooleanVar(value=self.prefs.on_top)
        tk.Checkbutton(
            options, text="Do it", variable=self.do_it, command=self._save_toggles, bg=BG, fg=INK, selectcolor=BG
        ).pack(side="left")
        tk.Checkbutton(
            options, text="On top", variable=self.ontop, command=self._save_toggles, bg=BG, fg=INK, selectcolor=BG
        ).pack(side="left", padx=(12, 0))

        self.transcript = tk.Text(
            self.chat, wrap="word", bg=CARD, fg=INK, font=("Segoe UI", 10), relief="flat", padx=12, pady=10, state="disabled"
        )
        self.transcript.pack(fill="both", expand=True, padx=16, pady=8)
        self.transcript.tag_configure("user", background=USER, spacing1=8, spacing3=6, lmargin1=8, lmargin2=8)
        self.transcript.tag_configure("cu", spacing1=8, spacing3=2)
        self.transcript.tag_configure("meta", foreground=MUTED, font=("Segoe UI", 9))
        self._write("cu", "Name the app and the change. I'll find the window, ring the control, and do it.")
        self._write("meta", "Mic listens in this window. Stop, or Escape twice, cancels it.")

        composer = tk.Frame(self.chat, bg=BG)
        composer.pack(fill="x", padx=16, pady=(0, 6))
        self.entry = tk.Entry(composer, font=("Segoe UI", 11), relief="flat", bg=CARD)
        self.entry.pack(side="left", fill="x", expand=True, ipady=7)
        self.entry.bind("<Return>", lambda _event: self.send())
        self.entry.bind("<Escape>", self._escape)
        self.root.bind("<Escape>", self._escape)
        self._button(composer, "Send", self.send, ACCENT, "white")
        self.speak_button = tk.Button(
            composer,
            text="Mic",
            command=self.speak,
            relief="flat",
            bg=ACCENT_DARK,
            fg="white",
            padx=10,
            font=("Segoe UI", 9),
        )
        self.speak_button.pack(side="left", padx=(8, 0))
        self._button(composer, "Stop", self.stop, LINE, INK)

        self.status = tk.Label(self.chat, text="Ready", anchor="w", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.status.pack(fill="x", padx=16, pady=(0, 12))

    def _provider_box(self, parent: tk.Widget) -> ttk.Combobox:
        box = ttk.Combobox(parent, textvariable=self.provider_var, values=PROVIDERS, state="readonly")
        box.bind("<<ComboboxSelected>>", self._provider_changed)
        return box

    def _provider_changed(self, _event=None) -> None:
        provider = self.provider_var.get()
        current = self.model_var.get().strip()
        if not current or current in DEFAULT_MODELS.values():
            self.model_var.set(DEFAULT_MODELS.get(provider, ""))

    def _entry(self, parent: tk.Widget, variable: tk.StringVar, secret: bool = False) -> tk.Entry:
        return tk.Entry(parent, textvariable=variable, show="•" if secret else "", relief="flat", bg="#f7f4ee")

    def _field(self, parent: tk.Frame, label: str, widget: tk.Widget) -> None:
        tk.Label(parent, text=label, bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=16)
        widget.pack(fill="x", padx=16, pady=(2, 8), ipady=4)

    def _button(self, parent: tk.Frame, text: str, command, bg: str, fg: str) -> None:
        tk.Button(parent, text=text, command=command, relief="flat", bg=bg, fg=fg, padx=10, font=("Segoe UI", 9)).pack(
            side="left", padx=(8, 0)
        )

    def _show_setup(self, show: bool) -> None:
        self.chat.pack_forget()
        self.setup.pack_forget()
        if show:
            self.setup.pack(fill="both", expand=True)
        else:
            self.chat.pack(fill="both", expand=True)
            self.entry.focus_set()

    def _open_settings(self) -> None:
        self.prefs = load_preferences()
        self.provider_var.set(self.prefs.provider)
        self.model_var.set(self.prefs.model)
        self.base_var.set(self.prefs.base_url)
        self.key_var.set("")
        self.setup_status.configure(text="Leave the key blank to keep the saved one.")
        self._show_setup(True)

    def _collect_prefs(self) -> Preferences:
        provider = self.provider_var.get().strip().casefold() or "gemini"
        model = self.model_var.get().strip() or DEFAULT_MODELS.get(provider, "")
        return Preferences(
            provider=provider,
            model=model,
            base_url=self.base_var.get().strip(),
            act=bool(self.do_it.get()) if hasattr(self, "do_it") else self.prefs.act,
            on_top=bool(self.ontop.get()) if hasattr(self, "ontop") else self.prefs.on_top,
            onboarding_completed=True,
        )

    def _save_settings(self) -> None:
        prefs = self._collect_prefs()
        key = self.key_var.get().strip()
        if key:
            write_stored_key(key)
        elif not has_credentials():
            self.setup_status.configure(text="Add an API key first.")
            return
        save_preferences(prefs)
        self.prefs = prefs
        self.do_it.set(prefs.act)
        self.ontop.set(prefs.on_top)
        self._apply_ontop()
        self._show_setup(False)
        self._set_status(f"Saved {prefs.provider}")

    def _check_connection(self) -> None:
        prefs = self._collect_prefs()
        key = self.key_var.get().strip()
        if key:
            write_stored_key(key)
        save_preferences(prefs)
        self.setup_status.configure(text="Checking the model...")

        def work() -> None:
            try:
                settings = runtime_settings()
                elapsed = probe_model(build_provider(settings))
                text = f"Connected to {settings.model} in {elapsed:.1f}s."
            except Exception as exc:
                text = str(exc)
            self.root.after(0, lambda message=text: self.setup_status.configure(text=message))

        threading.Thread(target=work, daemon=True).start()

    def _save_toggles(self) -> None:
        self.prefs.act = bool(self.do_it.get())
        self.prefs.on_top = bool(self.ontop.get())
        save_preferences(self.prefs)
        self._apply_ontop()

    def _apply_ontop(self) -> None:
        self.root.attributes("-topmost", bool(self.prefs.on_top if not hasattr(self, "ontop") else self.ontop.get()))

    def _set_targets(self, labels: list[str]) -> None:
        current = self.target.get()
        self.target["values"] = labels
        if current in labels:
            self.target.set(current)
        elif labels:
            self.target.set(labels[0])

    def _pin_selected(self, _event=None) -> None:
        label = self.target.get()
        if label == "App in front":
            self.pinned = None
            return
        for info in self.windows:
            if _label(info) == label:
                self.pinned = (info.pid, info.title)
                return

    def _poll(self) -> None:
        try:
            self._refresh_windows()
        except Exception:
            pass
        self.root.after(1200, self._poll)

    def _refresh_windows(self) -> None:
        me = os.getpid()
        found = [info for info in list_windows() if info.pid != me]
        self.windows = found
        self._set_targets(["App in front"] + [_label(info) for info in found])
        if self.pinned is None and not self.busy:
            try:
                front = foreground_window()
            except Exception:
                front = None
            if front is not None and front.pid != me:
                self.followed = (front.pid, front.title)
                if not self.listening:
                    self._set_status(f"Following {front.title}")

    def send(self) -> None:
        text = self.entry.get().strip()
        if not text or self.busy:
            return
        target, note = self._target_for(text)
        if target is None:
            self._write("meta", "Click the app you want, or name it in the message.")
            return
        self.entry.delete(0, "end")
        self._write("user", text)
        if note:
            self._write("meta", note)
        self.busy = True
        self.cancel = threading.Event()
        self._set_status("Working")
        threading.Thread(
            target=self._run_turn,
            args=(text, target, bool(self.do_it.get())),
            daemon=True,
        ).start()

    def speak(self) -> None:
        if self.busy:
            return
        self.busy = True
        self.listening = True
        self.cancel = threading.Event()
        self.speak_button.configure(text="Listening")
        self.entry.delete(0, "end")
        self.entry.insert(0, "Listening in this window…")
        self.entry.configure(state="disabled")
        threading.Thread(target=self._listen, daemon=True).start()

    def stop(self) -> None:
        if self.cancel is not None:
            self.cancel.set()
        self._set_status("Stopping")

    def _escape(self, _event=None) -> None:
        now = time.monotonic()
        if now - self._last_escape < 1.2:
            self.stop()
        self._last_escape = now

    def _listen(self) -> None:
        try:
            heard = listen_once(cancel=self.cancel)
        except Exception as exc:
            message = str(exc)
            self.root.after(0, lambda note=message: self._listen_failed(note))
            return
        self.root.after(0, lambda text=heard: self._submit_heard(text))

    def _listen_failed(self, message: str) -> None:
        self._reset_mic()
        self._set_status(message)

    def _submit_heard(self, heard: str) -> None:
        self._reset_mic()
        self.entry.insert(0, heard)
        self.send()

    def _reset_mic(self) -> None:
        self.listening = False
        self.busy = False
        self.speak_button.configure(text="Mic")
        self.entry.configure(state="normal")
        self.entry.delete(0, "end")

    def _run_turn(self, text: str, target: Target, execute: bool) -> None:
        try:
            settings = runtime_settings()
            provider = build_provider(settings)
            desktop = WindowsDesktop(target)

            def others() -> list[str]:
                return other_window_lines(desktop.target.pid)

            def on_event(event: ChatEvent) -> None:
                self.root.after(0, lambda item=event: self._show(item))

            self.session.send(
                text,
                desktop,
                provider,
                execute=execute,
                on_event=on_event,
                others_provider=others,
                cancel=self.cancel,
            )
        except Exception as exc:
            message = str(exc)
            self.root.after(0, lambda note=message: self._write("meta", note))
        finally:
            self.root.after(0, self._idle)

    def _target_for(self, text: str) -> tuple[Target | None, str]:
        if self.pinned is not None:
            pid, title = self.pinned
            return Target(pid=pid, title=title), ""
        match = choose_window(text, self.windows or _safe_windows(), skip_pid=os.getpid())
        if match is not None:
            return Target(pid=match.pid, title=match.title), f"Using {match.title}"
        if self.followed is None:
            self._refresh_windows()
        if self.followed is None:
            return None, ""
        pid, title = self.followed
        return Target(pid=pid, title=title), ""

    def _show(self, event: ChatEvent) -> None:
        if event.kind == "say":
            self._write("cu", event.text)
        elif event.kind == "action":
            self._write("meta", event.text)
        elif event.kind == "highlight":
            self.highlighter.flash(event.rect)
        elif event.kind == "error":
            self._write("meta", event.text)
        elif event.kind == "status" and event.text and not self.listening:
            self._set_status(event.text)
        elif event.kind == "done":
            self._set_status(event.text or "Ready")

    def _idle(self) -> None:
        self.busy = False
        self.listening = False
        if self.status.cget("text") in {"Working", "Stopping", "Reading the window"}:
            self._set_status("Ready")

    def _set_status(self, text: str) -> None:
        self.status.configure(text=text)

    def _write(self, tag: str, text: str) -> None:
        self.transcript.configure(state="normal")
        prefix = "You\n" if tag == "user" else ""
        self.transcript.insert("end", prefix + text + "\n\n", tag)
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    @property
    def highlighter(self) -> Highlighter:
        if not hasattr(self, "_highlighter"):
            self._highlighter = Highlighter(self.root)
        return self._highlighter


def _label(info) -> str:
    title = info.title if len(info.title) <= 48 else info.title[:45] + "..."
    process = info.process or "app"
    return f"{title}  ·  {process}"


def _safe_windows():
    try:
        return [info for info in list_windows() if info.pid != os.getpid()]
    except Exception:
        return []


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--check" in args:
        windows = list_windows()
        print(f"windows={len(windows)}")
        return 0 if windows else 1
    smoke = "--smoke" in args or os.environ.get("CU_SMOKE") == "1"
    root = tk.Tk()
    ChatApp(root, start_poll=not smoke)
    if smoke:
        root.update()
        root.destroy()
        return 0
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
