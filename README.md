# Caret

Caret is a Windows desktop app that drives other apps from a chat window. The window is WebView2, the same host [AIComputerUseGUI](https://github.com/jpunmd/AIComputerUseGUI) and other Tauri computer-use apps use on Windows. The dark palette is taken from that project's theme. The microphone bar follows [FluidVoice](https://github.com/altic-dev/FluidVoice): recording state stays in the window. There is no tkinter UI.

The name comes from the text cursor: the mark that shows where the next action lands.

Caret uses a chat model you choose. The default is `gemini-3.8-flash`. The key stays in your Windows profile, not in this repository.

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
caret
```

`caret` opens the window with no console. The first screen asks for a provider, a model, and an API key. **Save** stores them in `%APPDATA%\Caret`. **Check** sends a one-line ping to the model.

An existing `.env` in this folder is still read. See `.env.example`.

## Use it

Say the app in the message, or pick one from the menu under the name. **Caret picks the window** clears that choice.

- `In Calculator, what is 600 divided by 4?`
- `Open Notepad and type a grocery list`
- `In the Caret Target window, replace the name with Ada`

Send does the change. While Caret is working or listening, that button becomes a square and stops. **Mic** records in this window, shows whether it hears you, and Parakeet, the open speech model, writes the words into the box. The weights download once into your Windows profile. Settings has **Change this computer**; turn that off to only describe the steps.

`python -m harness.sample_window` opens a practice window titled `Caret Target`.

## Build the app

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\scripts\build_exe.ps1
```

The result is `dist\Caret\Caret.exe`. Copy nothing secret into that folder. On a new machine, the first launch asks for the key.

## What a person forks

| Path | Role |
| --- | --- |
| `src/harness/app.py` | WebView2 window and the bridge into the Python loop |
| `src/harness/web/index.html` | Dark chat screen |
| `src/harness/chat.py` | One request, several steps, retry after a miss |
| `src/harness/routing.py` | Match a sentence to an open window |
| `src/harness/apps.py` | Search the Start menu and installed programs |
| `src/harness/execute.py` | Click, type, and open the matched app |
| `src/harness/voice.py` | Microphone inside this process |
| `src/harness/settings.py` | `%APPDATA%\Caret` preferences and key file |
| `docs/guide.md` | Longer usage and safety notes |

The longer guide is [docs/guide.md](docs/guide.md).
