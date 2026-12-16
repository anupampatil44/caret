# Using Caret

## First launch

Caret opens a dark window. If no key is saved, the first screen is **Connect a model**.

| Field | What to enter |
| --- | --- |
| Provider | `gemini`, `openai`, `anthropic`, or `openai-compatible` |
| Model | Default Gemini model is `gemini-3.8-flash` |
| API key | The provider key. It is written to `%APPDATA%\Caret\api_key` |
| Server URL | Only for `openai` and `openai-compatible` |

**Check** confirms the key with a tiny JSON request. **Save** opens the chat.

Settings can be opened again from the header. Leave the key blank to keep the saved one.

Older installs that stored `gemini-3.5-flash-lite` are moved to `gemini-3.8-flash` the next time settings load.

## How a request is handled

1. The menu under the name lists open windows. Leave it on **Caret picks the window**, or choose one. Choosing again, or the first item, clears the choice.
2. If Caret is picking and the sentence names an app, that window is used. `calc` means Calculator. `notes` means Notepad.
3. If that app is not open, Caret searches the Windows Start menu, App Paths, and installed programs, then opens the match. Shells such as PowerShell and Command Prompt are refused.
4. The model sees a numbered list of controls for one window and returns one action.
5. Caret rings that control, then clicks or types. Turn off **Change this computer** in Settings to only describe the steps.
6. A failed step is sent back once so the model can pick a different control.
7. The loop stops on done, on a second failure, on Stop, or after 8 steps.

Each step shows up in the chat while Caret works. The square in the message bar stops it.

## Microphone

**Mic** follows the same idea as [FluidVoice](https://github.com/altic-dev/FluidVoice): a listening bar in this window, with a timer and a meter, and the square button ends the recording. Caret does not open FluidVoice. It records the microphone here and transcribes with Parakeet TDT 0.6B, the open model FluidVoice uses. The first use downloads the weights into `%LOCALAPPDATA%\Caret\models`. The words land in the message box.

## What is sent to the model

For the window it is driving: the title, the process name, and the control table (role, name, a short value). Other window titles are included so it can switch apps. Password-like fields are shown as `(hidden)` and cannot be typed into. Screenshots are not sent. The Windows key is rejected.

## Practice window

```powershell
python -m harness.sample_window
```

The window is titled `Caret Target`. Ask Caret to replace the name field, then look at the field.

## Command line

These commands are for inspection. The product is the window.

| Command | Effect |
| --- | --- |
| `cu doctor` | Checks UI Automation and the saved model key |
| `cu windows` | Lists top-level windows |
| `cu tree --window Notepad` | Prints one numbered control table |
| `cu diagnose --window Notepad --request "..."` | Asks for one proposed action and does not perform it |
| `cu run --window Notepad --request "..." --execute` | Runs the action loop |

`cu` still reads `.env` when you want a terminal session. The app prefers `%APPDATA%\Caret`.

## Build

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\scripts\build_exe.ps1
```

Ship the `dist\Caret` folder. Do not put `api_key` or `.env` in a release archive.
