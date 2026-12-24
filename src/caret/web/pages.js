// The main window: Home, Activity, Permissions, Models, Settings, and first run.
"use strict";

const PAGES = [
  ["home", "Home", "home"],
  ["activity", "Activity", "activity"],
  ["permissions", "Permissions", "shield"],
  ["models", "Models", "chip"],
  ["settings", "Settings", "settings"],
];

function mainWindow(app) {
  const { state } = app;
  const [page, runId] = state.page.split("/");
  const pages = { home: homePage, activity: runId ? runPage : activityPage, permissions: permissionsPage, models: modelsPage, settings: settingsPage };
  return h("div", { class: "shell" },
    h("nav", { class: "sidebar", "aria-label": "Main" },
      h("div", { class: "brand" }, logo(26), h("span", null, "Caret")),
      PAGES.map(([key, label, iconName]) => h("button", {
        type: "button", class: `nav-item${key === page ? " is-current" : ""}`, "aria-current": key === page ? "page" : null, "data-key": `nav-${key}`,
        onclick: () => app.go(key),
      }, icon(iconName), h("span", null, label))),
      h("div", { class: "sidebar-foot" }, modeBadge(state.mode),
        h("span", null, state.mode === "private" ? "The AI runs on this PC" : "Text goes to Google"))),
    h("main", { class: "content", tabindex: "-1" }, pages[page](app, runId)));
}

function pageHead(title, detail, action) {
  return h("header", { class: "page-head" }, h("div", null, h("h1", null, title), detail && h("p", null, detail)), action);
}

function loadError(app, what) {
  return notice("error", "alert", `Couldn't load ${what}`, "Your data is still on this PC. Try again, or restart Caret if this keeps happening.",
    button("Try again", { onClick: () => app.api.reload() }));
}

function homePage(app) {
  const { state } = app;
  const kept = state.runs.filter((run) => run.mode === "private").length;
  const done = state.runs.filter((run) => run.status === "done").length;
  const start = h("button", { type: "button", class: "start", onclick: () => app.api.showBar(), "data-key": "start" },
    icon("search"), h("span", null, "What should Caret do?"), h("kbd", null, "Ctrl"), h("kbd", null, "Alt"), h("kbd", null, "Space"));

  let recent;
  if (state.loading) recent = skeleton(4);
  else if (state.error) recent = loadError(app, "recent tasks");
  else if (!state.runs.length) recent = h("div", { class: "panel" }, emptyState("activity", "No tasks yet", "Try something small first, such as opening Notepad and writing a note.",
    button("Try a sample task", { kind: "primary", onClick: () => app.api.run(state.suggestions[0]) })));
  else recent = h("div", { class: "panel" }, state.runs.slice(0, 4).map((run) => runRow(app, run)));

  return [
    pageHead("Home"),
    state.offline && notice("warn", "offline", "You're offline", state.mode === "private" ? "Private mode works as usual." : "Gemini tasks will wait. Private mode still works."),
    start,
    state.runs.length > 0 && !state.loading && !state.error && h("dl", { class: "figures" },
      figure("Finished", `${done} of ${state.runs.length}`), figure("Ran privately", `${kept} of ${state.runs.length}`), figure("Spent on Gemini", state.spent)),
    h("section", { class: "group" }, h("div", { class: "group-head" }, h("h2", null, "Recent"),
      state.runs.length > 0 && h("button", { type: "button", class: "link", onclick: () => app.go("activity") }, "See all")), recent),
  ];
}

function figure(label, value) {
  return h("div", { class: "figure" }, h("dt", null, label), h("dd", null, value));
}

function runRow(app, run) {
  return h("button", { type: "button", class: "run-row", onclick: () => app.go(`activity/${run.id}`), "data-key": `run-${run.id}` },
    h("div", { class: "run-main" }, h("span", { class: "run-task" }, run.task), h("span", { class: "run-sub" }, `${run.apps.join(", ")} · ${run.when}`)),
    modeBadge(run.mode), h("span", { class: "run-num" }, run.duration), h("span", { class: "run-num" }, run.cost), statusTag(run.status), icon("chevronRight", 16));
}

