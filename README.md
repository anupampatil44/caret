# CU

A Windows chat app that drives another app. You type or dictate, it reads that window's controls, rings the one it is about to use, and then clicks or types. Stop, or press Escape twice, and it halts before the next step.

The model is whichever API key you put in `.env`. Gemini is the default. It picks a control by number from the accessibility tree. It does not see a live video of the desktop, and it does not need a local GPU.

## Chat app

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
copy .env.example .env
cu-chat
```

Or, after the install above, `python -m harness.app`.

The window stays on top. Leave **Do it** on to act, or turn it off to only talk and ring controls. **App in front** follows the last app that was not CU itself, so the chat does not type into its own box. You can also pin a window from the list.

**Mic** listens with this app's own microphone handle. The words show up in the message box. No second voice app and no console.

The first launch asks for a provider and an API key. That key is stored in `%APPDATA%\CU`, not in the git checkout, so a fork does not need a committed secret. An existing `.env` is still picked up.

The layout follows the same split as [FluidVoice](https://github.com/altic-dev/FluidVoice): a desktop shell, a settings store, and a voice engine that stays in-process. The Windows piece that FluidVoice does not cover is here: the accessibility-tree action loop.

`python -m harness.sample_window` opens a practice window named `CU Harness Target`.

To build `dist\CU\CU.exe`:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\scripts\build_exe.ps1
```

Put `.env` in the same folder as `CU.exe`. The package does not contain the key.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
copy .env.example .env
```

Put your key in `.env`. That file is gitignored.

```
CU_PROVIDER=gemini
CU_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=your-key
```

`CU_API_KEY` overrides the provider-specific variable. For a proxy or a local server:

```
CU_PROVIDER=openai-compatible
CU_MODEL=your-model-id
CU_BASE_URL=https://example.com/v1
CU_API_KEY=your-key
```

## Commands

`cu doctor` checks UI Automation and sends a tiny JSON ping to the model. It does not look at a window.

`cu windows` lists top-level windows. No model call.

`cu scan` counts controls in the first few windows. No model call. A hung app can make this slow.

`cu tree --window Notepad` prints the numbered controls for one window.

`cu diagnose --window Notepad --request "what can I type here?"` asks the model for a summary and one proposed action. It does not click or type.

`cu run --window Notepad --request "type hello" --execute` lets the model act, up to 6 steps. Without `--execute` it only prints the first action.

`cu act --window Notepad --action set_value --id 4 --text "hello" --execute` performs one action with no model.

`python -m harness.sample_window` opens a small practice window named `CU Harness Target`, so you can try the loop without typing into an app you already have open.

`--desktop` adds other window titles, not their contents, so the model can answer with `focus_window`. Leave it off when you only want the one window sent to the API.

## What is sent to the model

The target window title, process name, and the control table (role, name, a short value). Password-like fields are shown as `(hidden)` and the guard refuses to type into them. Screenshots are not sent. The Windows key is rejected. Nothing runs unless you pass `--execute`.

## Scope

This is a Windows harness. It drives whatever window you name, one window at a time, through UI Automation. It does not run shell commands.
