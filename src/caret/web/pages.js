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
      h("div", { class: "sidebar-foot" }, localBadge(app), h("span", null, onlineNote(app)))),
    h("main", { class: "content", tabindex: "-1" },
      app.state.settings.super_user && notice("error", "alert", "Super user mode is on", "Caret acts without asking you first. Some things can't be undone.",
        button("Turn off", { onClick: () => app.api.set_super_user(false), focusKey: "super-off" })),
      pages[page](app, runId)));
}

function pageHead(title, detail, action) {
  return h("header", { class: "page-head" }, h("div", null, h("h1", null, title), detail && h("p", null, detail)), action);
}

function shortcut(keys) {
  return keys.split("+").map((key) => h("kbd", null, key[0].toUpperCase() + key.slice(1)));
}

function keyNotice(app) {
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
  const askDelete = (confirmDelete) => { app.set({ confirmDelete }); document.querySelector(confirmDelete ? "[data-key=delete-cancel]" : "[data-key=delete]").focus(); };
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
    pageHead("Activity", "Everything Caret has done. This list is kept only on this PC.",
      h("div", { class: "row-buttons" },
        button("Export", { iconName: "export", onClick: async () => app.set(await app.api.export_history()), disabled: !state.runs.length, focusKey: "export" }),
        button("Delete", { kind: "danger", onClick: () => askDelete(true), disabled: !state.runs.length, focusKey: "delete" }))),
    state.confirmDelete && state.runs.length > 0 && confirmBox("delete", "Delete your history?", "Delete", h("p", null, "This removes every task in Activity, and the follow-ups from this sitting. You can't undo it."),
      () => askDelete(false), () => { app.set({ confirmDelete: false }); app.api.delete_history(); }),
    state.note && (state.noteBad ? notice("error", "alert", state.note, "Check that the folder is there and has room, then try again.")
      : notice("private", "check", state.note, "Each entry carries a fingerprint of the one before, so edits show.")),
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
    pageHead(run.task, `${when(run)} · ${elapsed(run.seconds)}${run.waited >= 1 ? ` · ${elapsed(run.waited)} waiting for you` : ""}${run.thinking >= 1 ? ` · ${elapsed(run.thinking)} thinking` : ""}${run.device ? ` · Ran on ${run.device}` : ""}`),
    h("div", { class: "run-tags" }, statusTag(run.status), h("span", { class: "muted" }, run.message)),
    run.steps.length > 0 && h("div", { class: "run-detail" },
      h("ol", { class: "timeline", "aria-label": "Steps" }, run.steps.map((step, index) => h("li", null,
        h("button", { type: "button", class: `step${index === chosen ? " is-current" : ""}`, "aria-pressed": String(index === chosen), "data-key": `step-${index}`, onclick: () => app.set({ step: index }) },
          h("span", { class: "step-dot" }), h("span", { class: "step-text" }, h("span", { class: "step-title" }, step.title), h("span", { class: "step-sub" }, `${step.app} · ${elapsed(step.at)}`)))))),
      h("section", { class: "panel sent", "aria-label": "What Caret read", "aria-live": "polite" },
        h("h2", null, "What Caret read"),
        run.steps[chosen].app === "Web" ? notice("warn", "alert", "This step used the internet", "The words in its title went to the service named there. This is what came back.")
          : notice("private", "shieldCheck", "Read on this PC", "The models read this text here. It wasn't sent online."),
        read ? h("pre", { tabindex: "0" }, read)
          : h("p", { class: "muted" }, state.reads ? "This step didn't need to read anything." : "This text is kept only until Caret closes, so it's gone for this task."))),
  ];
}

function permissionsPage(app) {
  const { state } = app;
  const saved = Object.entries(state.settings.permissions).sort();
  return [
    pageHead("Permissions", state.settings.super_user ? "Super user mode is on, so Caret uses any app you haven't set to Never. Terminals and password managers are always off limits."
      : "Caret asks the first time it needs to work inside an app. Terminals and password managers are always off limits."),
    h("div", { class: "panel" }, saved.length
      ? saved.map(([name, value]) => row(name, null, segmented(`perm-${name}`, `Permission for ${name}`, [["allow", "Allow"], ["ask", "Ask"], ["never", "Never"]], value, (answer) => app.api.set_permission(name, answer))))
      : emptyState("shield", "No apps yet", "Add one below, or choose “Always allow” when Caret asks.")),
    addApp(app),
    superGroup(app),
  ];
}

