"""Chat window for driving other Windows apps."""

from __future__ import annotations

import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from harness.chat import ChatEvent, ChatSession
from harness.config import load_settings
from harness.execute import WindowsDesktop
from harness.observe import Target, foreground_window, list_windows, other_window_lines
from harness.providers import build_provider
from harness.voice import listen_once

BG = "#f6f3ec"
INK = "#1d1a16"
MUTED = "#6d675e"
ACCENT = "#0f6e56"
USER = "#e7f2ee"
RING = "#e85d04"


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
        self.cancel: threading.Event | None = None
        self.busy = False
        self.followed: tuple[int, str] | None = None
        self.pinned: tuple[int, str] | None = None
        self.windows: list[tuple[int, str]] = []
        self._last_escape = 0.0
        self._build()
        if start_poll:
            self.root.after(400, self._poll)

    def _build(self) -> None:
        root = self.root
        root.title("CU")
        root.configure(bg=BG)
        root.minsize(380, 520)
        screen_w = root.winfo_screenwidth()
        root.geometry(f"420x640+{max(screen_w - 460, 20)}+40")
        root.protocol("WM_DELETE_WINDOW", root.destroy)

        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(bar, text="CU", bg=BG, fg=INK, font=("Segoe UI", 14, "bold")).pack(side="left")
        self.ontop = tk.BooleanVar(value=True)
        self.do_it = tk.BooleanVar(value=True)
        self.see_desktop = tk.BooleanVar(value=True)
        tk.Checkbutton(
            bar, text="On top", variable=self.ontop, command=self._apply_ontop, bg=BG, fg=INK, selectcolor=BG
        ).pack(side="right")
        self._apply_ontop()

        target_row = tk.Frame(root, bg=BG)
        target_row.pack(fill="x", padx=12, pady=4)
        tk.Label(target_row, text="Window", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.target = ttk.Combobox(target_row, state="readonly")
        self.target.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.target.bind("<<ComboboxSelected>>", self._pin_selected)
        self._set_targets(["App in front"])

        options = tk.Frame(root, bg=BG)
        options.pack(fill="x", padx=12)
        tk.Checkbutton(options, text="Do it", variable=self.do_it, bg=BG, fg=INK, selectcolor=BG).pack(side="left")
        tk.Checkbutton(
            options,
            text="See other window titles",
            variable=self.see_desktop,
            bg=BG,
            fg=INK,
            selectcolor=BG,
        ).pack(side="left", padx=(12, 0))

        self.transcript = tk.Text(
            root,
            wrap="word",
            bg="white",
            fg=INK,
            font=("Segoe UI", 10),
            relief="flat",
            padx=10,
            pady=10,
            state="disabled",
        )
        self.transcript.pack(fill="both", expand=True, padx=12, pady=8)
        self.transcript.tag_configure("user", background=USER, spacing1=6, spacing3=6, lmargin1=8, lmargin2=8)
        self.transcript.tag_configure("cu", spacing1=6, spacing3=2)
        self.transcript.tag_configure("meta", foreground=MUTED, font=("Segoe UI", 9))
        self._write("cu", "Tell me what to do in another app. I'll ring the control, then act if Do it is on.")
        self._write("meta", "Stop cancels the next step. Press Escape twice to stop.")

        composer = tk.Frame(root, bg=BG)
        composer.pack(fill="x", padx=12, pady=(0, 8))
        self.entry = tk.Entry(composer, font=("Segoe UI", 11), relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.entry.bind("<Return>", lambda _event: self.send())
        self.entry.bind("<Escape>", self._escape)
        root.bind("<Escape>", self._escape)
        for label, command in (("Send", self.send), ("Speak", self.speak), ("Stop", self.stop)):
            tk.Button(composer, text=label, command=command, relief="flat", bg=ACCENT, fg="white", padx=8).pack(
                side="left", padx=(6, 0)
            )

        self.status = tk.Label(root, text="Ready", anchor="w", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.status.pack(fill="x", padx=12, pady=(0, 10))

    def _apply_ontop(self) -> None:
        self.root.attributes("-topmost", bool(self.ontop.get()))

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
        for pid, title in self.windows:
            if _label(pid, title) == label:
                self.pinned = (pid, title)
                return

    def _poll(self) -> None:
        try:
            self._refresh_windows()
        except Exception:
            pass
        self.root.after(1200, self._poll)

    def _refresh_windows(self) -> None:
        found = []
        labels = ["App in front"]
        me = os.getpid()
        for info in list_windows():
            if info.pid == me:
                continue
            found.append((info.pid, info.title))
            labels.append(_label(info.pid, info.title))
        self.windows = found
        self._set_targets(labels)
        if self.pinned is None:
            try:
                front = foreground_window()
            except Exception:
                front = None
            if front is not None and front.pid != me:
                self.followed = (front.pid, front.title)
                self.status.configure(text=f"Following {front.title}")

    def send(self) -> None:
        text = self.entry.get().strip()
        if not text or self.busy:
            return
        target = self._target()
        if target is None:
            self._write("meta", "Click the app you want first, or pick a window.")
            return
        self.entry.delete(0, "end")
        self._write("user", text)
        self.busy = True
        self.cancel = threading.Event()
        self.status.configure(text="Working")
        threading.Thread(
            target=self._run_turn,
            args=(text, target, bool(self.do_it.get()), bool(self.see_desktop.get())),
            daemon=True,
        ).start()

    def speak(self) -> None:
        if self.busy:
            return
        self.status.configure(text="Listening")
        threading.Thread(target=self._listen, daemon=True).start()

    def stop(self) -> None:
        if self.cancel is not None:
            self.cancel.set()
        self.status.configure(text="Stopping")

    def _escape(self, _event=None) -> None:
        now = time.monotonic()
        if now - self._last_escape < 1.2:
            self.stop()
        self._last_escape = now

    def _listen(self) -> None:
        try:
            heard = listen_once()
        except Exception as exc:
            message = str(exc)
            self.root.after(0, lambda: self.status.configure(text=message))
            return
        self.root.after(0, lambda: self._submit_heard(heard))

    def _submit_heard(self, heard: str) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, heard)
        self.send()

    def _run_turn(self, text: str, target: Target, execute: bool, see_desktop: bool) -> None:
        try:
            settings = load_settings()
            provider = build_provider(settings)
            desktop = WindowsDesktop(target)

            def others() -> list[str]:
                if not see_desktop:
                    return []
                return other_window_lines(desktop.target.pid)

            def on_event(event: ChatEvent) -> None:
                self.root.after(0, lambda: self._show(event))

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
            self.root.after(0, lambda: self._write("meta", message))
        finally:
            self.root.after(0, self._idle)

    def _target(self) -> Target | None:
        if self.pinned is not None:
            pid, title = self.pinned
            return Target(pid=pid, title=title)
        if self.followed is None:
            self._refresh_windows()
        if self.followed is None:
            return None
        pid, title = self.followed
        return Target(pid=pid, title=title)

    def _show(self, event: ChatEvent) -> None:
        if event.kind == "say":
            self._write("cu", event.text)
        elif event.kind == "action":
            self._write("meta", event.text)
        elif event.kind == "highlight":
            self.highlighter.flash(event.rect)
        elif event.kind == "error":
            self._write("meta", event.text)
        elif event.kind == "status" and event.text:
            self.status.configure(text=event.text)
        elif event.kind == "done":
            self.status.configure(text=event.text or "Ready")

    def _idle(self) -> None:
        self.busy = False
        if self.status.cget("text") in {"Working", "Stopping", "Reading the window"}:
            self.status.configure(text="Ready")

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


def _label(pid: int, title: str) -> str:
    shown = title if len(title) <= 60 else title[:57] + "..."
    return f"{shown}  ({pid})"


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
