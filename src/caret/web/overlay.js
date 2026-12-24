// The floating window: the command bar, then the running pill.
"use strict";

function commandBar(app) {
  const { state } = app;
  let query = "";
  let active = 0;
  let items = [];

  const list = h("div", { class: "bar-list", id: "bar-list", role: "listbox", "aria-label": "Recent tasks and examples" });
  const input = h("input", {
    class: "bar-input", type: "text", placeholder: "What should Caret do?", "aria-label": "Task", maxlength: "1000",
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
        if (items[active]) app.api.run(items[active].text);
      } else if (event.key === "Escape") {
        app.api.hide_bar();
      }
    },
  });

  function draw() {
    const wanted = query.trim().toLowerCase();
    const matches = (text) => text.toLowerCase().includes(wanted);
    const recent = [...new Set(state.runs.map((run) => run.task))].filter(matches).slice(0, 5);
    items = [
      ...(wanted ? [{ group: "Run", text: query.trim(), iconName: "arrow" }] : []),
      ...recent.map((text) => ({ group: "Recent", text, iconName: "clock" })),
      ...(state.runs.length ? [] : state.suggestions.filter(matches).map((text) => ({ group: "Examples", text, iconName: "arrow" }))),  // only until there are real requests to show
    ];
    let lastGroup = "";
    list.replaceChildren(...items.flatMap((item, index) => {
      const heading = item.group !== lastGroup && item.group !== "Run" ? [h("div", { class: "bar-heading", role: "presentation" }, item.group)] : [];
      lastGroup = item.group;
      return [...heading, h("div", {
        class: `bar-item${index === active ? " is-active" : ""}`, role: "option", id: `bar-${index}`, "aria-selected": String(index === active),
        onmousemove: () => { if (active !== index) { active = index; draw(); } },
        onmousedown: (event) => { event.preventDefault(); app.api.run(item.text); },
      }, icon(item.iconName, 16), h("span", { class: "bar-item-text" }, item.text), index === active && h("kbd", null, "Enter"))];
    }));
    input.setAttribute("aria-activedescendant", items.length ? `bar-${active}` : "");
    app.resized();
  }

  draw();
  queueMicrotask(() => input.focus());
  return h("main", { class: "surface bar" },
    h("div", { class: "bar-top" }, logo(28), input, superBadge(app), localBadge(app)), list,
    h("div", { class: "bar-footer" }, h("span", null, `${onlineNote(app)}.`), h("span", { class: "bar-keys" }, h("kbd", null, "Esc"), "to close")));
}

function runningPill(app) {
  const { state } = app;
  const { current } = state;
  const working = current.status === "working";
  const clock = h("span", { class: "pill-time", "data-clock": "" }, elapsed(current.seconds || Date.now() / 1000 - current.started));
  if (current.status === "asking") return askCard(app, clock);

  const last = current.steps.at(-1);
  const count = `${current.steps.length} ${current.steps.length === 1 ? "step" : "steps"}`;
  const looks = {
    working: { mark: h("span", { class: "spinner" }), title: state.stopping ? "Stopping…" : current.doing || (last ? last.title : "Getting ready…"), detail: current.task },
    done: { mark: h("span", { class: "mark mark-done" }, icon("check", 16)), title: current.message, detail: count },
    failed: { mark: h("span", { class: "mark mark-failed" }, icon("alert", 16)), title: "Caret couldn't finish", detail: current.message },
    stopped: { mark: h("span", { class: "mark" }, icon("stop", 16)), title: "Stopped", detail: `Nothing more will happen. Finished ${count}.` },
  };
  if (current.status === "done" && current.answer) looks.done = { mark: h("span", { class: "mark mark-done" }, icon("help", 16)), title: current.task, detail: "Read and answered on this PC" };
  const look = looks[current.status];
  const expand = current.steps.length > 0 && iconButton(state.expanded ? "chevronDown" : "chevronUp", state.expanded ? "Hide steps" : "Show steps",
    () => app.set({ expanded: !state.expanded }), { "aria-expanded": String(state.expanded), "data-key": "pill-expand" });
  const steps = h("ol", { class: "pill-steps" }, current.steps.map((step) => h("li", null, icon("check", 14), h("span", null, step.title))));

  return h("main", { class: "surface pill" },
    h("div", { class: "pill-top" }, look.mark,
      h("div", { class: "pill-text", role: "status" }, h("div", { class: "pill-title" }, look.title), h("div", { class: "pill-detail" }, look.detail)),
      h("div", { class: "pill-actions" }, working && clock, expand,
        working ? button("Stop", { kind: "stop", iconName: "stop", onClick: () => app.api.stop(), focusKey: "pill-stop", disabled: state.stopping })
          : iconButton("close", "Close", () => app.api.dismiss()))),
    !working && current.answer && h("p", { class: "pill-answer", role: "status", tabindex: "0" }, current.message),
    superStrip(app),
    !working && h("div", { class: "pill-choice" },
      current.undo && button("Undo", { onClick: () => app.api.undo() }),
      button("Details", { onClick: () => app.api.open_run(current.id) })),
    state.expanded && h("div", { class: "pill-more" }, steps));
}

