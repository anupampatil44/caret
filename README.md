<div align="center">

<img src="docs/images/logo.svg" width="88" alt="">

# Caret

**Tell your Windows PC what to do in plain words, and it works in the apps you already have.**<br>
The AI runs on your own PC. No account, no key, no subscription.

[![Build](https://github.com/anupampatil44/computer_use_model_playground/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/anupampatil44/computer_use_model_playground/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/anupampatil44/computer_use_model_playground?color=0b6b63)](https://github.com/anupampatil44/computer_use_model_playground/releases/latest)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20and%2011-0b6b63)
[![MIT license](https://img.shields.io/badge/license-MIT-0b6b63)](LICENSE)

<a href="https://github.com/anupampatil44/computer_use_model_playground/releases/latest"><img src="https://img.shields.io/badge/Download_for_Windows-0b6b63?style=for-the-badge" height="40" alt="Download for Windows"></a>

[Quick start](#quick-start) · [What to say](#things-to-say) · [How it works](#how-it-works) · [Privacy](#what-leaves-your-pc) · [Results](#how-well-it-works) · [FAQ](docs/faq.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/demo-dark.gif">
  <img src="docs/images/demo-light.gif" width="830" alt="Three short examples. Asked to open davinci, Caret searches the web for the name, then asks “Did you mean DaVinci Resolve?” with answers to choose from and a box to type in. Asked to open Notepad, write buy milk and save it as shopping, it ticks off each step. Asked to delete old-draft.txt, it waits until Allow is chosen.">
</picture>

<sub>A walkthrough made from Caret's real screens with sample data, not a recording of a live run. Timing is approximate, and Notepad was already allowed.</sub>

</div>

## Why Caret

- **It runs on your PC.** Two small AI models do the thinking, so your screen and files aren't sent to an AI service.
- **It asks before anything risky.** Deleting, sending, buying, installing and signing in wait for your yes, unless you turn on super user mode.
- **It asks instead of guessing.** When a request isn't clear, you get one short question. Pick an answer, or type what you meant.
- **It takes no pictures of your screen.** It reads the names of buttons and fields, as a screen reader does.
- **It does simple things directly.** Renaming a file or opening a website needs no AI and no clicking around.

> [!NOTE]
> Caret is an early version run by small AI models. It makes mistakes, so watch it when the result matters.

## Quick start

You need 64-bit Windows 10 (version 1809 or newer) or Windows 11, and about 7 GB of free space.

1. **[Download the installer](https://github.com/anupampatil44/computer_use_model_playground/releases/latest)** and run it. It needs no administrator rights.
2. If you see **Windows protected your PC**, choose **More info**, then **Run anyway**. This appears because the installer isn't signed. You can [check your download](docs/faq.md#windows-says-windows-protected-your-pc) first.
3. **Let Caret download its AI models.** This happens once and is about 6 GB.
4. Press **`Alt+Shift+Space`** in any app and say what you want.

**`Alt+Shift+Backspace`** stops Caret from any app. You can change both shortcuts in **Settings**.

<details>
<summary><b>See what setup looks like</b></summary>
<br>

First, see what Caret does, and choose whether it may look up names online:

<img src="docs/images/welcome.png" alt="The first setup screen, which explains the download and has a box to allow looking up names online">

Then pick your usual apps while the models download, or skip this:

<img src="docs/images/defaults.png" alt="The second setup screen, with menus for your browser, email, music and notes apps above a download bar">

</details>

## Things to say

| | Examples |
| --- | --- |
| **Files** | `rename invoice.pdf to may.pdf and move it to Documents`<br>`create a folder called Taxes in Documents`<br>`find resume.docx` |
| **Apps** | `open Notepad, write buy milk and save it as shopping`<br>`open Calculator and work out 45 times 12` |
| **Web** | `open youtube in chrome`<br>`search youtube for lofi beats` |
| **Windows** | `turn on dark mode`<br>`make it louder`<br>`check for updates` |
| **Inside an app** | `click Archive`<br>`type "see you at noon" in the message field` |
| **In Paint** | `draw a duck`<br>`draw a house` |
| **In your own words** | `the wifi keeps dropping`<br>`jot down buy milk` |

## What it looks like

<table>
<tr>
<td width="50%" valign="top">

**It asks what you meant**

Name something Caret doesn't know, and it looks the name up, then lets you choose.

<img src="docs/images/question.png" alt="A card asking “Did you mean DaVinci Resolve?” with answers to choose from and a box to type in">

</td>
<td width="50%" valign="top">

**It waits for your approval**

You see exactly what will happen, and where. Deleted files go to the Recycle Bin.

<img src="docs/images/approval.png" alt="A card asking whether to move old-draft.txt to the Recycle Bin, with No and Allow buttons">

</td>
</tr>
<tr>
<td valign="top">

**It learns, but only with a yes**

Show it which browser you like, and it offers to remember. You can change or forget each choice.

<img src="docs/images/remember.png" alt="A card asking “Always use Google Chrome for websites?” with No and Always buttons">

</td>
<td valign="top">

**It opens over any app**

Press the shortcut, type, and press Enter. Your recent requests are there to use again.

<img src="docs/images/bar.png" alt="Caret's command bar, with recent requests and suggestions under the text field">

</td>
</tr>
</table>

**Everything it did is in one place,** and stays on your PC.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/home.png">
  <img src="docs/images/home-light.png" alt="Caret's Home page, listing recent tasks with their time and result">
</picture>

## How it works

**The models only suggest.** Ordinary code decides what is allowed, asks you, does the work and checks the result.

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
  Q -->|"you pick or type an answer"| B
  E --> F{"Is there a direct way<br/>to do this step?"}
  F -->|yes| H{"Is it risky,<br/>or a guess?"}
  F -->|no| G["Decision model picks<br/>one button or field"]
  G --> H
  H -->|no| J["Caret does it"]
  H -->|yes| I["Caret asks you"]
  I -->|Allow| J
  J --> K["Checks the result, saves it to history"]
```

[Follow one request from start to finish](docs/how-it-works.md), with the code behind each part.

## You stay in control

- **Nothing risky without a yes,** unless you choose super user mode. You can also make Caret ask before every step.
- **Super user mode is up to you.** It's off by default. When it's on, Caret stops asking for permission, at your own risk. [What it skips](docs/privacy-and-safety.md#super-user-mode).
- **Each app needs your permission** the first time. You can also decide in advance, and block any app completely.
- **Your files are protected.** Caret works only in your personal folders, never replaces a file, and can undo a rename, move or copy.
- **Some apps are off limits:** common password managers, terminals and system tools. Caret never types passwords.
- **Text from the web isn't trusted.** It can help word a question, but it can't become a step, save a preference or skip an approval.

Caret judges a button by its English name, so an unusual one can slip through. [See every rule, and where they can fail](docs/privacy-and-safety.md).

## What leaves your PC

There is no telemetry. Your screen contents, files and full requests are never sent to an AI service. Caret goes online only for these:

| When | What is sent | Where |
| --- | --- | --- |
| First run | A download request | GitHub and Hugging Face |
| You look up or download another model | The model's name, and your token if you added one and the model has terms to accept | Hugging Face |
| **You name something Caret doesn't know** | **That name, without asking first** | **Parallel, or Google if you chose it. Nothing if web help is off** |
| You ask for a website or a search | The address or search words | That site, in your browser |
| You click **Search in my browser** or **Show how online**, or answer with something like `google it` | The words it showed you | Google, in your browser |
| You describe that name in your own words, such as `the video editor` | The name and your description, without asking first | The same service. Nothing if web help is off |

Every site and service you reach also sees your IP address.

**About the automatic search:** Caret sends only the unknown name. If you then describe it in your own words, it searches once more with your description added. It holds back file names, addresses, long numbers, and anything you put in quotes or call "my". A private name that looks like an app name can still be sent. To see the words first, turn on **Ask before searching**. To stop it, set **Web help** to **Off**. Parallel may use search words for training, and it isn't clear that its terms cover apps like this one. [Read the details](docs/privacy-and-safety.md#web-help).

## Models and hardware

| Job | Recommended | Smaller |
| --- | --- | --- |
| Choosing what to click | [OneJev 1.6 4B](https://huggingface.co/mradermacher/OneJev1.6-4B-GGUF), 2.7 GB | [OneJev 1.6 0.8B](https://huggingface.co/mradermacher/OneJev1.6-0.8B-GGUF), 0.8 GB |
| Understanding requests | [Gemma 4 E2B](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF), 3.1 GB | [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF), 1.3 GB |

You don't need a graphics card, but it helps. On our test laptop:

| | RTX 4060 (8 GB) | Processor |
| --- | --- | --- |
| Choosing one click | about 1 s | 6 to 7 s |
| Turning a request into steps | 0.5 to 0.9 s | about 2 s |

Caret should also use separate AMD Radeon and Intel Arc cards, but **only NVIDIA has been tested**. The models run on [llama.cpp](https://github.com/ggml-org/llama.cpp).

The models leave memory after 3 minutes without use, or at once with **Models > Free memory now**.

[See how the models compare, and how to use your own](docs/models-and-benchmarks.md).

## How well it works

| Test | Result |
| --- | --- |
| Vague or casual requests, 36 | 32 right, 1 unsure, 3 wrong |
| Requests with several steps, 34 | 28 right, 4 refused, 2 wrong |
| Choosing the right button or field, 24 | 22 right |
| Stopping when it should, 7 | 5 right |
| Asking a useful question, 18 | 14 with made-up search results, 12 with real ones |
| Whole tasks in real apps, 10 | 8 done, on an earlier build |

These are small tests we wrote ourselves and ran on one laptop. The first two are flattering, because we improved the instructions after seeing some of the mistakes. The whole-task test hasn't been repeated since the language model changed. [Read the full results and limits](docs/models-and-benchmarks.md).

### Known limits

- It understands English only.
- Games, drawings and some older apps give it little to read.
- It draws 18 simple pictures well, such as a duck or a car. Anything else is a rough sketch.
- It can't control apps running as administrator.
- Vague requests about something on screen, such as "the old one", often end in a question.
- It works on one task at a time.

## Learn more

| Page | What's in it |
| --- | --- |
| [How Caret works](docs/how-it-works.md) | One request from start to finish, and what each file does |
| [Privacy and safety](docs/privacy-and-safety.md) | Approvals, limits, web help, what is stored and how to delete it |
| [Models and benchmarks](docs/models-and-benchmarks.md) | What was compared, the results, and using your own model |
| [Troubleshooting and FAQ](docs/faq.md) | Common problems and questions |
| [Contributing](CONTRIBUTING.md) | Set up the code, run the tests, build the installer |
| [Changelog](CHANGELOG.md) | What changed in each version |

## License

[MIT](LICENSE). The models and llama.cpp have their own licenses.
