**A computer-use harness that runs on your own PC, not on someone's API.** Type what you want done. A small language model works out the steps, a decision model picks what to click, and plain Python keeps them both in line. No account, API key or subscription.

I vibe-coded this for fun, as a proof of concept, after seeing OpenAI's Skydive and not wanting to pay for it. I don't know how actively I'll work on it, so feel free to fork it and run with the idea.

![Asked for a colour like a carrot and a snowman in a car, Caret opens Paint, picks orange and draws one](https://raw.githubusercontent.com/anupampatil44/caret/v1.0.0/docs/images/snowman.gif)

<sub>A real run using both models, sped up. The pointer was added afterwards.</sub>

## Install

You need 64-bit Windows 10 (version 1809 or newer) or Windows 11, and about 7 GB of free space.

1. Download **`Caret-Setup-1.0.0.exe`** below and run it.
2. If you see **Windows protected your PC**, choose **More info**, then **Run anyway**. This appears because the installer isn't signed.
3. Let Caret download its AI models. This happens once and is about 7 GB.
4. Press `Alt+Shift+Space` in any app. `Alt+Shift+Backspace` stops it.

To check your download, run `Get-FileHash Caret-Setup-1.0.0.exe` in PowerShell and compare the result with `SHA256.txt` below.

## What it can do

- **Handle the simple things directly:** files, folders, apps, websites, sound and Windows settings.
- **Click and type in other apps,** by reading the names of buttons and fields.
- **Carry on from what's open,** such as `open the first video` or `add a tree`.
- **Do several steps from one request,** such as `open Notepad, write buy milk and save it as shopping`.
- **Ask what you meant** when it isn't sure. Pick an answer, or type your own.
- **Suggest real buttons** when it gets lost inside an app.
- **Look things up** when it doesn't know a name, or how to do something in an app. The model on your PC reads the results.
- **Remember how you like things opened,** from plain notes you write yourself or agree to.
- **Use other models** from Hugging Face, including ones that ask you to accept terms first.

## How it thinks

A small language model turns loose words into steps. A separate decision model picks which button to press from a list, so it can't invent one. Ordinary code checks both, asks you when it should, and does the work. All of that runs on your PC. [See the diagrams](https://github.com/anupampatil44/caret/blob/v1.0.0/README.md#how-it-works).

## You stay in control

- It asks first before it deletes, sends, buys, installs or signs in.
- You choose which apps it may use, and can block any app completely.
- Super user mode turns those questions off, at your own risk. It's off by default.

## Good to know

- **It's an early version run by small AI models.** It makes mistakes, so watch it when the result matters.
- **One thing goes online by itself.** When Caret doesn't know a name, or how to do something in an app, it searches with Parallel. It sends the name, or a "how to" made only of everyday words. You can turn this off during setup, or switch to Google in Settings.
- **English only.** It recognizes risky buttons by their English names.
- **Only NVIDIA graphics cards have been tested.** AMD and Intel cards should work, and Caret uses the processor if they don't.
- **Drawing in Paint is an experiment.** It knows 19 pictures and can put them side by side. Anything else is made up by the language model, and usually comes out abstract.

[Guide](https://github.com/anupampatil44/caret/blob/v1.0.0/README.md) · [Privacy and safety](https://github.com/anupampatil44/caret/blob/v1.0.0/docs/privacy-and-safety.md) · [Results](https://github.com/anupampatil44/caret/blob/v1.0.0/docs/models-and-benchmarks.md) · [Help](https://github.com/anupampatil44/caret/blob/v1.0.0/docs/faq.md)
