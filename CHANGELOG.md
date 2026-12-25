# Changelog

## 1.2.0 (December 2026)

- Speak a request into the bar. The words appear as you talk, and a 2 second pause runs them. Speech is recognised on this PC.
- After a task, the card on the side stays, so you can ask for the next step there. **Clear** forgets that sitting.
- Bigger requests get a short thought on the card, and a question first when the request is unclear.
- After opening an app, Caret keeps the rest of the request as the job in that app.
- A menu can be used again after the screen changes.
- One step can take up to 80 actions or 10 minutes before Caret asks whether to carry on.
- An unknown name is looked up, then Caret suggests what it found. Yes, No, or a more specific steer answers that.
- If the needed control is in another open app, Caret switches there. After a step, it continues when the original goal is not finished.
- Before scrolling, typing or pressing keys, Caret brings that window forward and gives the page the keyboard.
- A misheard name is matched against apps and windows already on this PC before Caret asks.
- `go to the LinkedIn tab` switches to that open window or tab instead of opening it again.
- After a click, Caret stops when the place you asked for is open. A finished scroll or play is not repeated.
- If Page Down does not move the page, as on Spotify, Caret scrolls with the mouse wheel over the page.
- `go to home page` looks for Home on the screen, including by picture, instead of a text field.
- Stop ends the task and puts Caret away, from the Stop button or `Alt+Shift+Backspace`.
- Memory keeps useful findings, such as which calendar you use or that Spotify opens on the web. It is not a log of every task.

## 1.1.1 (December 2026)

- **Looks on your PC before the web.** `open my resume` now finds `Anupam_s_Resume.pdf`. Caret checks the open folder, your own folders, the window and a screenshot, and searches online only when none of them fit.
- **Listens to your answer.** `in downloads` or `the pdf one` is now used to find the file. It used to go back to the web, or open something else.
- Asks when several files fit, or when the only one is in another folder.
- Opens a file you point at in File Explorer, instead of only selecting it.
- Never searches the web for your Windows user name.

## 1.1.0 (December 2026)

- **Answers questions** about the window in front, such as `what am I looking at?` or `what does this error mean?`. Before, it tried to turn them into actions, and could even type your question into the app.
- **Handles vague messages,** such as `hmm`, `this isn't working` or `help`, with a written reply.
- **Looks at the window in every app you allow,** not only Paint. You can say `the yellow video`, `the one with the car` or `the gear icon`, and use icons that have no name. Screenshots stay on your PC and are never saved.
- `click` means one click. Caret used to carry on when it wasn't sure it had finished.
- Counts short titles too, so `the first video` is really the first one.
- `click the print button` no longer opens the printer settings.

## 1.0.0 (December 2026)

The first release.

### What it does

- Opens from any app with `Alt+Shift+Space`, and stops with `Alt+Shift+Backspace`. Both can be changed.
- Handles files, folders, apps, websites, sound and Windows settings directly, without clicking through menus.
- Clicks and types in other apps through Windows' accessibility interface, and carries on from what's already open.
- Turns loose wording and requests with several steps into actions, and checks those steps against what you asked.
- Draws in Paint, and adds to a drawing without covering it. This is the only place it takes screenshots.
- Asks a short question when it isn't sure what you mean. Pick an answer, or type your own.
- Suggests buttons that are on screen when it gets lost inside an app.
- Looks up names it doesn't know, and how to do things in an app, with Parallel, or with Google if you choose it. You can turn this off.
- Opens everyday things such as "my email in chrome" at once, and asks which service you use the first time.
- Remembers how you like things opened, from plain notes such as "My email is Gmail. Open it in Chrome." You write them, or agree to them.

### Staying in control

- Asks before it deletes, sends, buys, installs or signs in.
- Asks before using an app for the first time. You can also allow or block any installed app in advance.
- Has an optional super user mode that skips those questions, at your own risk. It's off by default.
- Never replaces files, deletes only to the Recycle Bin, and can undo renames, moves and copies.
- Never controls terminals, system tools or common password managers, and never types passwords.
- Keeps a history on your PC that you can search, export and delete.

### Models

- Runs OneJev 1.6 4B and Gemma 4 E2B on your PC with llama.cpp, using the graphics card when they fit.
- Can use other models from Hugging Face, with a preview before the download and a quick check after it.
- Can use models that ask you to accept terms first, with your own Hugging Face token. Windows Credential Manager keeps it.

### Known limits

- English only, and early: it makes mistakes.
- The installer isn't signed.
- Not tested on AMD or Intel graphics cards.
