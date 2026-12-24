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
  const [page, runId] = app.state.page.split("/");
  const pages = { home: homePage, activity: runId ? runPage : activityPage, permissions: permissionsPage, models: modelsPage, settings: settingsPage };
  return h("div", { class: "shell" },
    h("nav", { class: "sidebar", "aria-label": "Main" },
      h("div", { class: "brand" }, logo(26), h("span", null, "Caret")),
      PAGES.map(([key, label, iconName]) => h("button", {
        type: "button", class: `nav-item${key === page ? " is-current" : ""}`, "aria-current": key === page ? "page" : null, "data-key": `nav-${key}`,
        onclick: () => app.go(key),
      }, icon(iconName), h("span", null, label))),
      h("div", { class: "sidebar-foot" }, privateBadge(), h("span", null, "The AI runs on this PC"))),
    h("main", { class: "content", tabindex: "-1" }, pages[page](app, runId)));
}

function pageHead(title, detail, action) {
  return h("header", { class: "page-head" }, h("div", null, h("h1", null, title), detail && h("p", null, detail)), action);
}

function shortcut(keys) {
  const names = { ctrl: "Ctrl", alt: "Alt", shift: "Shift", space: "Space", escape: "Esc", enter: "Enter", tab: "Tab", backspace: "Backspace", end: "End" };
  return keys.split("+").map((key) => h("kbd", null, names[key] || key.toUpperCase()));
}

function keyNotice(app) {
  if (app.state.keyRefused) return notice("warn", "alert", "That shortcut can't be used", "It's taken, or it needs at least two of Ctrl, Alt and Shift. Caret kept the one you had.");
  return app.state.keyProblems.length > 0 && notice("warn", "alert", "A shortcut isn't working", "Another app already uses it. Pick a different one in Settings.",
    app.state.page !== "settings" && button("Open Settings", { onClick: () => app.go("settings") }));
}

function homePage(app) {
  const { state } = app;
  const done = state.runs.filter((run) => run.status === "done").length;
  return [
    pageHead("Home"),
    keyNotice(app),
    h("button", { type: "button", class: "start", onclick: () => app.api.show_bar(), "data-key": "start" },
      icon("search"), h("span", null, "What should Caret do?"), shortcut(state.settings.open_keys)),
    state.runs.length > 0 && h("dl", { class: "figures" },
      figure("Finished", `${done} of ${state.runs.length}`), figure("Last task", elapsed(state.runs[0].seconds)), figure("Runs on", state.card && state.settings.gpu ? "Graphics card" : "Processor")),
    h("section", { class: "group" }, h("div", { class: "group-head" }, h("h2", null, "Recent"),
      state.runs.length > 0 && h("button", { type: "button", class: "link", onclick: () => app.go("activity") }, "See all")),
      h("div", { class: "panel" }, state.runs.length ? state.runs.slice(0, 5).map((run) => runRow(app, run))
        : emptyState("activity", "No tasks yet", "Try something small first.", button(state.suggestions[0], { kind: "primary", onClick: () => app.api.run(state.suggestions[0]) })))),
  ];
}

function figure(label, value) {
  return h("div", { class: "figure" }, h("dt", null, label), h("dd", null, value));
}