// Search the installed apps and decide before Caret has ever used one.
function addApp(app) {
  const { state } = app;
  const results = h("div", { class: "found-apps", role: "group", "aria-label": "Matching apps" });
  const count = h("p", { class: "group-note", role: "status" });
  function draw() {
    const query = state.search.trim().toLowerCase();
    const matches = query ? state.apps.filter((name) => !(name in state.settings.permissions) && name.toLowerCase().includes(query)) : [];
    results.replaceChildren(...matches.slice(0, 6).map((name) => row(name, null,
      segmented(`perm-${name}`, `Permission for ${name}`, [["allow", "Allow"], ["ask", "Ask"], ["never", "Never"]], "", (answer) => app.api.set_permission(name, answer)))));
    count.textContent = !query ? "Never stops Caret from opening, closing or working in an app, even in super user mode."
      : !matches.length ? "No other app with that name." : matches.length > 6 ? `Showing 6 of ${matches.length}. Keep typing to narrow it down.` : "Choose what Caret may do.";
  }
  draw();
  return group("Add an app", h("div", { class: "row" }, searchBox("Search your installed apps", state.search, (value) => { state.search = value; draw(); })), results, count);
}

function superGroup(app) {
  const { settings, current, confirmSuper } = app.state;
  const busy = !settings.super_user && !!current && ["working", "asking"].includes(current.status);
  const change = (on) => {
    if (!on) return app.api.set_super_user(false);
    app.set({ confirmSuper: true });  // draws the switch as off again until the user confirms
    document.querySelector("[data-key=super-cancel]").focus();
  };
  const control = toggle("Super user mode", settings.super_user, change, "super");
  control.firstChild.disabled = busy;
  return h("div", { class: "super" }, group("At your own risk",
    row("Super user mode", busy ? "You can turn this on when the current task has finished." : "Caret goes ahead without asking for permission. It stays on until you turn it off.", control),
    confirmSuper && !settings.super_user && !busy && confirmBox("super", "Turn on super user mode?", "Turn on",
      [h("p", null, "Caret will do these without asking you:"),
        h("ul", null, ["Use any app you haven't set to Never.", "Delete, send, buy, submit, install and sign in.", "Change files and settings based on its best guess at what you meant.", "Search online by itself, unless web help is off."].map((text) => h("li", null, text))),
        h("p", null, "Caret can misunderstand you or press the wrong button. A sent message, a payment or something deleted inside an app may be impossible to undo. You use this at your own risk.")],
      () => app.set({ confirmSuper: false }), () => { app.set({ confirmSuper: false }); app.api.set_super_user(true); })));
}

// One question before something that can't be taken back. The caller puts the keyboard on Cancel.
function confirmBox(key, title, yes, text, cancel, confirm) {
  return h("div", { class: "super-confirm", role: "alertdialog", "aria-labelledby": `${key}-title`, "aria-describedby": `${key}-text` },
    h("h3", { id: `${key}-title` }, title), h("div", { id: `${key}-text` }, text),
    h("div", { class: "super-actions" }, button("Cancel", { onClick: cancel, focusKey: `${key}-cancel` }), button(yes, { kind: "super", onClick: confirm, focusKey: `${key}-on` })));
}

function modelsPage(app) {
  const { state } = app;
  return [
    pageHead("Models", "Caret uses these models, and you can change them. They always run on this PC."),
    jobNotice(app),
    state.checked && !state.job && (state.checked.good
      ? notice("private", "check", `Now using ${state.checked.name}`, `It got ${state.checked.right} of ${state.checked.total} quick questions right, ${state.checked.seconds} s each. That only shows it works, not that it's as good as the recommended model.`)
      : notice("warn", "alert", `${state.checked.name} did badly`, `It got ${state.checked.right} of ${state.checked.total} quick questions right, so Caret kept your current model.`, button("Use it anyway", { onClick: () => app.api.keep_model() }))),
    modelGroup(app, "decide", "Decision model", "Chooses what to click. Use a System One model."),
    modelGroup(app, "write", "Language model", "Works out what you mean and turns it into steps. Use any chat model."),
    speechGroup(app),
    group("Memory", row(state.loaded ? "Models are loaded" : "Models aren't loaded", state.loaded
      ? `They hold about ${(state.loaded.size / 1e9).toFixed(1)} GB on ${state.loaded.on === "the processor" ? "this PC's memory" : state.loaded.on}. Caret frees it after 3 minutes without a task.`
      : "They use no memory now. Caret loads them when you open the bar, which takes a few seconds.",
      button("Free memory now", { onClick: () => app.api.free_memory(), disabled: !state.loaded || !!state.job, focusKey: "free" }))),
    group("Speed", row("Use the graphics card", state.card ? `${state.card}. Caret switches to the processor by itself when the card is full or fails.` : "No separate graphics card with enough free memory, so Caret uses the processor.",
      toggle("Use the graphics card", state.settings.gpu, (value) => app.setting("gpu", value), "gpu"))),
    state.connected && group("Hugging Face", row("Token connected", "Used only for models that ask you to accept terms. Windows Credential Manager keeps it on this PC.",
      button("Remove", { kind: "danger", disabled: !!state.job, onClick: () => app.api.disconnect(), focusKey: "disconnect" }))),
  ];
}

