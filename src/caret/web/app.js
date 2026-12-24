// Holds the screen state, draws the right surface, and talks to Caret through `api`.
// The API is Python in the real app and sample.js in the design preview.
"use strict";

const App = {
  state: null,
  api: null,

  start(api, initial, view) {
    this.api = api;
    this.view = view;
    this.state = { page: "home", search: "", filter: "all", step: 0, setupStep: 0, expanded: false, ...initial };
    this.applyTheme();
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => this.applyTheme());
    setInterval(() => this.tick(), 1000);
    this.render();
  },

  set(changes) {
    Object.assign(this.state, changes);
    this.render();
  },

  setting(key, value) {
    this.state.settings[key] = value;
    this.api.saveSetting(key, value);
    if (key === "theme") this.applyTheme();
  },

  go(page) {
    this.set({ page, search: "", step: 0 });
    const content = document.querySelector(".content");
    if (content) content.scrollTop = 0;
  },

  applyTheme() {
    const wanted = this.state.settings.theme;
    const dark = wanted === "dark" || (wanted === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  },

  // Redraw everything, then put the keyboard focus back where it was.
  render() {
    const views = { bar: commandBar, pill: runningPill, main: mainWindow, setup: setupWindow };
    const focused = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.key : null;
    const scroll = document.querySelector(".content")?.scrollTop || 0;
    document.body.className = `view-${this.view}`;
    document.getElementById("root").replaceChildren(views[this.view](this));
    const content = document.querySelector(".content");
    if (content) content.scrollTop = scroll;
    if (focused) document.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
    this.resized();
  },

  tick() {
    const { current } = this.state;
    if (!current || !["working", "approval"].includes(current.status)) return;
    current.seconds += 1;
    const clock = document.querySelector("[data-clock]");
    if (clock) clock.textContent = elapsed(current.seconds);
  },

  // Floating windows are only as tall as what they show.
  resized() {
    if (this.view !== "bar" && this.view !== "pill") return;
    requestAnimationFrame(() => {
      const surface = document.querySelector(".surface");
      if (surface) this.api.resize(Math.ceil(surface.getBoundingClientRect().height));
    });
  },
};
