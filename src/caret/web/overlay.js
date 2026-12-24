// The two floating surfaces: the command bar and the running pill.
"use strict";

function commandBar(app) {
  const { state } = app;
  let query = "";
  let active = 0;
  let items = [];

  const list = h("div", { class: "bar-list", id: "bar-list", role: "listbox", "aria-label": "Suggestions and recent tasks" });
  const input = h("input", {
    class: "bar-input", type: "text", placeholder: "What should Caret do?", "aria-label": "Task",
    role: "combobox", "aria-expanded": "true", "aria-controls": "bar-list", autocomplete: "off", spellcheck: "false", "data-key": "bar-input",
    oninput: () => { query = input.value; active = 0; draw(); },
    onkeydown: (event) => {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (!items.length) return;
        active = (active + (event.key === "ArrowDown" ? 1 : items.length - 1)) % items.length;
        draw();
      } else if (event.key === "Enter") {
        event.preventDefault();
        run(items[active] ? items[active].text : query);
      } else if (event.key === "Escape") {
        app.api.hideBar();
      }
    },
  });

  function run(text) {
    if (text.trim()) app.api.run(text.trim());
  }

  function draw() {
    const wanted = query.trim().toLowerCase();
    const matches = (text) => text.toLowerCase().includes(wanted);
    const typed = wanted ? [{ group: "Run", text: query.trim(), iconName: "arrow" }] : [];
    items = [
      ...typed,
      ...state.suggestions.filter(matches).slice(0, 3).map((text) => ({ group: "Suggestions", text, iconName: "arrow" })),
      ...state.runs.map((run) => run.task).filter(matches).slice(0, 3).map((text) => ({ group: "Recent", text, iconName: "clock" })),
    ];
    let lastGroup = "";
    list.replaceChildren(...items.flatMap((item, index) => {
      const heading = item.group !== lastGroup && item.group !== "Run" ? h("div", { class: "bar-heading", role: "presentation" }, item.group) : null;
      lastGroup = item.group;
      const option = h("div", {
        class: `bar-item${index === active ? " is-active" : ""}`, role: "option", id: `bar-${index}`, "aria-selected": String(index === active),
        onmousemove: () => { if (active !== index) { active = index; draw(); } },
        onmousedown: (event) => { event.preventDefault(); run(item.text); },
      }, icon(item.iconName, 16), h("span", { class: "bar-item-text" }, item.text), index === active && h("kbd", null, "Enter"));
      return heading ? [heading, option] : [option];
    }));
    input.setAttribute("aria-activedescendant", items.length ? `bar-${active}` : "");
    app.resized();
  }

  const offlineCloud = state.offline && state.mode === "gemini";
  const footer = offlineCloud
    ? notice("warn", "offline", "You're offline", "Gemini needs a connection. Private mode still works.",
        button("Use Private", { onClick: () => app.set({ mode: "private" }) }))
    : h("div", { class: "bar-footer" },
        h("span", null, state.mode === "private" ? "The AI runs on this PC. Nothing goes to an AI service." : "Window text goes to Google while a task runs."),
        h("span", { class: "bar-keys" }, h("kbd", null, "Esc"), "to close"));

  draw();
  queueMicrotask(() => input.focus());
  return h("main", { class: "surface bar" },
    h("div", { class: "bar-top" }, logo(28), input, modeBadge(state.mode)), list, footer);
}

function runningPill(app) {
  const { state } = app;
  const { current } = state;
  const steps = h("ol", { class: "pill-steps" }, current.steps.map((step, index) =>
    h("li", { class: index === current.steps.length - 1 && current.status === "working" ? "is-now" : "" },
      icon(index === current.steps.length - 1 && current.status === "working" ? "chevronRight" : "check", 14), h("span", null, step))));

  const expand = iconButton(state.expanded ? "chevronUp" : "chevronDown", state.expanded ? "Hide steps" : "Show steps",
    () => app.set({ expanded: !state.expanded }), { "aria-expanded": String(state.expanded), "data-key": "pill-expand" });
  const clock = h("span", { class: "pill-time", "data-clock": "" }, elapsed(current.seconds));

  if (current.status === "approval") return approvalCard(app, clock);

  const looks = {
    working: { mark: h("span", { class: "spinner" }), title: current.steps.at(-1), detail: `Step ${current.steps.length} in ${current.app}` },
    done: { mark: h("span", { class: "mark mark-done" }, icon("check", 16)), title: current.result, detail: `${current.steps.length} steps. ${current.sent}` },
    failed: { mark: h("span", { class: "mark mark-failed" }, icon("alert", 16)), title: current.problem, detail: current.advice },
    stopped: { mark: h("span", { class: "mark" }, icon("stop", 16)), title: "Stopped", detail: `Nothing more will happen. ${current.steps.length} steps were completed.` },
  };
  const look = looks[current.status];
  const actions = {
    working: [clock, expand, button("Stop", { kind: "stop", iconName: "stop", onClick: () => app.api.stop(), focusKey: "pill-stop", title: "Ctrl+Alt+Esc" })],
    done: [expand, button("Details", { onClick: () => app.api.openRun(current.id) }), iconButton("close", "Close", () => app.api.dismiss())],
    failed: [expand, iconButton("close", "Close", () => app.api.dismiss())],
    failedFoot: [state.mode === "private" ? button("Try with Gemini", { onClick: () => app.api.retryWithGemini() }) : button("Try again", { onClick: () => app.api.run(current.task) })],
    stopped: [expand, button("Details", { onClick: () => app.api.openRun(current.id) }), iconButton("close", "Close", () => app.api.dismiss())],
  };

  return h("main", { class: "surface pill" },
    h("div", { class: "pill-top" }, look.mark,
      h("div", { class: "pill-text", role: "status" }, h("div", { class: "pill-title" }, look.title), h("div", { class: "pill-detail" }, look.detail)),
      h("div", { class: "pill-actions" }, actions[current.status])),
    current.status === "failed" && h("div", { class: "pill-choice" }, actions.failedFoot),
    state.expanded && h("div", { class: "pill-more" }, steps,
      h("div", { class: "pill-foot" }, modeBadge(state.mode), h("span", null, current.task))));
}

function approvalCard(app, clock) {
  const { approval, app: appName } = app.state.current;
  return h("main", { class: "surface pill approval", role: "alertdialog", "aria-labelledby": "approval-title", "aria-describedby": "approval-facts" },
    h("div", { class: "approval-head" }, h("span", { class: "mark mark-ask" }, icon("shield", 16)),
      h("div", { class: "pill-text" }, h("div", { class: "pill-title", id: "approval-title" }, approval.title), h("div", { class: "pill-detail" }, `In ${appName}. Caret waits until you choose.`)), clock),
    h("dl", { class: "facts", id: "approval-facts" }, approval.facts.map(([name, value]) => [h("dt", null, name), h("dd", null, value)])),
    h("div", { class: "approval-foot" }, modeBadge(app.state.mode),
      h("div", { class: "approval-actions" },
        button("Deny", { onClick: () => app.api.decide(false), focusKey: "deny" }),
        button(approval.confirm, { kind: "primary", onClick: () => app.api.decide(true), focusKey: "allow" }))));
}