function speechGroup(app) {
  const { state } = app;
  const about = {
    recommended: "Recommended. The most accurate English speech model Caret ships with.",
    smaller: "Smaller and faster, but makes more mistakes.",
  };
  return group("Speech model", h("p", { class: "group-note" }, "Turns what you say into words. The recording stays in memory only until that's done."),
    ...(state.speeches || []).map((model) => row(model.name, `${about[model.kind]} ${(model.size / 1e6).toFixed(0)} MB, licence: ${model.license}.`,
      h("div", { class: "row-buttons" },
        model.here && button("Remove", { kind: "danger", onClick: () => app.api.remove_speech(model.id), disabled: !!state.job, focusKey: `speech-remove-${model.id}` }),
        model.used && model.here ? h("span", { class: "status status-done" }, icon("check", 14), "In use")
          : button(model.here ? "Use" : "Download", { onClick: () => app.api.use_speech(model.id), disabled: !!state.job, focusKey: `use-speech-${model.id}` })))));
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
  const instead = (text) => { name.value = text; look(); };
  const name = h("input", { type: "text", class: "text", value: found.text || "", placeholder: "Paste a Hugging Face link, or type owner/name", "aria-label": `Find a ${title.toLowerCase()} on Hugging Face`, "data-key": `add-${job}`, spellcheck: "false",
    onkeydown: (event) => { if (event.key === "Enter") look(); } });
  return group(title, h("p", { class: "group-note" }, detail),
    ...state.models.filter((model) => model.job === job).map((model) => row(model.name, `${about[model.kind]} ${(model.size / 1e9).toFixed(1)} GB, licence: ${model.license}.`,
      h("div", { class: "row-buttons" }, model.kind === "added" && button("Remove", { kind: "danger", onClick: () => app.api.remove_model(model.id, job), disabled: !!state.job }),
        model.used ? h("span", { class: "status status-done" }, icon("check", 14), "In use")
          : button(model.here ? "Use" : "Download", { onClick: () => app.api.use_model(model.id, job), disabled: !!state.job, focusKey: `use-${job}-${model.id}` })))),
    h("div", { class: "row" }, name, button(found.looking ? "Looking…" : "Look up", { iconName: "search", onClick: look, disabled: found.looking, focusKey: `look-${job}` })),
    found.error && h("div", { class: "row model-error", role: "alert" }, icon("alert", 16), h("span", { class: "row-text" }, found.error)),
    found.other && row(`${found.other.name.split("/")[1]} may work instead`,
      `Published by ${found.other.maker}, ${short(found.other.downloads)} downloads. They say it's made from ${found.other.madeFrom}, so that model's licence still applies.`,
      button("Look at it", { onClick: () => instead(found.other.name), focusKey: `other-${job}` })),
    found.files && modelCard(app, job, found, () => show({})));
}

function short(number) {
  return new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(number);
}