function activityPage(app) {
  const { state } = app;
  const results = h("div");
  function draw() {
    const query = state.search.toLowerCase();
    const shown = state.runs.filter((run) => (state.filter === "all" || run.status === state.filter) && `${run.task} ${run.apps.join(" ")}`.toLowerCase().includes(query));
    if (state.loading) results.replaceChildren(skeleton(6));
    else if (state.error) results.replaceChildren(loadError(app, "your activity"));
    else if (!state.runs.length) results.replaceChildren(h("div", { class: "panel" }, emptyState("activity", "Nothing here yet", "Every task you run is listed here with its steps and exactly what was sent.")));
    else if (!shown.length) results.replaceChildren(h("div", { class: "panel" }, emptyState("search", "No matching tasks", "Try a different word or status.",
      button("Clear filters", { onClick: () => app.set({ search: "", filter: "all" }) }))));
    else results.replaceChildren(h("div", { class: "panel" }, shown.map((run) => runRow(app, run))));
  }
  draw();
  return [
    pageHead("Activity", "Everything Caret has done, kept on this PC.", button("Export log", { iconName: "export", onClick: () => app.api.exportLog(), disabled: !state.runs.length })),
    h("div", { class: "toolbar" },
      searchBox("Search tasks and apps", state.search, (value) => { state.search = value; draw(); }),
      segmented("filter", "Status", [["all", "All"], ["done", "Done"], ["stopped", "Stopped"], ["failed", "Failed"]], state.filter, (value) => app.set({ filter: value }))),
    results,
  ];
}

function searchBox(label, value, onInput) {
  return h("label", { class: "search" }, icon("search", 16),
    h("input", { type: "search", placeholder: label, "aria-label": label, value, "data-key": "search", oninput: (event) => onInput(event.target.value) }));
}

function runPage(app, runId) {
  const { state } = app;
  const run = state.runs.find((item) => item.id === runId);
  const back = h("button", { type: "button", class: "link back", onclick: () => app.go("activity") }, icon("back", 16), "Activity");
  if (!run) return [back, h("div", { class: "panel" }, emptyState("search", "This task isn't here", "It may have been deleted from your history."))];
  const chosen = Math.min(state.step, run.steps.length - 1);
  return [
    back,
    pageHead(run.task, `${run.when} · ${run.duration} · ${run.cost}`, button("Export", { iconName: "export", onClick: () => app.api.exportRun(run.id) })),
    h("div", { class: "run-tags" }, statusTag(run.status), modeBadge(run.mode), run.note && h("span", { class: "muted" }, run.note)),
    h("div", { class: "run-detail" },
      h("ol", { class: "timeline", "aria-label": "Steps" }, run.steps.map((step, index) => h("li", null,
        h("button", { type: "button", class: `step${index === chosen ? " is-current" : ""}`, "aria-pressed": String(index === chosen), "data-key": `step-${index}`, onclick: () => app.set({ step: index }) },
          h("span", { class: "step-dot" }),
          h("span", { class: "step-text" }, h("span", { class: "step-title" }, step.title),
            h("span", { class: "step-sub" }, `${step.app} · ${step.at}`, step.approved && " · You allowed this")),
          step.image && h("span", { class: "step-flag", title: "A screenshot was sent" }, icon("image", 15)))))),
      sentPanel(run, run.steps[chosen])),
  ];
}

function sentPanel(run, step) {
  const isPrivate = run.mode === "private";
  return h("section", { class: "panel sent", "aria-label": "What was sent", "aria-live": "polite" },
    h("div", { class: "sent-head" }, h("h2", null, "What was sent"), h("span", { class: "muted" }, isPrivate ? "0 bytes" : step.size)),
    isPrivate
      ? notice("private", "shieldCheck", "Nothing went to an AI service", "The built-in model read the text below on this PC.")
      : h("p", { class: "sent-to" }, icon("cloud", 16), step.image ? "Text and one screenshot went to Google." : "Only text went to Google. No screenshot was needed."),
    step.image && h("figure", { class: "shot" }, sampleShot(),
      h("figcaption", null, h("strong", null, "Why a screenshot: "), step.why)),
    h("h3", null, isPrivate ? "Read locally" : "Text"),
    h("pre", { tabindex: "0" }, step.text),
    step.print && h("p", { class: "print" }, "Fingerprint ", h("code", null, step.print)));
}

// Stand-in for the real image: a desktop where a blocked app is blacked out.
function sampleShot() {
  return h("div", { class: "shot-image", role: "img", "aria-label": "Screenshot with a blocked app blacked out" },
    h("div", { class: "shot-window" }, h("i"), h("i"), h("i"), h("i")), h("div", { class: "shot-blocked" }, "Blocked app"));
}

