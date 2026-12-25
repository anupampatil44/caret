// Holds the screen state and draws the right surface. app.py sends changes through App.set.
"use strict";

const App = {
  state: null,
  api: null,
  float: location.hash === "#float",

  async start() {
    this.api = window.pywebview.api;
    this.state = { page: "home", search: "", filter: "all", step: 0, expanded: false, reads: null, stopping: false, chosen: false, draft: null, draftFrom: "", noteError: "", job: null, jobError: "", checked: null, found: {}, recording: null, keyNote: null, confirmSuper: false, confirmDelete: false, note: "", listening: "", heard: "", heardError: "", speech: false, speeches: [], canUndo: false, followUp: "", ...await this.api.state() };
    this.applyTheme();
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => this.applyTheme());
    setInterval(() => this.tick(), 1000);
    if (this.float) {
      window.addEventListener("focus", () => document.documentElement.classList.add("has-keys"));
      window.addEventListener("blur", () => {
        document.documentElement.classList.remove("has-keys");
        if (!this.state.current && !this.state.listening) this.api.hide_bar();  // clicking another app closes the bar, as in the Start menu
      });
      // A question just took the keyboard while the user was starting to type somewhere else.
      window.addEventListener("keydown", (event) => {
        if (!(this.state.current?.ask?.guard > Date.now() / 1000)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        this.api.give_keys_back();
      }, true);
    } else {
      window.addEventListener("focus", () => { if (this.view() === "setup" || this.state.page === "settings") this.api.notes(); });
    }
    this.render();
  },

  set(changes) {
    if (!this.state) return;
    if ("current" in changes) changes.stopping = false;
    const before = this.state.page, downloading = this.state.job;
    Object.assign(this.state, changes);
    // Progress comes four times a second. A full redraw would close an open list and lose a click that is half way.
    if (downloading && changes.job && Object.keys(changes).length === 1) return document.querySelector(".job")?.replaceWith(jobNotice(this));
    if (changes.settings) this.applyTheme();
    if (this.state.page !== before) return this.go(this.state.page);
    this.render();
  },

  setting(key, value) {
    this.state.settings[key] = value;
    this.api.save_setting(key, value);
    if (key === "theme") this.applyTheme();
  },

  go(page) {
    Object.assign(this.state, { page, search: "", step: 0, reads: null, note: "", recording: null, keyNote: null, confirmSuper: false, confirmDelete: false });
    this.render();
    const content = document.querySelector(".content");
    if (content) content.scrollTop = 0;
    const run = page.split("/")[1];
    if (run) this.api.reads(run).then((reads) => this.set({ reads }));
  },

  applyTheme() {
    const wanted = this.state.settings.theme;
    const dark = wanted === "dark" || (wanted === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    if (!this.float) this.api.title_bar(dark);
  },

  view() {
    if (this.float) return this.state.current ? "pill" : "bar";
    return this.state.installed && this.state.settings.ready ? "main" : "setup";
  },

  // Redraw everything, then put the keyboard focus and any typed text back where they were.
  render() {
    const view = this.view();
    if (view === "bar" && document.querySelector(".bar") && !this.state.fresh && !this.state.listening && !this.state.heard && !this.state.heardError && !this.state.followUp && !this.state.canUndo && !document.querySelector("[data-key=bar-stop]")) return;
    this.state.fresh = false;
    const active = document.activeElement;
    const focused = active && active.dataset ? active.dataset.key : null;
    const typed = focused && active.matches("input[type=text], input[type=search], input[type=password], textarea") ? active.value : null;
    const live = this.state.listening && this.state.heard && !this.state.voiceTyped ? this.state.heard : typed;
    const cursor = typed !== null && [active.selectionStart, active.selectionEnd, active.scrollTop];
    const scroll = document.querySelector(".content")?.scrollTop || 0;
    document.body.className = `view-${view}`;
    document.getElementById("root").replaceChildren({ bar: commandBar, pill: runningPill, main: mainWindow, setup: setupWindow }[view](this));
    const content = document.querySelector(".content");
    if (content) content.scrollTop = scroll;
    const again = focused && document.querySelector(`[data-key="${CSS.escape(focused)}"]`);
    if (again) {
      if (live !== null && again.value !== live && !again.matches("textarea")) again.value = live;
      again.focus();
      if (cursor) { again.setSelectionRange(cursor[0], cursor[1]); again.scrollTop = cursor[2]; }
    }
    this.resized();
  },

  focusBar() {
    this.state.fresh = true;
    this.render();
  },

  // Tells app.py that a frame was really drawn. The first callback runs before a frame, the second after it.
  drawn() {
    this.resized();
    requestAnimationFrame(() => requestAnimationFrame(() => this.api.drawn()));
  },

  tick() {
    const { current } = this.state;
    const clock = document.querySelector("[data-clock]");
    if (clock && current && current.status !== "done") clock.textContent = elapsed(Date.now() / 1000 - current.started);
  },

  // The floating window is only as tall as what it shows.
  resized() {
    if (!this.float) return;
    requestAnimationFrame(() => {
      const surface = document.querySelector(".surface");
      if (surface) this.api.resize(Math.ceil(surface.getBoundingClientRect().height));
    });
  },
};

window.addEventListener("pywebviewready", () => App.start());