// For a model whose maker asks people to accept terms: what to do, and what is still missing.
function gateSteps(app, job, card) {
  const { state } = app;
  const show = (changes) => app.set({ found: { ...state.found, [job]: { ...(state.found[job] || {}), ...changes } } });
  const check = async () => {
    show({ checking: true, error: "", tokenError: "" });
    const answer = await app.api.find_model(card.name, job);
    if (state.found[job]?.name !== card.name) return;  // closed, or looking at another model by now
    show({ ...answer, checking: false });
    if (answer.gate === "ready") document.querySelector(`[data-key="get-${job}"]`)?.focus();
  };
  const connect = async () => {
    const value = token.value.trim();
    if (!value || card.checking) return;
    show({ checking: true, tokenError: "" });
    const tokenError = await app.api.connect(value);
    if (tokenError) return show({ checking: false, tokenError });
    check();
  };
  const token = h("input", { type: "password", class: "text", placeholder: "Paste your token", "aria-label": "Hugging Face token", autocomplete: "off", spellcheck: "false", "data-key": `token-${job}`,
    onkeydown: (event) => { if (event.key === "Enter") connect(); } });
  const step = (title, detail, ...controls) => h("li", null, h("strong", null, title), h("span", { class: "muted" }, detail), h("div", { class: "model-actions" }, controls));
  const page = (label, address) => button(label, { onClick: () => app.api.open_link(address) });
  return h("section", { class: "gate", "aria-label": "Before you can download this model" },
    h("p", { class: "model-check is-warn" }, icon("alert", 16), "This model's maker asks you to accept terms before you can download it."),
    h("ol", null,
      step("Accept the terms", `Sign in to Hugging Face in your browser, then read and accept them on the model's page.${card.byHand ? " The maker may need to approve you, which can take a while." : ""}`, page("Open the model's page", card.link)),
      ["no_token", "bad_token", "scope"].includes(card.gate)
        ? step("Add a token", "It lets Caret download as you. Choose the Read type. Windows Credential Manager keeps it on this PC.", page("Create a token", "https://huggingface.co/settings/tokens/new?tokenType=read"), token,
          button("Connect", { onClick: connect, disabled: card.checking, focusKey: `connect-${job}` }),
          card.tokenError && h("p", { class: "model-check is-bad", role: "alert" }, icon("alert", 16), card.tokenError))
        : step("Add a token", "Your token is connected."),
      step("Check again", h("span", { role: "status" }, card.checking ? "Checking with Hugging Face…" : card.gateText), button("Check again", { onClick: check, disabled: card.checking, focusKey: `check-${job}` }))));
}

function modelCard(app, job, card, close) {
  const { state } = app;
  const file = card.files.find((item) => item.id === card.file) || card.files[0];
  const room = { none: ["alert", "Too big for this PC's memory"], processor: ["clock", "Runs on the processor, so it will be slower"] }[file.room] || ["check", `Fits on your ${file.room}`];
  const blocked = card.problem || file.room === "none", gated = card.gate && card.gate !== "ready";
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
    card.gate === "ready" && h("p", { class: "model-check" }, icon("check", 16), card.gateText),
    gated && !blocked && gateSteps(app, job, card),
    h("div", { class: "model-actions" }, files, button("View on Hugging Face", { onClick: () => app.api.open_link(card.link) }),
      button(`Download ${(file.size / 1e9).toFixed(1)} GB`, { kind: "primary", iconName: "download", disabled: !!(blocked || gated || state.job), onClick: () => { close(); app.api.add_model(file.id, job); }, focusKey: `get-${job}` })));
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
  const { settings } = app.state;
  const askDelete = (confirmDelete) => { app.set({ confirmDelete }); document.querySelector(confirmDelete ? "[data-key=delete-cancel]" : "[data-key=delete]").focus(); };
  const themes = h("select", { "aria-label": "Theme", "data-key": "theme", onchange: (event) => app.setting("theme", event.target.value) },
    [["system", "Match Windows"], ["light", "Light"], ["dark", "Dark"]].map(([value, text]) => h("option", { value, selected: settings.theme === value }, text)));
  return [
    pageHead("Settings"),
    keyNotice(app),
    group("General",
      row("Open Caret", "Works from any app. Click the keys to change them.", keyRecorder(app, "open_keys")),
      row("Stop everything", "Stops the current task and puts Caret away. Click the keys to change them.", keyRecorder(app, "stop_keys")),
      row("Theme", null, themes),
      startupRow(app),
      row("Voice input", "Speak a request into the bar. The words appear as you talk. A 2 second pause runs them. The recording stays in memory only until then.", toggle("Voice input", settings.voice_input, (value) => app.setting("voice_input", value), "voice")),
      settings.voice_input && row("Mic on when the bar opens", "The mic button on the bar turns this on or off. Off lets you type, or keep quiet, until you turn it back on.", toggle("Mic on when the bar opens", settings.mic_on, (value) => app.setting("mic_on", value), "mic-on")),
      settings.voice_input && row("Stop listening when I type", "If you start typing, Caret stops the mic so your words stay.", toggle("Stop listening when I type", settings.stop_on_type, (value) => app.setting("stop_on_type", value), "stop-on-type"))),
    group("Approvals",
      row("Ask before every step", settings.super_user ? "Has no effect while super user mode is on." : "Sending, buying, deleting, installing and signing in always need your approval.", toggle("Ask before every step", settings.every_step, (value) => app.setting("every_step", value), "every"))),
    memoryGroup(app),
    group("Privacy",
      row("Web help", webHelpNote(app), pick("Web help", [["parallel", "Parallel"], ["google", "Google"], ["off", "Off"]], settings.web_help, (value) => app.setting("web_help", value), "web-help")),
      settings.web_help !== "off" && row("Ask before searching", settings.super_user ? "Has no effect while super user mode is on." : "Shows you the words first, every time.", toggle("Ask before searching", settings.ask_search, (value) => app.setting("ask_search", value), "ask-search")),
      row("Delete history", "Removes every saved task from this PC, and forgets this sitting's follow-ups.", button("Delete", { kind: "danger", onClick: () => askDelete(true), disabled: !app.state.runs.length, focusKey: "delete" })),
      app.state.confirmDelete && app.state.runs.length > 0 && confirmBox("delete", "Delete your history?", "Delete", h("p", null, "This removes every task in Activity, and the follow-ups from this sitting. You can't undo it."),
        () => askDelete(false), () => { app.set({ confirmDelete: false }); app.api.delete_history(); })),
    h("p", { class: "version" }, `Caret ${app.state.version}`),
  ];
}