function when(run) {
  return new Date(run.at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function runRow(app, run) {
  const names = [...new Set(run.steps.map((step) => step.app))].join(", ");
  return h("button", { type: "button", class: "run-row", onclick: () => app.go(`activity/${run.id}`), "data-key": `run-${run.id}` },
    h("div", { class: "run-main" }, h("span", { class: "run-task" }, run.task), h("span", { class: "run-sub" }, names ? `${names} · ${when(run)}` : when(run))),
    h("span", { class: "run-num" }, elapsed(run.seconds)), statusTag(run.status), icon("chevronRight", 16));
}

function activityPage(app) {
  const { state } = app;
  const results = h("div", { class: "panel" });
  function draw() {
    const query = state.search.toLowerCase();
    const shown = state.runs.filter((run) => (state.filter === "all" || run.status === state.filter) && JSON.stringify([run.task, run.steps]).toLowerCase().includes(query));
    results.replaceChildren(...(shown.length ? shown.map((run) => runRow(app, run))
      : [state.runs.length ? emptyState("search", "No matching tasks", "Try a different word or status.", button("Clear filters", { onClick: () => app.set({ search: "", filter: "all" }) }))
        : emptyState("activity", "Nothing here yet", "Every task you run is listed here with its steps.")]));
  }
  draw();
  return [
    pageHead("Activity", "Everything Caret has done, kept only on this PC.",
      button("Export", { iconName: "export", onClick: async () => app.set({ note: await app.api.export_history() }), disabled: !state.runs.length })),
    state.note && notice("private", "check", state.note, "Each entry carries a fingerprint of the one before, so edits show."),
    h("div", { class: "toolbar" }, searchBox("Search tasks and apps", state.search, (value) => { state.search = value; draw(); }),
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
  const read = state.reads && state.reads[chosen];
  return [
    back,
    pageHead(run.task, `${when(run)} · ${elapsed(run.seconds)}${run.device ? ` · Ran on ${run.device}` : ""}`),
    h("div", { class: "run-tags" }, statusTag(run.status), h("span", { class: "muted" }, run.message)),
    run.steps.length > 0 && h("div", { class: "run-detail" },
      h("ol", { class: "timeline", "aria-label": "Steps" }, run.steps.map((step, index) => h("li", null,
        h("button", { type: "button", class: `step${index === chosen ? " is-current" : ""}`, "aria-pressed": String(index === chosen), "data-key": `step-${index}`, onclick: () => app.set({ step: index }) },
          h("span", { class: "step-dot" }), h("span", { class: "step-text" }, h("span", { class: "step-title" }, step.title), h("span", { class: "step-sub" }, `${step.app} · ${elapsed(step.at)}`)))))),
      h("section", { class: "panel sent", "aria-label": "What Caret read", "aria-live": "polite" },
        h("h2", null, "What Caret read"),
        run.steps[chosen].app === "Web" ? notice("warn", "alert", "This step used the internet", "You agreed to send the words in its title. This is what came back.")
          : notice("private", "shieldCheck", "Read on this PC", "The models read this text here. It wasn't sent to an AI service."),
        read ? h("pre", { tabindex: "0" }, read)
          : h("p", { class: "muted" }, state.reads ? "This step didn't need to read anything." : "This text is kept only until Caret closes, so it's gone for this task."))),
  ];
}

function permissionsPage(app) {
  const { state } = app;
  const saved = Object.entries(state.settings.permissions).sort();
  return [
    pageHead("Permissions", "Caret asks the first time it needs to work inside an app. Terminals and password managers are always off limits."),
    h("div", { class: "panel" }, saved.length
      ? saved.map(([name, value]) => row(name, null, segmented(`perm-${name}`, `Permission for ${name}`, [["allow", "Allow"], ["ask", "Ask"], ["never", "Never"]], value, (answer) => app.api.set_permission(name, answer))))
      : emptyState("shield", "No apps yet", "When you choose “Always allow” for an app, it appears here.")),
  ];
}

function modelsPage(app) {
  const { state } = app;
  return [
    pageHead("Models", "Caret uses two models, and you can change both. They always run on this PC."),
    jobNotice(app),
    state.checked && !state.job && (state.checked.good
      ? notice("private", "check", `Now using ${state.checked.name}`, `It got ${state.checked.right} of ${state.checked.total} quick questions right, ${state.checked.seconds} s each. That only shows it works, not that it's as good as the recommended model.`)
      : notice("warn", "alert", `${state.checked.name} did badly`, `It got ${state.checked.right} of ${state.checked.total} quick questions right, so Caret kept your current model.`, button("Use it anyway", { onClick: () => app.api.keep_model() }))),
    modelGroup(app, "decide", "Decision model", "Chooses what to click. Use a System One model."),
    modelGroup(app, "write", "Language model", "Works out what you mean and turns it into steps. Use any chat model."),
    group("Speed", row("Use the graphics card", state.card ? `${state.card}. Caret switches to the processor by itself when the card is full or fails.` : "No separate graphics card with enough free memory, so Caret uses the processor.",
      toggle("Use the graphics card", state.settings.gpu, (value) => app.setting("gpu", value), "gpu"))),
  ];
}

function modelGroup(app, job, title, detail) {
  const { state } = app;
  const about = {
    recommended: "Recommended. The best balance of accuracy, speed and size in our tests.",
    smaller: "Smaller and faster, but makes more mistakes. Useful on a PC without a graphics card.",
    added: "Added by you.",
  };
  const found = state.found[job] || {};
  const show = (card) => app.set({ found: { ...state.found, [job]: card } });
  const look = async () => {
    const text = name.value.trim();
    if (!text || found.looking) return;
    show({ text, looking: true });
    show({ text, ...await app.api.find_model(text, job) });
  };
  const name = h("input", { type: "text", class: "text", value: found.text || "", placeholder: "Paste a Hugging Face link, or type owner/name", "aria-label": `Find a ${title.toLowerCase()} on Hugging Face`, "data-key": `add-${job}`, spellcheck: "false",
    onkeydown: (event) => { if (event.key === "Enter") look(); } });
  return group(title, h("p", { class: "group-note" }, detail),
    ...state.models.filter((model) => model.job === job).map((model) => row(model.name, `${about[model.kind]} ${(model.size / 1e9).toFixed(1)} GB, licence: ${model.license}.`,
      h("div", { class: "row-buttons" }, model.kind === "added" && button("Remove", { kind: "danger", onClick: () => app.api.remove_model(model.id, job), disabled: !!state.job }),
        model.used ? h("span", { class: "status status-done" }, icon("check", 14), "In use")
          : button(model.here ? "Use" : "Download", { onClick: () => app.api.use_model(model.id, job), disabled: !!state.job, focusKey: `use-${job}-${model.id}` })))),
    h("div", { class: "row" }, name, button(found.looking ? "Looking…" : "Look up", { iconName: "search", onClick: look, disabled: found.looking, focusKey: `look-${job}` })),
    found.error && h("div", { class: "row model-error", role: "alert" }, icon("alert", 16), h("span", { class: "row-text" }, found.error)),
    found.files && modelCard(app, job, found, () => show({})));
}

function short(number) {
  return new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(number);
}

function modelCard(app, job, card, close) {
  const { state } = app;
  const file = card.files.find((item) => item.id === card.file) || card.files[0];
  const room = { none: ["alert", "Too big for this PC's memory"], processor: ["clock", "Runs on the processor, so it will be slower"] }[file.room] || ["check", `Fits on your ${file.room}`];
  const blocked = card.problem || file.room === "none";
  const fact = (label, value) => value && h("div", null, h("dt", null, label), h("dd", null, value));
  const files = h("select", { "aria-label": "Version to download", "data-key": `file-${job}`, onchange: (event) => app.set({ found: { ...state.found, [job]: { ...card, file: event.target.value } } }) },
    card.files.map((item, index) => h("option", { value: item.id, selected: item.id === file.id }, `${item.file}, ${(item.size / 1e9).toFixed(1)} GB${index === 0 ? " (recommended)" : ""}`)));
  return h("article", { class: "model-card", "aria-label": card.name },
    h("div", { class: "model-top" }, h("div", null, h("h3", null, card.name.split("/")[1]), h("p", { class: "muted" }, `By ${card.maker}${card.madeFrom ? `, made from ${card.madeFrom}` : ""}`)),
      iconButton("close", "Close preview", close)),
    h("dl", { class: "model-facts" }, fact("Size", card.parameters && `${short(card.parameters)} parameters`), fact("Licence", card.license), fact("Downloads", short(card.downloads)), fact("Likes", short(card.likes)), fact("Updated", card.updated)),
    card.problem ? h("p", { class: "model-check is-bad" }, icon("alert", 16), card.problem) : h("p", { class: "model-check" }, icon("check", 16), `Works as a ${job === "decide" ? "decision" : "language"} model`),
    card.advice && h("p", { class: "model-check is-warn" }, icon("alert", 16), card.advice),
    h("p", { class: `model-check${file.room === "none" ? " is-bad" : file.room === "processor" ? " is-warn" : ""}` }, icon(room[0], 16), room[1]),
    h("div", { class: "model-actions" }, files, button("View on Hugging Face", { onClick: () => app.api.open_link(card.link) }),
      button(`Download ${(file.size / 1e9).toFixed(1)} GB`, { kind: "primary", iconName: "download", disabled: !!(blocked || state.job), onClick: () => { close(); app.api.add_model(file.id, job); }, focusKey: `get-${job}` })));
}

function jobNotice(app) {
  const { job, jobError } = app.state;
  if (jobError) return notice("error", "alert", "That didn't work", jobError);
  if (!job) return null;
  const part = job.total ? job.done / job.total : null;
  return h("div", { class: "panel job", role: "status" },
    h("div", { class: "job-text" }, h("strong", null, job.title), job.total && h("span", { class: "muted" }, `${(job.done / 1e9).toFixed(2)} of ${(job.total / 1e9).toFixed(2)} GB`)),
    h("progress", part === null ? { "aria-label": job.title } : { "aria-label": job.title, max: "1", value: String(part) }));
}

function settingsPage(app) {
  const { settings, startup } = app.state;
  const themes = h("select", { "aria-label": "Theme", "data-key": "theme", onchange: (event) => app.setting("theme", event.target.value) },
    [["system", "Match Windows"], ["light", "Light"], ["dark", "Dark"]].map(([value, text]) => h("option", { value, selected: settings.theme === value }, text)));
  return [
    pageHead("Settings"),
    keyNotice(app),
    group("General",
      row("Open Caret", "Works from any app. Click to change.", keyRecorder(app, "open_keys")),
      row("Stop everything", "Stops the current task at once. Click to change.", keyRecorder(app, "stop_keys")),
      row("Theme", null, themes),
      row("Start with Windows", "Caret waits quietly in the tray.", toggle("Start with Windows", startup, (value) => app.api.set_startup(value), "startup"))),
    group("Approvals",
      row("Ask before every step", "Sending, buying, deleting, installing and signing in always need your approval.", toggle("Ask before every step", settings.every_step, (value) => app.setting("every_step", value), "every"))),
    group("Privacy",
      row("Web help", "When Caret doesn't understand something, it can offer a web search. It shows you the exact words and asks every time.", toggle("Web help", settings.web_help, (value) => app.setting("web_help", value), "web-help")),
      row("Delete history", "Removes every saved task from this PC.", button("Delete", { kind: "danger", onClick: () => app.api.delete_history(), disabled: !app.state.runs.length }))),
    h("p", { class: "version" }, `Caret ${app.state.version}`),
  ];
}

function keyRecorder(app, name) {
  const node = h("button", { type: "button", class: "keys", "data-key": name, "aria-label": `Change shortcut, now ${app.state.settings[name]}`,
    onclick: () => { node.replaceChildren("Press the new keys"); node.dataset.recording = "1"; },
    onblur: () => { if (node.dataset.recording) app.render(); },
    onkeydown: (event) => {
      if (!node.dataset.recording || event.key === "Tab") return;
      event.preventDefault();
      const last = { Space: "space", Escape: "escape", Enter: "enter", Backspace: "backspace", End: "end" }[event.code] || (/^(Key|Digit)(.)$/.exec(event.code) || [])[2]?.toLowerCase() || (/^F\d+$/.test(event.code) ? event.code.toLowerCase() : "");
      if (!last || !(event.ctrlKey || event.altKey)) return;
      delete node.dataset.recording;
      app.setting(name, [event.ctrlKey && "ctrl", event.altKey && "alt", event.shiftKey && "shift", last].filter(Boolean).join("+"));
    } }, shortcut(app.state.settings[name]));
  return node;
}

function setupWindow(app) {
  const { state } = app;
  const point = (iconName, title, detail) => h("li", null, h("span", { class: "point-icon" }, icon(iconName, 20)), h("div", null, h("strong", null, title), h("span", null, detail)));
  const finish = (request) => { app.setting("ready", true); app.render(); if (request) app.api.run(request); };
  const intro = () => [h("h1", null, "Tell Caret what to do, and it works in your apps"),
    h("ul", { class: "points" },
      point("shieldCheck", "Private", "The AI runs on this PC. No account and no key."),
      point("shield", "You stay in charge", "Caret asks before it sends, buys, deletes or installs anything."),
      point("stop", "Stop at any time", ["Press ", shortcut(state.settings.stop_keys), " from any app."]),
      point("download", "One download", "The AI models are about 6 GB. After that, Caret goes online only for things you ask for or agree to.")),
    jobNotice(app),
    h("div", { class: "setup-actions" }, button(state.job ? "Downloading…" : state.jobError ? "Try again" : "Download and set up", { kind: "primary", onClick: () => app.api.install(), disabled: !!state.job, focusKey: "setup-next" }))];
  const ready = () => [h("h1", null, "Caret is ready"),
    h("p", null, "Press this from any app to open it. Click it to choose another."),
    keyNotice(app),
    h("div", { class: "big-keys" }, keyRecorder(app, "open_keys")),
    h("p", null, state.card ? `It will use your ${state.card}, and the processor when the card is busy.` : "It will use your processor, so some decisions can take several seconds."),
    h("div", { class: "panel sample" }, icon("arrow"), h("span", null, state.suggestions[0])),
    h("div", { class: "setup-actions" }, button("Finish", { onClick: () => finish() }), button("Try this task", { kind: "primary", onClick: () => finish(state.suggestions[0]), focusKey: "setup-next" }))];
  return h("main", { class: "setup" }, h("div", { class: "setup-top" }, logo(40)), h("div", { class: "setup-body" }, state.installed ? ready() : intro()));
}
