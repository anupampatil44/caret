# How Caret works

This page follows one request from the moment you press Enter until it's done, and names the code behind each part. All files are in [`src/caret`](../src/caret).

The main idea: **the AI models only suggest, and ordinary code decides.** That code chooses what is allowed, asks you when it should, does the work, and checks the result.

## One request, start to finish

The request is `open Notepad, write buy milk and save it as shopping`.

**1. You press `Alt+Shift+Space`.** Caret remembers which window you were in and shows the bar. It also starts loading the models while you type, so they're ready if they're needed. *(`app.py`)*

**2. Caret looks for a wording it knows.** It splits the request at the commas and "and", and finds three parts it already understands: open an app, write some text, save under a name. So this request needs no AI at all. *(`agent.py`, `actions.py`)*

**3. It opens Notepad** and waits for its window, for up to 12 seconds. *(`actions.py`, `screen.py`)*

**4. It checks that it may use Notepad.** The first time, you see **Let Caret use Notepad?** with *Allow once*, *Always allow* and *No*. Some apps are never allowed, whatever you choose. In [super user mode](privacy-and-safety.md#super-user-mode), this question and the approvals below are skipped. *(`agent.py`, `store.py`)*

**5. It types.** If Notepad reopened an old note, Caret starts a new tab instead of adding to it. It checks that the words really came from you, types them with real key presses, reads them back, and tries once more, slower, if a letter went wrong. If another window comes to the front, it stops typing. *(`hands.py`)*

**6. It saves.** Caret refuses if Documents already has something with that name. Otherwise it opens Notepad's own Save window, enters the full path, and then checks that the file is really there. *(`agent.py`)*

**7. It tells you and writes it down.** The card says what happened, and **Activity** keeps the request, each step and how long it took. *(`app.py`, `store.py`)*

You can press `Alt+Shift+Backspace` at any point. Caret checks for that between actions, after each answer from a model, and while it waits for a window. An action that has already started, such as typing a line or moving a file, finishes first.

## When it does need a model

There are two, and they do different jobs.

| | Language model | Decision model |
| --- | --- | --- |
| **Job** | Turns loose wording into steps, and words Caret's questions | Chooses which button or field to use, and matches everyday words to a Windows setting |
| **Example** | `jot down buy milk` becomes `open Notepad`, `write buy milk` | Picks **Reply** from the controls in your mail app |
| **What it sees** | Your request and the names of your installed apps | Your request, the window's title and the controls in it |
| **What it returns** | A short list of steps | One choice from the list it was given |
| **Code** | `planner.py` | `picker.py` |

Both run on your PC with [llama.cpp](https://github.com/ggml-org/llama.cpp), in a separate process that only Caret can talk to. *(`runtime.py`, `models.py`)*

### Checking the steps

The language model can be wrong, so its steps are thrown away if they:

- add an action you didn't ask for, such as deleting or sending;
- leave out one you did ask for;
- mention a file, number or address that isn't in your request;
- repeat themselves, or swap the two names in a rename.

Caret then asks what you meant. When it had to interpret a short request, and the result would change a file or a Windows setting, an approval says it's Caret's best guess. Opening things doesn't need one, because opening the wrong app does no harm.

### Choosing what to click

Caret reads the window through Windows' accessibility interface, the one screen readers use. It gets a list such as `Button "Reply"` or `Edit "Subject"`. It takes no pictures of your screen.

If you name a control exactly, as in `click Reply`, no model is used. Otherwise the decision model answers three short questions: is the request clear, is the right control on this screen, and which one is it? It can only pick from the list, so it can't invent a button. Caret then checks that the control hasn't changed, and asks you first if its name suggests a risk, such as **Send** or **Pay**.

Some steps need several actions. After each one, Caret reads the window again and decides what comes next. It asks you what to do when:

- nothing it tried changed what's on screen;
- one step has taken 12 actions or 2 minutes.

The card says what was done and what wasn't. You can let it try again, open a web search that shows how, or stop there.

### Drawing in Paint

`draw a duck` opens Paint and draws with the mouse. Caret has 18 pictures built in: duck, cat, dog, house, tree, sun, car, fish, flower, smiley, boat, snowman, person, star, heart, circle, square and triangle. For anything else the language model describes the shapes, and **the result is rough**. Caret only draws on an empty picture. Moving the mouse or switching windows stops it. *(`drawing.py`)*

## When it doesn't understand

The request is `open davinci`, and no app or site on this PC has that name.

1. **Is the word safe to send?** `lookup.py` allows only a short name, and blocks anything that looks like a file, an address, a number or something private. The [full rules](privacy-and-safety.md#web-help) are on the privacy page.
2. **One search.** Caret sends that one word to Parallel, or to Google if you chose it, and shows **Searching the web for “davinci”**.
3. **One question.** The language model reads the results and suggests a question with up to three answers.
4. **Checks.** Answers based on the web may only open or search for something. An answer containing an address or file you didn't write is dropped.
5. **You choose.** You can pick an answer or type your own. Typing `gmail` after `open my email in chrome` opens Gmail in Chrome, and typing a new request replaces the old one. Your answer then runs like any other step, with the same checks and approvals, because saying what you meant isn't permission. If you describe the name instead, as in `the video editor`, Caret looks up `davinci video editor` the same way and asks once more. It never asks more than twice, so it can't go round in circles, and it opens your browser only when you choose or ask for a search.

![Caret asking what you meant by davinci](images/question.png)

If the word can't be sent, or web help is off, Caret asks what you meant without searching.

## Learning what you prefer

If you say `open youtube in edge` and Edge isn't your usual browser, Caret offers to always use it. It works the same way when you explain what "my journal" means. Nothing is saved unless you choose **Always**. A **No** is remembered too, so you aren't asked again. Preferences are never learned from an answer that came from the web.

## Files

| File | What it does |
| --- | --- |
| `__main__.py` | Starts the app, or runs one request from a terminal |
| `app.py` | Windows, shortcuts, tray icon, and everything the pages can ask for |
| `web/` | The pages: plain HTML, CSS and JavaScript, with nothing loaded from the internet |
| `agent.py` | Carries out a request: steps, permissions, approvals, questions, clicking and typing |
| `actions.py` | Direct actions for files, folders, apps, websites, sound and Windows settings |
| `planner.py` | Instructions for the language model, and the checks on its answers |
| `picker.py` | Questions for the decision model |
| `lookup.py` | Web help: what may be sent, and the search |
| `apps.py` | Finds installed apps, and the ones you prefer |
| `screen.py` | Reads windows and controls. It never clicks |
| `hands.py` | Clicks, types and draws |
| `drawing.py` | The built-in pictures, and the checks on ones the language model describes |
| `models.py` | Finds, downloads and checks models |
| `account.py` | Keeps the Hugging Face token, for models with terms to accept |
| `runtime.py` | Runs the models on the graphics card or processor |
| `store.py` | Settings, permissions, preferences and history |

## Next

- [Privacy and safety](privacy-and-safety.md)
- [Models and benchmarks](models-and-benchmarks.md)
- [Contributing](../CONTRIBUTING.md)