function pick(label, options, value, onChange, key) {
  return h("select", { "aria-label": label, "data-key": key, onchange: (event) => onChange(event.target.value) }, options.map(([id, text]) => h("option", { value: id, selected: id === value }, text)));
}

function webHelpNote(app) {
  const link = (text, address) => h("button", { type: "button", class: "link", onclick: () => app.api.open_link(address) }, text);
  return {
    parallel: ["When Caret doesn't know a name, or how to do something in an app, it searches by itself. Parallel receives that name and any description you add, or a \"how to\" made only of everyday words, and your IP address. It may use search words for training. ", link("Terms", "https://parallel.ai/customer-terms"), link("Privacy policy", "https://parallel.ai/privacy-policy")],
    google: "When Caret doesn't know a name, or how to do something in an app, it searches by itself. Google receives that name and any description you add, or a \"how to\" made only of everyday words, and your IP address. Google doesn't allow automated searches, so it may show you a robot check.",
    off: "Caret never searches by itself. It asks you a question instead.",
  }[app.state.settings.web_help];
}

const EXAMPLES = ["My email is Gmail. Open it in Chrome.", "When I say notes I mean Sticky Notes.", "I listen to music on Spotify in the browser."];

// The notes as plain text, and what Caret makes of each one.
function memoryBox(app, clickable) {
  const { state } = app, { notes } = state;
  const changed = state.draft !== null && state.draft !== notes.text;
  const edit = (text) => { if (state.draft === null) state.draftFrom = notes.text; state.draft = text; };
  const box = h("textarea", { class: "notes", rows: "5", "aria-label": "What Caret should remember, one note per line", placeholder: EXAMPLES.join("\n"), value: state.draft ?? notes.text, "data-key": "notes", spellcheck: "false",
    oninput: () => { edit(box.value); save.disabled = box.value === notes.text; } });
  const save = button("Save", { kind: "primary", disabled: !changed, onClick: () => saveNotes(app), focusKey: "save-notes" });
  const add = (line) => { edit([box.value.trimEnd(), line].filter(Boolean).join("\n")); app.render(); };
  return h("div", { class: "memory" }, box,
    clickable && h("div", { class: "examples" }, EXAMPLES.map((line) => h("button", { type: "button", class: "example", disabled: box.value.includes(line), onclick: () => add(line) }, icon("plus", 14), line))),
    state.noteError && h("p", { class: "note-problem", role: "alert" }, icon("alert", 16), state.noteError),
    changed && state.draftFrom !== notes.text && h("p", { class: "note-problem", role: "status" }, icon("alert", 16), "These notes were changed somewhere else since you started typing. Saving replaces that change."),
    h("div", { class: "note-actions" }, h("button", { type: "button", class: "link", onclick: () => app.api.open_notes() }, "Open the file"), save),
    notes.lines.length > 0 && h("ul", { class: "understood", "aria-label": "What Caret understood", "aria-live": "polite" }, notes.lines.map((note) => h("li", { class: note.problem ? "is-bad" : note.replaced ? "is-old" : null },
      icon(note.problem ? "alert" : note.means && !note.replaced ? "check" : "info", 16),
      h("div", null, h("span", { class: "note-line" }, note.text), h("span", null, note.replaced ? "Not used, because a later note says something else." : note.problem || (note.means ? `Understood as: ${note.means}` : "Used as a hint")))))));
}