function permissionsPage(app) {
  const { state } = app;
  const results = h("div");
  function draw() {
    const shown = state.permissions.filter((item) => item.name.toLowerCase().includes(state.search.toLowerCase()));
    if (state.loading) results.replaceChildren(skeleton(6));
    else if (state.error) results.replaceChildren(loadError(app, "permissions"));
    else if (!state.permissions.length) results.replaceChildren(h("div", { class: "panel" }, emptyState("shield", "No apps yet", "Caret asks the first time it needs an app. Your answers appear here.")));
    else if (!shown.length) results.replaceChildren(h("div", { class: "panel" }, emptyState("search", "No matching apps", "Try a different name.")));
    else results.replaceChildren(h("div", { class: "panel" }, shown.map((item) =>
      row(item.name, item.detail, segmented(`perm-${item.id}`, `Permission for ${item.name}`, [["allow", "Allow"], ["ask", "Ask"], ["never", "Never"]], item.value, (value) => { item.value = value; app.api.setPermission(item.id, value); })))));
  }
  draw();
  return [
    pageHead("Permissions", "Choose which apps Caret can use. Apps set to Never are blacked out of screenshots and left out of any text."),
    h("div", { class: "panel" }, row("Strict screenshots", "Black out everything except apps set to Allow.",
      toggle("Strict screenshots", state.settings.strict, (value) => app.setting("strict", value), "strict"))),
    h("div", { class: "toolbar" }, searchBox("Search apps", state.search, (value) => { state.search = value; draw(); })),
    results,
  ];
}

function modelsPage(app) {
  const { state } = app;
  const card = (mode, iconName, title, detail) => h("label", { class: `choice${state.mode === mode ? " is-chosen" : ""}` },
    h("input", { type: "radio", name: "mode", checked: state.mode === mode, "data-key": `mode-${mode}`, onchange: () => app.set({ mode }) }),
    h("span", { class: "choice-icon" }, icon(iconName, 22)), h("span", null, h("strong", null, title), h("span", null, detail)));
  return [
    pageHead("Models", "Choose where Caret does its thinking."),
    h("div", { class: "choices", role: "radiogroup", "aria-label": "Mode" },
      card("private", "shieldCheck", "Private", "Runs on this PC, even offline. Best for short, simple tasks."),
      card("gemini", "cloud", "Gemini", "Handles longer tasks. Window text is sent to Google, and screenshots when needed.")),
    state.error && notice("error", "alert", "The built-in model didn't start", "It needs about 3 GB of free memory. Close some apps and try again.", button("Try again", { onClick: () => app.api.reload() })),
    group("On this PC",
      state.loading ? h("div", { class: "skeleton-row" }, h("span"), h("span")) : row("Picker", "Chooses the next button or field.", h("span", { class: "muted" }, state.error ? "Not running" : "Ready")),
      row("Writer", "Breaks up your request and fills in text.", h("span", { class: "muted" }, state.error ? "Not running" : "Ready")),
      row("Larger writer", "More reliable. Needs a graphics card and a 2.5 GB download.", button("Download", { iconName: "download", onClick: () => app.api.download("writer-large"), disabled: state.offline }))),
    group("Gemini",
      row("API key", state.hasKey ? "Stored in Windows Credential Manager." : "Not added. Caret works without one.",
        h("div", { class: "row-buttons" }, state.hasKey && button("Test", { onClick: () => app.api.testKey(), disabled: state.offline }), button(state.hasKey ? "Replace" : "Add key", { iconName: "key", onClick: () => app.api.editKey() }))),
      row("Ask before switching to Gemini", "Caret never switches on its own. This can't be turned off.", h("span", { class: "muted" }, "Always on"))),
  ];
}

