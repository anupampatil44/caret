**Tell your Windows PC what to do in plain words, and it works in the apps you already have.** The AI runs on your own PC, with no account, key or subscription. This is the first release.

![A walkthrough of Caret, made from its real screens with sample data](https://raw.githubusercontent.com/anupampatil44/computer_use_model_playground/v1.0.0/docs/images/demo-dark.gif)

## Install

You need 64-bit Windows 10 (version 1809 or newer) or Windows 11, and about 7 GB of free space.

1. Download **`Caret-Setup-1.0.0.exe`** below and run it.
2. If you see **Windows protected your PC**, choose **More info**, then **Run anyway**. This appears because the installer isn't signed.
3. Let Caret download its AI models. This happens once and is about 6 GB.
4. Press `Alt+Shift+Space` in any app. `Alt+Shift+Backspace` stops it.

To check your download, run `Get-FileHash Caret-Setup-1.0.0.exe` in PowerShell and compare the result with `SHA256.txt` below.

## What it can do

- Work with files, folders, apps, websites, sound and Windows settings directly.
- Click and type in other apps, without taking pictures of your screen.
- Carry out several steps from one request, such as `open Notepad, write buy milk and save it as shopping`.
- Ask what you meant when it isn't sure.
- Ask first before it deletes, sends, buys, installs or signs in. You can turn this off with super user mode, at your own risk.
- Remember your usual apps, but only after you say yes.

## Good to know

- **It's an early version run by small AI models.** It makes mistakes, so watch it when the result matters.
- **One thing goes online by itself.** When you name something Caret doesn't know, it sends that name to Parallel's search service. You can turn this off during setup, or switch to Google in Settings.
- **English only.** It recognizes risky buttons by their English names.
- **Only NVIDIA graphics cards have been tested.** AMD and Intel cards should work, and Caret uses the processor if they don't.

[Guide](https://github.com/anupampatil44/computer_use_model_playground/blob/v1.0.0/README.md) · [Privacy and safety](https://github.com/anupampatil44/computer_use_model_playground/blob/v1.0.0/docs/privacy-and-safety.md) · [Results](https://github.com/anupampatil44/computer_use_model_playground/blob/v1.0.0/docs/models-and-benchmarks.md) · [Help](https://github.com/anupampatil44/computer_use_model_playground/blob/v1.0.0/docs/faq.md)