async function saveNotes(app) {
  const { draft } = app.state;
  if (draft === null) return true;
  const problem = await app.api.save_notes(draft);
  // Keep what the user typed in the meantime.
  if (!problem) app.state.notes = { ...app.state.notes, text: draft.split("\n").map((line) => line.trim()).filter(Boolean).join("\n"), lines: [] };
  app.set({ noteError: problem, ...(!problem && app.state.draft === draft ? { draft: null } : {}) });
  return !problem;
}

function memoryGroup(app) {
  const { settings: { declined }, notes } = app.state;
  return group("Memory", h("p", { class: "group-note" }, "Notes Caret keeps for next time: what you write, and useful things it finds, such as which calendar you use. This is not a log of every task. Notes stay on this PC, and never skip an approval."),
    memoryBox(app),
    declined.length > 0 && row("Offers you said no to", "Caret won't ask about these again.", button("Ask me again", { onClick: () => app.setting("declined", []) })),
    row("Forget everything", "Removes every note from this PC.", button("Forget", { kind: "danger", disabled: !notes.text && !declined.length, onClick: () => { Object.assign(app.state, { draft: null, noteError: "" }); app.api.forget(); } })));
}

const TRAY = "Caret waits in the tray, next to the clock. Closing the window keeps it running. To stop it, right-click the tray icon and choose Quit.";

function startupRow(app) {
  return row("Start with Windows", TRAY, toggle("Start with Windows", app.state.startup, (value) => app.api.set_startup(value), "startup"));
}

// Shows a shortcut and changes it. What is being pressed lives in App.state, so a redraw in the middle loses nothing.
function keyRecorder(app, name) {
  const { recording, keyNote, settings, keyDefaults } = app.state;
  const mine = recording?.name === name && recording, keys = settings[name];
  const note = mine ? { text: mine.note } : keyNote?.name === name ? keyNote : {};
  return h("div", { class: "key-picker" },
    h("div", { class: "key-line" },
      !mine && keys !== keyDefaults[name] && button("Reset", { onClick: () => app.api.reset_keys(name), focusKey: `reset-${name}` }),
      h("button", { type: "button", class: `keys${mine ? " is-recording" : ""}`, "data-key": name, "aria-label": mine ? null : `Change shortcut, now ${keys}`, onclick: () => recordKeys(app, name) },
        !mine ? shortcut(keys) : mine.held.length ? [shortcut(mine.held.join("+")), h("span", null, "+ …")] : h("span", null, "Press the new keys"))),
    mine && !note.text ? h("p", { class: "key-note", role: "status" }, "Hold Ctrl, Alt or Shift, then press another key. Esc cancels.")
      : note.text && h("p", { class: `key-note${note.bad ? " is-bad" : ""}`, role: "status" }, note.text));
}