function settingsPage(app) {
  const { settings } = app.state;
  const pick = (key, label, options) => h("select", { "aria-label": label, "data-key": key, onchange: (event) => app.setting(key, event.target.value) },
    options.map(([value, text]) => h("option", { value, selected: settings[key] === value }, text)));
  return [
    pageHead("Settings"),
    group("General",
      row("Open Caret", "Works from any app.", h("button", { type: "button", class: "keys", onclick: () => app.api.recordShortcut("open"), "aria-label": "Change shortcut, now Ctrl Alt Space" }, h("kbd", null, "Ctrl"), h("kbd", null, "Alt"), h("kbd", null, "Space"))),
      row("Stop everything", "Stops the current task at once.", h("button", { type: "button", class: "keys", onclick: () => app.api.recordShortcut("stop"), "aria-label": "Change shortcut, now Ctrl Alt Escape" }, h("kbd", null, "Ctrl"), h("kbd", null, "Alt"), h("kbd", null, "Esc"))),
      row("Theme", null, pick("theme", "Theme", [["system", "Match Windows"], ["light", "Light"], ["dark", "Dark"]])),
      row("Start with Windows", "Caret waits quietly in the tray.", toggle("Start with Windows", settings.startup, (value) => app.setting("startup", value), "startup"))),
    group("Approvals",
      row("When to ask", "Sending, buying, deleting, installing and signing in always need your approval.", pick("approvals", "When to ask", [["risky", "Before risky actions"], ["every", "Before every step"], ["view", "View only"]]))),
    group("Limits",
      row("Steps per task", null, pick("steps", "Steps per task", [["20", "20"], ["40", "40"], ["80", "80"]])),
      row("Spending per task", "Caret pauses and asks before going past this.", pick("spend", "Spending per task", [["0.10", "$0.10"], ["0.25", "$0.25"], ["1.00", "$1.00"]]))),
    group("Privacy",
      row("Screenshots with Gemini", "Auto sends one only when text isn't enough.", segmented("shots", "Screenshots with Gemini", [["auto", "Auto"], ["always", "Always"], ["never", "Never"]], settings.shots, (value) => app.setting("shots", value))),
      row("Keep full content in history", "Encrypted on this PC. When off, only sizes and fingerprints are kept.", toggle("Keep full content in history", settings.keepContent, (value) => app.setting("keepContent", value), "keep")),
      row("Delete history", "Removes every saved task from this PC.", button("Delete", { kind: "danger", onClick: () => app.api.deleteHistory() }))),
  ];
}

function setupWindow(app) {
  const { state } = app;
  const step = state.setupStep;
  const next = (label, action) => button(label, { kind: "primary", onClick: action || (() => app.set({ setupStep: step + 1 })), focusKey: "setup-next" });
  const point = (iconName, title, detail) => h("li", null, h("span", { class: "point-icon" }, icon(iconName, 20)), h("div", null, h("strong", null, title), h("span", null, detail)));
  const screens = [
    () => [h("h1", null, "Tell Caret what to do, and it works in your apps"),
      h("ul", { class: "points" },
        point("shieldCheck", "Private from the start", "The built-in model runs on this PC. No key, no account."),
        point("shield", "You stay in charge", "Caret asks before it sends, buys, deletes or installs anything."),
        point("stop", "Stop at any time", "Press Ctrl+Alt+Esc from any app.")),
      h("div", { class: "setup-actions" }, next("Continue"))],
    () => [h("h1", null, "Want help with harder tasks?"),
      h("p", null, "Add a Gemini key to use Google's model for longer tasks. You can skip this and add one later."),
      h("label", { class: "field" }, h("span", null, "Gemini API key"), h("input", { type: "password", autocomplete: "off", placeholder: "Paste your key", "data-key": "setup-key" })),
      notice("warn", "cloud", "When Gemini is on", "Window text goes to Google at every step, and screenshots when Caret needs to look. On Google's free tier, it may be used to improve their products."),
      h("div", { class: "setup-actions" }, button("Skip for now", { onClick: () => app.set({ setupStep: 2 }) }), next("Test and save", () => app.api.saveKey(document.querySelector("[data-key=setup-key]").value)))],
    () => [h("h1", null, "Try it now"),
      h("p", null, "Press this from anywhere to open Caret:"),
      h("div", { class: "big-keys" }, h("kbd", null, "Ctrl"), h("kbd", null, "Alt"), h("kbd", null, "Space")),
      h("div", { class: "panel sample" }, icon("arrow"), h("span", null, state.suggestions[0])),
      h("div", { class: "setup-actions" }, button("Finish", { onClick: () => app.api.finishSetup() }), next("Run this task", () => app.api.run(state.suggestions[0])))],
  ];
  return h("main", { class: "setup" },
    h("div", { class: "setup-top" }, logo(40), h("ol", { class: "dots", "aria-label": `Step ${step + 1} of 3` }, [0, 1, 2].map((index) => h("li", { class: index === step ? "is-current" : "" })))),
    h("div", { class: "setup-body" }, screens[step]()));
}
