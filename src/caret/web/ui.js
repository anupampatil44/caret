// Small helpers shared by every screen. Text from other apps is only ever added
// as text nodes, never as HTML, so a window title cannot inject markup.
"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";

const ICONS = {
  home: ["M3 10.5 12 3l9 7.5", "M5.5 9v11h13V9", "M10 20v-6h4v6"],
  activity: ["M4 6h16", "M4 12h16", "M4 18h10"],
  shield: ["M12 3l7.5 2.8v5.4c0 4.6-3.1 8-7.5 9.8-4.4-1.8-7.5-5.2-7.5-9.8V5.8z"],
  shieldCheck: ["M12 3l7.5 2.8v5.4c0 4.6-3.1 8-7.5 9.8-4.4-1.8-7.5-5.2-7.5-9.8V5.8z", "M8.8 12l2.3 2.3 4.2-4.6"],
  chip: ["M7 7h10v10H7z", "M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"],
  settings: ["M4 7h9M17 7h3M4 17h3M11 17h9", "M15 9.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z", "M9 19.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z"],
  search: ["M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z", "M15.5 15.5 20 20"],
  stop: ["M7 7h10v10H7z"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  close: ["M6 6l12 12M18 6 6 18"],
  alert: ["M12 4 2.8 19.5h18.4z", "M12 10v4.5", "M12 17v.2"],
  chevronDown: ["M6 9.5l6 6 6-6"],
  chevronUp: ["M6 14.5l6-6 6 6"],
  chevronRight: ["M9.5 6l6 6-6 6"],
  back: ["M14.5 6l-6 6 6 6"],
  clock: ["M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z", "M12 7.5V12l3 2"],
  export: ["M12 15V4", "M8 8l4-4 4 4", "M5 14v6h14v-6"],
  download: ["M12 4v11", "M8 11l4 4 4-4", "M5 19.5h14"],
  arrow: ["M5 12h14", "M13 6l6 6-6 6"],
  help: ["M8.7 9.2a3.4 3.4 0 1 1 5 3c-1.1.6-1.7 1.2-1.7 2.5", "M12 18.4v.2"],
  mic: ["M12 3.5a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0v-5a3 3 0 0 1 3-3z", "M6.5 11.5a5.5 5.5 0 0 0 11 0", "M12 17v3.5", "M9 20.5h6"],
  plus: ["M12 5v14", "M5 12h14"],
  info: ["M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z", "M12 11v5", "M12 7.8v.2"],
};

function icon(name, size = 18) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon");
  for (const d of ICONS[name] || []) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2).toLowerCase(), value);
    else if (key === "value" || key === "checked" || key === "disabled" || key === "selected") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function button(label, { kind = "secondary", iconName, onClick, disabled, title, focusKey } = {}) {
  return h("button", { type: "button", class: `btn btn-${kind}`, onclick: onClick, disabled, title, "data-key": focusKey },
    iconName && icon(iconName, 16), label);
}

function iconButton(name, label, onClick, extra = {}) {
  return h("button", { type: "button", class: "icon-btn", "aria-label": label, title: label, onclick: onClick, ...extra }, icon(name));
}

const SERVICES = { parallel: "Parallel", google: "Google" };

function onlineNote(app) {
  const service = SERVICES[app.state.settings.web_help];
  return service ? `Looks up what it doesn't know with ${service}` : "Web help is off";
}

function localBadge(app) {
  return h("span", { class: "badge", title: `The AI models run on this PC. ${onlineNote(app)}.` }, icon("chip", 14), "Local AI");
}

function superBadge(app) {
  return app.state.settings.super_user && h("span", { class: "badge badge-super", title: "Caret acts without asking you first." }, icon("alert", 14), "Super user");
}

const STATUS = {
  done: ["check", "Done"],
  failed: ["alert", "Failed"],
  stopped: ["stop", "Stopped"],
};

function statusTag(status) {
  const [name, label] = STATUS[status];
  return h("span", { class: `status status-${status}` }, icon(name, 14), label);
}

// Radio group drawn as one control. Arrow keys work because these are real radios.
function segmented(name, label, options, value, onChange) {
  return h("div", { class: "segmented", role: "radiogroup", "aria-label": label },
    options.map(([key, text]) => h("label", { class: `segment segment-${key}` },
      h("input", { type: "radio", name, value: key, checked: key === value, "data-key": `${name}-${key}`, onchange: () => onChange(key) }),
      h("span", null, text))));
}

function toggle(label, checked, onChange, key) {
  return h("label", { class: "switch" },
    h("input", { type: "checkbox", role: "switch", checked, "aria-label": label, "data-key": key, onchange: (event) => onChange(event.target.checked) }),
    h("span", { class: "switch-track" }));
}

function row(title, detail, control) {
  return h("div", { class: "row" },
    h("div", { class: "row-text" }, h("div", { class: "row-title" }, title), detail && h("div", { class: "row-detail" }, detail)),
    h("div", { class: "row-control" }, control));
}

function group(title, ...rows) {
  return h("section", { class: "group" }, title && h("h2", null, title), h("div", { class: "panel" }, rows));
}

function emptyState(iconName, title, detail, action) {
  return h("div", { class: "empty" }, h("div", { class: "empty-icon" }, icon(iconName, 26)), h("h2", null, title), h("p", null, detail), action);
}

function notice(kind, iconName, title, detail, action) {
  return h("div", { class: `notice notice-${kind}`, role: kind === "error" ? "alert" : "status" },
    icon(iconName, 18), h("div", { class: "notice-text" }, h("strong", null, title), h("span", null, detail)), action);
}

function logo(size = 28) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 32 32");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("class", "logo");
  svg.setAttribute("aria-hidden", "true");
  const box = document.createElementNS(SVG_NS, "rect");
  for (const [key, value] of Object.entries({ x: 1, y: 1, width: 30, height: 30, rx: 8 })) box.setAttribute(key, value);
  const mark = document.createElementNS(SVG_NS, "path");
  mark.setAttribute("d", "M9.5 17 16 10l6.5 7M11 22.5h10");
  svg.append(box, mark);
  return svg;
}

function elapsed(seconds) {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}