function superStrip(app) {
  return app.state.settings.super_user && h("div", { class: "pill-super" }, superBadge(app), h("span", null, "Acts without asking first"),
    h("button", { type: "button", class: "link", onclick: () => app.api.set_super_user(false), "data-key": "super-off" }, "Turn off"));
}

function askCard(app, clock) {
  const { title, facts, answers, no, box } = app.state.current.ask;
  if (box) return questionCard(app, clock);
  const list = answers.length > 2 || answers.some(([, label]) => label.length > 20);  // long answers must be readable in full
  const refuse = button(no, { onClick: () => app.api.answer("no"), focusKey: "deny" });
  return h("main", { class: "surface pill", role: "alertdialog", "aria-labelledby": "ask-title", "aria-describedby": "ask-facts" },
    h("div", { class: "pill-top" }, h("span", { class: "mark mark-ask" }, icon("shield", 16)),
      h("div", { class: "pill-text" }, h("div", { class: "pill-title", id: "ask-title" }, title), h("div", { class: "pill-detail" }, "Caret waits until you choose.")), clock),
    superStrip(app),
    facts.length > 0 && h("dl", { class: "facts", id: "ask-facts" }, facts.map(([name, value]) => [h("dt", null, name), h("dd", null, value)])),
    h("div", { class: list ? "ask-foot is-list" : "ask-foot" },
      !list && refuse,
      answers.map(([value, label], index) => button(label, { kind: index === 0 && !list ? "primary" : "secondary", onClick: () => app.api.answer(value), focusKey: `answer-${index}` })), list && refuse));
}

// A question about what the user meant: answers to pick from, and a box for their own words.
function questionCard(app, clock) {
  const { ask } = app.state.current;
  const send = () => { if (input.value.trim()) app.api.type_answer(input.value); };
  const cancel = () => app.api.answer("no");
  const hint = ask.answers.length ? "Or type what you meant" : "Type what you meant";
  const input = h("input", {
    class: "ask-input", type: "text", placeholder: hint, "aria-label": hint, maxlength: "300", autocomplete: "off", "data-key": "ask-input", value: ask.draft || "",
    onpointerdown: () => { ask.guard = 0; app.api.take_keys(); },
    oninput: () => { ask.draft = input.value; },  // kept if the card is drawn again
    onkeydown: (event) => { if (event.key === "Enter" && !event.isComposing) send(); },
  });
  queueMicrotask(() => { if (document.activeElement === document.body) input.focus(); });
  return h("main", { class: "surface pill", role: "dialog", "aria-labelledby": "ask-title", onkeydown: (event) => { if (event.key === "Escape") cancel(); } },
    h("div", { class: "pill-top" }, h("span", { class: "mark mark-ask" }, icon("help", 16)),
      h("div", { class: "pill-text" }, h("div", { class: "pill-title", id: "ask-title" }, ask.title), h("div", { class: "pill-detail" }, "Caret waits for your answer.")), clock),
    ask.facts.length > 0 && h("dl", { class: "facts" }, ask.facts.map(([name, value]) => [h("dt", null, name), h("dd", null, value)])),
    h("div", { class: "ask-foot is-list" },
      ask.answers.length > 0 && h("div", { class: "ask-answers" }, ask.answers.map(([value, label], index) => button(label, { onClick: () => app.api.answer(value), focusKey: `answer-${index}` }))),
      h("div", { class: "ask-type" }, input, iconButton("arrow", "Send answer", send, { "data-key": "ask-send" })),
      h("div", { class: "ask-keys" }, h("span", { class: "with-keys" }, h("kbd", null, "Enter"), " to send"),
        h("span", { class: "without-keys" }, "Click the box or press ", shortcut(app.state.settings.open_keys), " to type"), button(ask.no, { onClick: cancel, focusKey: "deny" }))));
}
