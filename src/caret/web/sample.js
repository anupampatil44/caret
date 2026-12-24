// Made-up data for the design preview. Nothing here is a real result.
"use strict";

const notepadText = `window: Untitled - Notepad
1 Document "Text editor" (empty)
2 MenuItem "File"
3 MenuItem "Edit"
4 MenuItem "View"
5 Button "Settings"`;

const SAMPLE_RUNS = [
  { id: "r1", task: "Save my meeting notes to the Projects folder", apps: ["Notepad", "File Explorer"], when: "Today, 4:12 PM", duration: "0:24", cost: "Free", status: "done", mode: "private",
    steps: [
      { title: "Opened Notepad", app: "Notepad", at: "0:01", text: notepadText },
      { title: "Typed your notes", app: "Notepad", at: "0:06", text: notepadText },
      { title: "Chose File, then Save as", app: "Notepad", at: "0:13", text: "window: *Untitled - Notepad\n1 MenuItem \"New tab\"\n2 MenuItem \"Open\"\n3 MenuItem \"Save\"\n4 MenuItem \"Save as\"" },
      { title: "Saved to Projects", app: "File Explorer", at: "0:22", text: "window: Save as\n1 Edit \"File name:\" = \"Meeting notes\"\n2 ComboBox \"Save as type:\"\n3 Button \"Save\"\n4 Button \"Cancel\"" },
    ] },
  { id: "r2", task: "Reply to Priya that Thursday at 2 works", apps: ["Outlook"], when: "Today, 2:40 PM", duration: "0:41", cost: "$0.03", status: "done", mode: "gemini", note: "Used one screenshot",
    steps: [
      { title: "Opened Priya's message", app: "Outlook", at: "0:04", size: "3.1 KB", text: "window: Inbox - Outlook\n1 ListItem \"Priya N. Design review, Thursday?\"\n2 ListItem \"Facilities. Parking update\"\n3 Button \"Reply\"", print: "9f2c 41ab 7e60" },
      { title: "Looked at the screen", app: "Outlook", at: "0:12", size: "212 KB", image: true, why: "the reply box didn't show up as text.", text: "window: Design review, Thursday? - Outlook\n(3 usable controls found)", print: "c07d 18fe 52b9" },
      { title: "Wrote the reply", app: "Outlook", at: "0:24", size: "3.4 KB", text: "changed: Document \"Message body\" = \"Hi Priya, Thursday at 2 works for me.\"", print: "31e8 aa04 c6d7" },
      { title: "Sent the message", app: "Outlook", at: "0:38", size: "2.9 KB", approved: true, text: "changed: Button \"Send\" is ready", print: "7b15 f3c2 09aa" },
    ] },
  { id: "r3", task: "Find the cheapest flight to Denver on May 3", apps: ["Chrome"], when: "Yesterday, 6:05 PM", duration: "1:52", cost: "$0.09", status: "stopped", mode: "gemini", note: "You stopped this",
    steps: [{ title: "Opened a flight search", app: "Chrome", at: "0:05", size: "6.2 KB", text: "window: Flights - Google Chrome\n1 Edit \"Where from?\"\n2 Edit \"Where to?\"\n3 Button \"Search\"", print: "e41a 0c77 b2d3" }] },
  { id: "r4", task: "Turn on night light", apps: ["Settings"], when: "Yesterday, 9:30 PM", duration: "0:08", cost: "Free", status: "done", mode: "private",
    steps: [{ title: "Switched on Night light", app: "Settings", at: "0:07", text: "window: Settings\n1 Button \"Night light\" off\n2 Slider \"Brightness\"" }] },
  { id: "r5", task: "Recolor the logo in my drawing", apps: ["Paint"], when: "Monday, 11:18 AM", duration: "0:19", cost: "Free", status: "failed", mode: "private", note: "This task needs a screenshot",
    steps: [{ title: "Opened the drawing", app: "Paint", at: "0:03", text: "window: logo.png - Paint\n1 Button \"Fill\"\n2 Button \"Color 1\"" }] },
];

const SAMPLE = {
  mode: "private", offline: false, loading: false, error: false, hasKey: true, spent: "$0.12",
  suggestions: ["Open Notepad and write a shopping list", "Turn on dark mode in Windows", "Rename the newest file in Downloads"],
  runs: SAMPLE_RUNS,
  permissions: [
    { id: "notepad", name: "Notepad", detail: "Used today", value: "allow" },
    { id: "outlook", name: "Outlook", detail: "Used today", value: "ask" },
    { id: "chrome", name: "Chrome", detail: "Used yesterday", value: "allow" },
    { id: "explorer", name: "File Explorer", detail: "Used today", value: "allow" },
    { id: "slack", name: "Slack", detail: "Never used", value: "never" },
    { id: "passwords", name: "Password managers", detail: "Blocked by default", value: "never" },
  ],
  settings: { theme: "system", startup: true, approvals: "risky", steps: "40", spend: "0.25", shots: "auto", keepContent: false, strict: false },
  current: {
    id: "r2", task: "Reply to Priya that Thursday at 2 works", app: "Outlook", status: "working", seconds: 14,
    steps: ["Opened Outlook", "Found Priya's message", "Writing the reply"],
    result: "Reply sent to Priya", sent: "Nothing went to an AI service.",
    problem: "I couldn't find the reply box", advice: "It isn't readable as text. Gemini can look at the screen instead.",
    approval: { title: "Send this email?", confirm: "Send", facts: [["To", "Priya N."], ["Subject", "Re: Design review, Thursday?"], ["Message", "Hi Priya, Thursday at 2 works for me. See you then."]] },
  },
};

(function startPreview() {
  const query = new URLSearchParams(location.search);
  const tell = (message) => parent.postMessage({ caret: true, ...message }, "*");
  const show = (screen) => tell({ screen });
  const say = (text) => tell({ toast: text });

  const state = structuredClone(SAMPLE);
  state.settings.theme = query.get("theme") || "system";
  state.mode = query.get("mode") || "private";
  state.page = query.get("page") || "home";
  state.setupStep = Number(query.get("step") || 0);
  state.current.status = query.get("status") || "working";
  state.expanded = query.has("expanded");
  if (state.mode === "gemini") state.current.sent = "Only text went to Google.";
  const data = query.get("data");
  if (data === "empty") Object.assign(state, { runs: [], permissions: [], hasKey: false });
  if (data === "loading") state.loading = true;
  if (data === "error") state.error = true;
  if (data === "offline") state.offline = true;

  // Unknown calls only say what the real app would do.
  const api = new Proxy({
    resize: (height) => tell({ height }),
    showBar: () => show("bar"),
    hideBar: () => say("The bar closes and your app gets the keyboard back."),
    run: () => show("running"),
    stop: () => show("stopped"),
    decide: (allowed) => show(allowed ? "done" : "stopped"),
    openRun: () => show("run"),
    dismiss: () => show("home"),
    finishSetup: () => show("home"),
    retryWithGemini: () => say("Caret asks you to confirm, then continues with Gemini."),
    saveKey: () => App.set({ setupStep: 2 }),
    reload: () => say("Caret tries again."),
    saveSetting: () => {},
    setPermission: () => {},
  }, { get: (target, name) => target[name] || (() => say("This works once the real app is connected.")) });

  App.start(api, state, query.get("view") || "main");

  if (state.current.status === "working" && query.get("view") === "pill" && query.has("play")) {
    setTimeout(() => show("approval"), 3500);
  }
})();
