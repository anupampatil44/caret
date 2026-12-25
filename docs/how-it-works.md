# How Caret works

This page follows one request from the moment you press Enter, or finish speaking, until it's done, and names the code behind each part. All files are in [`src/caret`](../src/caret).

The main idea: **the AI models only suggest, and ordinary code decides.** That code chooses what is allowed, asks you when it should, does the work, and checks the result. The click itself is a multiple-choice pick. OneJev, a local Jev model, chooses from the controls Windows reports. The language model plans and looks. It does not write the click.

## The parts

```mermaid
flowchart TB
  You(["You"]) --> App["<b>app.py</b> and web/<br/>the bar, windows, shortcuts and tray"]
  App --> Listen["<b>listen.py</b><br/>speech, on this PC"]
  Listen --> App
  App --> Agent["<b>agent.py</b><br/>runs the task: steps, permissions, approvals, questions"]

  subgraph Think["Suggests, and never acts"]
    Planner["<b>planner.py</b><br/>steps, questions and what to try next"]
    Picker["<b>picker.py</b><br/>which button or field to use"]
    Sight["<b>sight.py</b><br/>finds things in a screenshot"]
    Runtime["<b>runtime.py</b><br/>starts llama.cpp and talks to it"]
    Planner -->|language model| Runtime
    Picker -->|decision model| Runtime
    Sight -->|language model| Runtime
  end

  subgraph Do["Acts, and has no AI"]
    Actions["<b>actions.py</b><br/>files, apps, websites, settings"]
    Screen["<b>screen.py</b><br/>reads and pictures windows"]
    Hands["<b>hands.py</b><br/>clicks, types and draws"]
  end

  Agent --> Think
  Agent --> Do
  Agent --> Store["<b>store.py</b> and <b>memory.py</b><br/>settings, permissions, history and notes"]
  Agent -.->|"a name, or how to do something"| Lookup["<b>lookup.py</b><br/>web help, if it's on"]
```

Everything here runs on your PC. `agent.py` is the orchestrator, and it's ordinary Python: a model never calls a tool, starts a step or talks to the other model. It gets a question, gives an answer, and `agent.py` decides what to do with it.

## One request, start to finish

The request is `open Notepad, write buy milk and save it as shopping`.

**1. You press `Alt+Shift+Space`.** Caret remembers which window you were in and shows the bar above the taskbar. You can type, or use the mic. The mic button turns listening on or off and remembers that. The words go in the bar, and Enter or a short pause runs them. After a task, the card on the side shows what happened and a short summary, and you can ask for the next step there. **Clear** forgets that sitting. It also starts loading the models while you type, so they're ready if they're needed. *(`app.py`, `listen.py`)*

**2. Caret looks for a wording it knows.** It splits the request at the commas and "and", and finds three parts it already understands: open an app, write some text, save under a name. So this request needs no AI at all. *(`agent.py`, `actions.py`)*

**3. It opens Notepad** and waits for its window, for up to 12 seconds. *(`actions.py`, `screen.py`)*

