# Caret

Tell your Windows PC what to do, and Caret does it in your apps. The AI models run on your own PC, with no account, key or subscription. When you name something Caret doesn't know, it looks that name up online, and you can turn that off.

![The command bar](docs/images/bar.png)

Press `Alt+Shift+Space` in any app and type something like:

- `rename invoice.pdf to may.pdf and move it to Documents`
- `open Notepad, write buy milk and save it as groceries`
- `open youtube in chrome`
- `the wifi keeps dropping`
- `make it louder`

Caret asks before it deletes, sends, buys, installs or signs in to anything. `Alt+Shift+Backspace` stops it from any app.

> Caret is an early version run by small AI models. It makes mistakes, so watch it when the result matters.

## Install

You need Windows 10 (version 1809 or newer) or Windows 11, 64-bit, and about 7 GB of free space.

1. Download `Caret-Setup-1.0.0.exe` from [Releases](https://github.com/anupampatil44/computer_use_model_playground/releases) and run it. It installs for your user only and needs no administrator rights.
2. Windows may say **Windows protected your PC**, because the installer isn't signed. Choose **More info**, then **Run anyway**. To check your download first, compare `Get-FileHash Caret-Setup-1.0.0.exe` with `SHA256.txt` on the release page.
3. Caret opens and downloads its AI models once, about 6 GB.

To remove it, use **Settings > Apps > Installed apps**. The uninstaller asks whether to delete the models, your settings and your history too.

## How it works

```mermaid
flowchart TD
  A["You type a request"] --> B{"Does Caret know<br/>this wording?"}
  B -->|yes| E["One or more steps"]
  B -->|no| C["Language model<br/>suggests steps"]
  C --> D{"Do the steps match<br/>what you asked?"}
  D -->|yes| E
  D -->|"no, or unclear"| Q["Caret asks what you meant"]
  E -->|"a name nobody here knows"| W["Looks the name up online"]
  W --> Q
  Q -->|"you pick an answer"| B
  E --> F{"Is there a direct way<br/>to do this step?"}
  F -->|yes| H{"Is it risky,<br/>or a guess?"}
  F -->|no| G["Decision model picks<br/>one button or field"]
  G --> H
  H -->|no| J["Caret does it"]
  H -->|yes| I["Caret asks you"]
  I -->|Allow| J
  J --> K["Checks the result, saves it to history"]
```

**The models only suggest.** Ordinary code decides what is allowed, asks you, and does the work.

- **Direct actions come first.** Files, folders, notes, websites, apps, volume and Windows settings are handled without clicking. Many need no AI at all.
- **Two small models do the rest.** One turns loose wording into steps. The other chooses what to click from a list of the controls on screen, so it can't invent a button.
- **Steps are checked against your words.** Caret refuses steps that add an action you didn't ask for, drop one you did, or mention a file you never named.
- **Files are protected.** Caret works only in your personal folders, never replaces a file, deletes only to the Recycle Bin, and can undo a rename, move or copy.
- **Some apps are off limits:** common password managers, terminals and system tools. Caret also never types passwords.

### When Caret doesn't understand

It asks one short question with a few answers, and does nothing until you pick one.

![Caret asking what you meant](docs/images/question.png)

When you name an app or site it doesn't know, such as `start davinci`, Caret first looks the name up online, without asking. That takes about a second and helps it ask a better question. Choose the service under **Settings > Privacy > Web help**:

| Choice | How it works | What to know |
| --- | --- | --- |
| **Parallel** (default) | Sends the name to Parallel's search service | Parallel receives the name and your IP address, and may use search words for training. See its [terms](https://parallel.ai/customer-terms) and [privacy policy](https://parallel.ai/privacy-policy). It isn't clear that its terms cover apps like this one, so access could stop. |
| **Google** | Reads a normal results page in a hidden window, without your Google account or cookies | Google receives the name and your IP address. It doesn't allow automated searches and may show you a robot check. If it does, Caret stops and doesn't try to get past it. |
| **Off** | Caret never searches by itself | It asks a plain question instead. |

- **Only the name is sent**, at most 60 characters and one search per request. Caret never sends the rest of your request, window titles, screen text, file contents, history or saved preferences.
- **Some names are never sent:** file names and paths, email and web addresses, phone and long numbers, anything in quotes, anything you asked Caret to type or send, and anything you call "my". These rules look at how the words are written, so a private name that looks like an app name can still be sent.
- **You can see every search.** Caret shows the words while it searches, and **Activity** keeps the words and the service.
- **You can be asked first.** Turn on **Ask before searching**.
- **Web text is treated as untrusted.** It can only help word the question. An answer based on it can only open or search for something, and only after you pick it.

If the search finds nothing, Caret offers to open Google's AI Mode in your browser. That needs your click.

## Your defaults

Caret uses the browser, email and music apps set in Windows until you choose others, either during setup or under **Settings > Memory**. Naming a browser, as in `open youtube in chrome`, always wins.

![Choosing default apps during setup](docs/images/defaults.png)

It can also offer to remember something you just showed it, and it saves nothing unless you say yes:

![Caret offering to remember a browser](docs/images/remember.png)

If you pick what "my journal" means, it can remember that too. Everything it remembers is listed in **Memory**, where you can change or delete it. It stays on your PC, isn't guessed from your history, and never skips an approval.

## What leaves your PC

There is no telemetry. Your screen contents, files and full requests are never sent to an AI service. Caret goes online only for these:

| When | What is sent | Where |
| --- | --- | --- |
| First run | A download request | GitHub and Hugging Face |
| You look up or download another model | The model's name | Hugging Face |
| You name something Caret doesn't know | That name and your IP address, without asking first | Parallel, or Google if you chose it. Nothing if Web help is off |
| You ask for a website or a search | The address or search words | That site, in your browser |
| You click **Search in my browser** | The words it showed you | Google, in your browser |

Every site and service you reach also sees your IP address. Settings, saved preferences, history and models stay in `%LOCALAPPDATA%\Caret`. **Activity** lists every task and its steps.

## Shortcuts

| Keys | What they do |
| --- | --- |
| `Alt+Shift+Space` | Open Caret |
| `Alt+Shift+Backspace` | Stop the current task |

Change both in **Settings**: click the shortcut and press the new keys. A shortcut needs at least two of Ctrl, Alt and Shift. If another app already uses the one you pick, Caret keeps your old one. You can also make Caret ask before every step, or start with Windows.

![Settings](docs/images/settings.png)

## Models

| Job | Recommended | Smaller |
| --- | --- | --- |
| Choosing what to click | [OneJev 1.6 4B](https://huggingface.co/mradermacher/OneJev1.6-4B-GGUF), 2.7 GB | [OneJev 1.6 0.8B](https://huggingface.co/mradermacher/OneJev1.6-0.8B-GGUF), 0.8 GB |
| Turning requests into steps | [Gemma 4 E2B](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF), 3.1 GB | [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF), 1.3 GB |

To use another one, paste its Hugging Face link under **Models**. Caret shows its size, license and whether it suits the job and your PC before you download it. It then gives the model a few easy questions, which catch broken models but don't prove a model is good. Only `.gguf` files are downloaded, and nothing in a repository is run.

![Previewing a model](docs/images/models.png)

### Graphics card or processor

Caret uses a separate NVIDIA, AMD or Intel graphics card when the model fits, and the processor when it doesn't or when the card fails. Only NVIDIA has been tested. The models run on [llama.cpp](https://github.com/ggml-org/llama.cpp).

Measured on one laptop with an RTX 4060 (8 GB):

| | Graphics card | Processor |
| --- | --- | --- |
| Choosing one click | about 1 s | about 6 s |
| Turning a request into steps | 0.3 to 0.6 s | 1.1 to 1.5 s |
| Loading both models | about 8 s | not measured |

Loading starts when you open the bar, and the models are unloaded after 10 minutes without use.

## How well it works

All of these were measured on that same laptop in December 2026, on small sets of cases we wrote ourselves. They show what to expect, not how Caret compares with other products.

| Test | Result |
| --- | --- |
| Vague or casual requests, 36 | 32 right, 1 not understood, 3 wrong |
| Requests with several steps, 34 | 28 right, 4 refused, 2 wrong |
| Choosing the next control, 24 | 22 right |
| Knowing when to stop, 7 | 5 right |
| Finding a Windows setting from everyday words, 20 | 19 right, and 2 wrong pages offered for 12 unrelated requests |
| Asking a useful question, 18 | 14 useful with made-up search results, 12 with real ones from Parallel |
| Whole tasks in real apps, 10 | 8 done |

Read these with care:

- **The first two are flattering.** The instructions to the model were improved after seeing some of its mistakes on these cases. Expect new requests to do somewhat worse.
- **Real search results change.** Two live runs of the question test gave 13 and 12. The code that cleans up the results was changed between them.
- **The whole-task test is from an earlier build** and has not been repeated since the language model changed.
- **A wrong step can still be a harmless one**, and risky steps always ask first.

Run them yourself with the scripts in [`benchmarks`](benchmarks). `live.py` moves windows and types on your PC, and `clarify.py --live` sends ten app names to Parallel.

### Known limits

- English only.
- Caret reads apps through Windows' accessibility interface, not pictures of the screen. Games, drawings and some older apps give it little to work with.
- It can't control apps running as administrator.
- Vague requests about something on screen, such as "the old one", often end in a question.
- It works on one task at a time.

## Develop

You need Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m caret                        # the app
.venv\Scripts\python -m caret "open Calculator"      # one request, from a terminal
.venv\Scripts\python -m pytest
```

| File in `src/caret` | What it does |
| --- | --- |
| `agent.py` | Carries out a request: steps, approvals, questions, clicking and typing |
| `actions.py` | Direct actions for files, apps, websites and settings |
| `planner.py` | Instructions for the language model, and the checks on what it suggests |
| `picker.py` | Chooses the next control |
| `lookup.py` | Web help: what may be sent, and the search itself |
| `store.py` | Settings, saved preferences, permissions and history |
| `models.py`, `runtime.py` | Downloads, checks and runs the models |
| `screen.py`, `hands.py`, `apps.py` | Read windows, click and type, find installed apps |
| `app.py`, `web/` | Windows, shortcuts, tray and screens |

### Build the installer

Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) with `winget install JRSoftware.InnoSetup`, then run:

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

This makes `dist\Caret-Setup-<version>.exe` and checks that the packaged app starts. To publish a release, change the version in `src/caret/__init__.py` and push a matching tag such as `v1.0.0`. GitHub Actions tests it, builds the installer and adds it to Releases.

`python docs/screenshots.py` retakes the pictures above, using sample data.

## License

[MIT](LICENSE). The models and llama.cpp have their own licenses.
