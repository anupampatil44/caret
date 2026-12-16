# Windows computer-use harness

A small diagnostic loop for Windows. It reads one window's accessibility tree, asks a chat model what to do, and can perform that action. The model picks a control by number. It does not guess pixels, and it does not need a local GPU.

The model runs through an API key. Gemini is the default. OpenAI, Anthropic, and any OpenAI-compatible endpoint use the same loop.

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