function recordKeys(app, name) {
  const mine = { name, held: [], note: "" }, off = new AbortController();
  const listen = (kind, work) => window.addEventListener(kind, (event) => app.state.recording === mine ? work(event) : off.abort(), { capture: true, signal: off.signal });
  const show = (changes) => { Object.assign(mine, changes); app.render(); };
  const paused = app.api.pause_keys();
  const end = (then, text = "") => { off.abort(); app.set({ recording: null, keyNote: { name, text, bad: true } }); paused.then(then); };
  const cancel = (text) => end(() => app.api.resume_keys(), text);
  const held = (event) => [event.ctrlKey && "ctrl", event.altKey && "alt", event.shiftKey && "shift", event.metaKey && "win"].filter(Boolean);
  app.set({ recording: mine, keyNote: null });
  listen("keydown", (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (event.repeat) return;
    const keys = held(event);
    if (["Control", "Alt", "AltGraph", "Shift", "Meta"].includes(event.key)) show({ held: keys, note: "" });
    else if (event.key === "Escape" && !keys.length) cancel();
    else end(() => app.api.record_keys(name, keys, event.keyCode));  // in WebView2 this is Windows' own number for the key
  });
  listen("keyup", (event) => {
    event.preventDefault();
    const keys = held(event), alone = mine.held.length > 0 && !keys.length;
    show({ held: keys, note: alone ? "Only the held keys arrived. Press another key with them. If you did, another app uses that shortcut, so try a different one." : mine.note });
  });
  listen("blur", (event) => { if (event.target === window) cancel(mine.held.length ? "Another app opened when you pressed that, so it may use that shortcut. Try a different one." : ""); });
  listen("click", () => cancel());
}

function setupWindow(app) {
  const { state } = app;
  const point = (iconName, title, detail) => h("li", null, h("span", { class: "point-icon" }, icon(iconName, 20)), h("div", null, h("strong", null, title), h("span", null, detail)));
  const finish = (request) => { app.setting("ready", true); app.render(); if (request) app.api.run(request); };
  const download = () => { app.set({ job: { title: "Getting ready to download" }, jobError: "" }); app.api.install(); };
  const intro = () => [h("h1", null, "Tell Caret what to do, and it works in your apps"),
    h("ul", { class: "points" },
      point("chip", "Runs on this PC", "The AI models work here, with no account and no key."),
      point("shield", "You stay in charge", "Caret asks before it sends, buys, deletes or installs anything."),
      point("stop", "Stop at any time", ["Press ", shortcut(state.settings.stop_keys), " from any app. That also puts Caret away."]),
      point("download", "One download", "The AI models are about 7 GB. The first time you use the mic, Caret also downloads a speech model."),
      point("search", "Looks up what it doesn't know", ["Caret searches online with Parallel for names it doesn't know, and for how to do things in an app. Parallel sees those words and your IP address. ",
        h("label", { class: "check" }, h("input", { type: "checkbox", checked: state.settings.web_help !== "off", "data-key": "setup-web", onchange: (event) => app.setting("web_help", event.target.checked ? "parallel" : "off") }), "Allow this")])),
    jobNotice(app),
    h("div", { class: "setup-actions" }, button(state.jobError ? "Try again" : "Download and set up", { kind: "primary", onClick: download, focusKey: "setup-next" }))];
  const next = async () => { if (await saveNotes(app)) app.set({ chosen: true }); };
  const remember = () => [h("h1", null, "What should Caret remember?"),
    h("p", null, `Write notes for next time, one per line, or click an example. Caret also keeps useful findings, such as which calendar you use. You can change this later in Settings${state.installed ? "." : ", and the download carries on meanwhile."}`),
    h("div", { class: "panel" }, memoryBox(app, true)),
    jobNotice(app),
    h("div", { class: "setup-actions" }, button("Skip", { onClick: () => app.set({ chosen: true, draft: null, noteError: "" }), focusKey: "setup-skip" }), button("Continue", { kind: "primary", onClick: next, focusKey: "setup-next" }))];
  const waiting = () => [h("h1", null, "Almost ready"), h("p", null, "Caret starts when the download finishes. You can close this window, and it carries on."), jobNotice(app)];
  const ready = () => [h("h1", null, "Caret is ready"),
    h("p", null, "Press this from any app to open it, then type or speak. Click it to choose another."),
    keyNotice(app),
    h("div", { class: "big-keys" }, keyRecorder(app, "open_keys")),
    h("p", null, state.card ? `It will use your ${state.card}, and the processor when the card is busy.` : "It will use your processor, so some decisions can take several seconds."),
    h("div", { class: "panel" }, startupRow(app)),
    h("div", { class: "panel sample" }, icon("arrow"), h("span", null, state.suggestions[0])),
    h("div", { class: "setup-actions" }, button("Finish", { onClick: () => finish() }), button("Try this task", { kind: "primary", onClick: () => finish(state.suggestions[0]), focusKey: "setup-next" }))];
  const body = !state.installed && !state.job ? intro : !state.chosen ? remember : state.installed ? ready : waiting;
  return h("main", { class: "setup" }, h("div", { class: "setup-top" }, logo(40)), h("div", { class: "setup-body" }, body()));
}