**4. It checks that it may use Notepad.** The first time, you see **Let Caret use Notepad?** with *Allow once*, *Always allow* and *No*. Some apps are never allowed, whatever you choose. In [super user mode](privacy-and-safety.md#super-user-mode), this question and the approvals below are skipped. *(`agent.py`, `store.py`)*

**5. It types.** Caret brings Notepad forward and gives it the keyboard, so you don't have to click into it first. If Notepad reopened an old note, Caret starts a new tab instead of adding to it. It checks that the words really came from you, types them with real key presses, reads them back, and tries once more, slower, if a letter went wrong. If another window comes to the front, it stops typing. *(`hands.py`)*

**6. It saves.** Caret refuses if Documents already has something with that name. Otherwise it opens Notepad's own Save window, enters the full path, and then checks that the file is really there. *(`agent.py`)*

**7. It tells you and writes it down.** The card on the side says what happened and a short summary, and you can ask for the next step there. **Activity** keeps the request, each step and how long it took. **Clear** forgets that sitting. *(`app.py`, `store.py`)*

You can press `Alt+Shift+Backspace` at any point. Caret checks for that between actions, after each answer from a model, and while it waits for a window. An action that has already started, such as typing a line or moving a file, finishes first. Stop then puts Caret away, so the PC is free again. If Page Down does not move a page, Caret scrolls with the mouse wheel over that page.

If you say `go to the LinkedIn tab`, Caret switches to that open window instead of opening it again. A misheard name is matched against apps and windows already on this PC before Caret asks.

## When it does need a model

There are two, and they do different jobs.

| | Language model | Decision model |
| --- | --- | --- |
| **Job** | Turns loose wording into steps, words Caret's questions, suggests what to try next in an app, looks at screenshots, answers questions, and makes up drawings | OneJev, a local Jev model. Chooses which button or field to use, says when a step is finished, and matches everyday words to a Windows setting |
| **Example** | `jot down buy milk` becomes `open Notepad`, `write buy milk` | Picks **Reply** from the controls in your mail app |
| **What it sees** | Your request and the one before it, any hints, the window's title, the names of your installed apps, the controls when it suggests one, and a screenshot of the window in front whenever it plans, chooses the next step, looks for something, answers a question or summarizes | Your request, the window's title and the controls in it |
| **What it returns** | A short list of steps, or a suggestion | One choice from the list it was given |
| **Code** | `planner.py` | `picker.py` |

Both run on your PC with [llama.cpp](https://github.com/ggml-org/llama.cpp), in a separate process that only Caret can talk to. *(`runtime.py`, `models.py`)*

### Why not one model for both?

A language model answers by writing, so it can write about a button that doesn't exist. The decision model answers with one letter. For each question, Caret sends the task, the window and a lettered list, and reads the probability of every letter:

```text
Question: Which control should be used next to carry out the task?
Options:
A. Button "Reply"
B. Button "Archive"
C. Edit "Search mail"
D. none of these controls helps
E. stop and ask the user
```

The likeliest letter wins. If that's one of the last two, Caret doesn't click. A window with more than 20 controls is split into groups, and the best of each group meet in a final.

The language model gets a different kind of limit: llama.cpp makes it answer in a fixed JSON shape, so Caret always receives a list of steps and not a chatty paragraph. The shape says nothing about whether the steps are right, which is why they're checked next.

### Checking the steps

The language model can be wrong, so its steps are thrown away if they:

- add an action you didn't ask for, such as deleting or sending;
- leave out one you did ask for;
- mention a file, number or address that isn't in your request;
- repeat themselves, or swap the two names in a rename;
- end at an empty browser or search page when you asked for something more.

Caret then asks what you meant. When it had to interpret a short request, and the result would change a file or a Windows setting, an approval says it's Caret's best guess. Opening things doesn't need one, because opening the wrong app does no harm.

### Choosing what to click

Caret reads the window through Windows' accessibility interface, the one screen readers use. It gets a list such as `Button "Reply"` or `Edit "Subject"`, and where each one is.

If you name a control exactly, as in `click Reply`, or count it, as in `open the first video`, no model is used. Otherwise the decision model answers three short questions: is the request clear, is the right control on this screen, and which one is it? It can only pick from the list, so it can't invent a button. Caret then checks that the control hasn't changed, and asks you first if its name suggests a risk, such as **Send** or **Pay**.

**It also looks.** Unless you named or counted the control, the language model gets a picture of the window too, with a number on every control, and says which number fits. *(`sight.py`)*

- **Why numbers?** Asked to point at things in a test picture, the model was right 10 times out of 19. Asked for a number, with the names listed as well, it got 18 of 20. The two misses were counting, which code now does.
- **Icons without a name** are shown to it one at a time, and it says what each one is. That worked for 12 of 12 test icons. All together in one picture, it mixed them up.
- **Who wins?** If you described how something looks, as in `the yellow one`, the picture does. Otherwise the decision model does, and what the picture suggested is offered if you have to be asked.
- **If it sees nothing that fits,** Caret asks instead of guessing. An icon without a name gets a second look before it's clicked.

These tests used made-up pages, and the code was adjusted after seeing the mistakes, so expect real apps to be harder.

**When it can't tell which control you mean,** it doesn't leave you to work out the name. If every word is an everyday one, it first [searches for how to do it](#when-it-doesnt-understand). Then the language model picks up to three controls from the ones on screen, or says that none of them help, and you choose. Caret starts with your choice and carries on until the step is done.

Some steps need several actions. After each one, Caret reads the window again. The decision model says whether the step is finished, and if it isn't, the language model suggests what to try next. If that goes nowhere, the decision model gets one try. Caret asks you what to do when:

- nothing it tried changed what's on screen;
- one step has taken 80 actions or 10 minutes.

The card says what was done and what wasn't, and may suggest a control to try. You can pick it, let Caret try again, open a web search that shows how, or stop there.

### Answering questions

`what am I looking at?`, `when is my appointment?` and `this isn't working` get a written answer. Caret reads the text in the window, takes a picture of it, and gives both to the language model. *(`planner.py`, `screen.py`)*

- **Nothing is clicked or typed.** If the answer isn't there, Caret may open an app or search the web, as with `who won the world cup`. It doesn't search for anything about "my" or "this".
- **A vague message** such as `hmm` or `fix it` means "look at this". Caret looks for an error or something missing, and says what to try. If nothing looks wrong, it asks what you were trying to do.
- **`hi`, `help` and `what can you do`** are answered without a model.

### Drawing in Paint

`draw a duck` opens Paint and draws with the mouse. Caret has 19 pictures built in: duck, cat, dog, house, tree, sun, car, traffic light, fish, flower, smiley, boat, snowman, person, star, heart, circle, square and triangle. It can put several side by side, as in `draw a car at a traffic signal`. For anything else the language model describes the shapes, and **the result is rough**. Moving the mouse or switching windows stops it. *(`drawing.py`)*

Caret takes a screenshot of the canvas to find an empty part, and draws there. If you ask it to `add more detail`, the language model looks at the screenshot and suggests what to add. Screenshots stay in memory, and are never saved or sent. *(`screen.py`, `runtime.py`)*

## When it doesn't understand

The request is `open davinci`, and no app or site on this PC has that name.

1. **Is the word safe to send?** `lookup.py` allows only a short name, and blocks anything that looks like a file, an address, a number or something private. The [full rules](privacy-and-safety.md#web-help) are on the privacy page.
2. **This PC first.** Caret looks for that word in the folder you have open, in your Desktop, Documents, Downloads, Pictures, Music and Videos folders, and in the window in front, then takes a screenshot of that window. A single match in the open folder opens. Otherwise it shows you what might fit and asks. After a screenshot, both models have to agree before it asks, or `open davinci` gets you "Do you mean **Close**?".
3. **One search.** If nothing fits, Caret sends that one word to Parallel, or to Google if you chose it, and shows **Searching the web for “davinci”**.
4. **One question.** The language model reads the results and suggests a question with up to three answers.
5. **Checks.** Answers based on the web may only open or search for something. An answer containing an address or file you didn't write is dropped.
6. **You choose.** You can pick an answer or type your own. Typing `gmail` after `open my email in chrome` opens Gmail in Chrome, and typing a new request replaces the old one. Your answer then runs like any other step, with the same checks and approvals, because saying what you meant isn't permission. If you say where it is, as in `in downloads`, Caret looks there and doesn't search again. If you describe the name instead, as in `the video editor`, Caret looks up `davinci video editor` the same way and asks once more. It never asks more than twice, so it can't go round in circles, and it opens your browser only when you choose or ask for a search.

![Caret asking what you meant by davinci](images/question.png)

If the word can't be sent, or web help is off, Caret asks what you meant without searching.

**How to do something.** Inside an app, Caret may search for `how to remind me about this tomorrow in Gmail`. Nobody approves that search, so the rule is strict: every word must be on a fixed list of everyday words in `lookup.py`, and the app must be one that's installed, or a well-known website. The results only help the language model choose which controls to offer. Those always come from the screen, you make the choice, and a risky one still needs a yes.

## Learning what you prefer

Caret's memory is a text file, `memory.txt`, with one note per line. You can edit it in **Settings > Memory** or in any text editor, or say `remember that my email is Gmail in Chrome` and `forget my email`.

**A note becomes a shortcut when it can.** From `My email is Gmail. Open it in Chrome.`, Caret works out that "email" means Gmail in Chrome. After that, `open my email` and `check my mail` open it at once, with no model. Plain rules read the note first. If they can't, the language model tries, using only words from your note. Either way, ordinary code checks the result: it must be an installed app that isn't off limits, or a website Caret knows or an `https` address, in a browser you have.

**You can see what it understood.** The page lists each note with **Understood as**, **Used as a hint**, or the reason it can't be used. If two notes disagree, the last one counts.

**What you say now always wins.** With that note, `open my email in edge` uses Edge, and `open outlook` opens Outlook.

**Caret writes a note when it finds something worth keeping.** When you answer **Which email do you use?**, open a site in a named browser, or an app turns out to live on the web, it saves that as a note. It does not keep a log of every click. You can edit or delete any note in **Settings > Memory**. It never saves a note from an answer that came from the web.

**Notes can't do anything else.** They can't delete, send, run commands or skip an approval. The language model sees only hints that share a word with your request, up to 800 letters. If it then suggests a change you didn't mention, Caret asks you first.

![Notes in Settings, and what Caret understood from each one](images/memory.png)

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
| `listen.py` | Speech input: the microphone, and the local speech model |
| `apps.py` | Finds installed apps |
| `sites.py` | Browsers, websites and everyday words such as "email" |
| `memory.py` | Your notes, and what each one means |
| `screen.py` | Reads windows and controls. It never clicks |
| `hands.py` | Clicks, types and draws |
| `sight.py` | Finds a control in a picture of the window |
| `drawing.py` | The built-in pictures, and the checks on ones the language model describes |
| `models.py` | Finds, downloads and checks models |
| `account.py` | Keeps the Hugging Face token, for models with terms to accept |
| `runtime.py` | Runs the models on the graphics card or processor |
| `store.py` | Settings, permissions and history |

## Next

- [Privacy and safety](privacy-and-safety.md)
- [Models and benchmarks](models-and-benchmarks.md)
- [Contributing](../CONTRIBUTING.md)
