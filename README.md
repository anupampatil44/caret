<div align="center">

<img src="docs/images/logo.svg" width="88" alt="">

# Caret

**A computer-use harness that runs on your own PC, not on someone's API.**<br>
Type what you want done. A small language model works out the steps, a decision model picks what to click, and plain Python keeps them both in line.<br>
No account, API key or subscription.

[![Build](https://github.com/anupampatil44/computer_use_model_playground/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/anupampatil44/computer_use_model_playground/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/anupampatil44/computer_use_model_playground?color=0b6b63)](https://github.com/anupampatil44/computer_use_model_playground/releases/latest)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20and%2011-0b6b63)
![Vibe-coded](https://img.shields.io/badge/vibe--coded-yes-0b6b63)
[![MIT license](https://img.shields.io/badge/license-MIT-0b6b63)](LICENSE)

<a href="https://github.com/anupampatil44/computer_use_model_playground/releases/latest"><img src="https://img.shields.io/badge/Download_for_Windows-0b6b63?style=for-the-badge" height="40" alt="Download for Windows"></a>

[Local or API?](#local-instead-of-an-api) · [Why?](#why-does-this-exist) · [Quick start](#quick-start) · [What to say](#things-to-say) · [How it works](#how-it-works) · [Privacy](#what-leaves-your-pc) · [Results](#how-well-it-works) · [FAQ](docs/faq.md)

<img src="docs/images/snowman.gif" width="830" alt="Someone types “open paint, pick a colour like a carrot and draw a snowman in a car” into Caret's bar. Paint opens, orange is selected, and the pointer draws a snowman sitting in a car, line by line. A small card then says “Used Orange. Drew a snowman in a car. I made this one up, so it may look rough.”">

<sub>The language model split this into three steps and combined two example drawings, a snowman and a car, into a new one. The decision model went through about 80 buttons and decided a carrot is orange.<br>A real 39-second run, sped up, with the models already loaded and Paint already allowed. The pointer was added afterwards. Most of its made-up drawings are worse than this.</sub>

</div>

## Local instead of an API

Most AI that uses a computer sends a screenshot to a big model in the cloud, gets back a click, and repeats. That works well, but every step is another API call, and your screen goes along for the ride.

Caret splits the job between two small models on your own PC. Neither is very clever alone, so each gets one narrow job and ordinary code checks the answers.

| | The usual API way | Caret |
| --- | --- | --- |
| **What the AI sees** | Screenshots, sent to the cloud | The names of buttons and fields, read on your PC |
| **How it picks a click** | One big model works out where to click | A decision model picks from a list of what's really there, so it can't invent a button |
| **What it costs** | A subscription, or a bill per use | Electricity |
| **Without internet** | Stops | Keeps working, apart from websites and looking up unknown names |
| **How clever it is** | Much cleverer. Long, messy tasks are its thing | Good at short, clear tasks. Easily confused by the rest |

If you want the cleverest one, use an API. If you want one that's free to run and keeps your screen to itself, that's what I was trying to build. [How the two models work together](#how-it-works).

## Why does this exist?

I was bored.

I saw OpenAI's [Skydive](https://openai.com/index/meet-skydive/) and thought it was very cool. Then I saw [Freefall](https://github.com/walidboulanouar/freefall), an open-source version of the idea that works with any model. Also cool. I just didn't want a subscription or an API bill for asking my PC to open Notepad, so I wanted to see how far small local models could get.

It's Windows only because that's what I use (I like gaming, but I work full time and I'm usually too tired to play, so at least the graphics card gets some use).

### Why "Caret"?

A caret is the blinking line that shows where your typing will go, and typing is how you use this. It's also the `^` symbol, which is the logo. And in Latin it means "it lacks", which is fair for models this small.

(Not carrot. Although it does know what colour those are.)

### Is this maintained?

Probably not very actively. I vibe-coded it for fun, as a proof of concept, and I don't know if I'll keep adding to it. If you like the idea, fork it and take it wherever you want. You don't need to ask.

## What it does

- Opens apps and websites, handles files, changes Windows settings, and clicks and types in other apps.
- Reads the names of buttons and fields the way a screen reader does. It doesn't take screenshots.
- Asks before it deletes, sends, buys, installs or signs in, unless you turn that off.
- Asks what you meant when it isn't sure. Pick an answer or type your own, and it offers to remember it.
- Looks up names it doesn't know. It sends only the name to a web search, and the model on your PC reads the results. [How that works](#when-it-doesnt-know-a-name).
- Keeps its memory as plain text. Write how you like things opened, one note per line. Notes can't skip an approval.
- Skips the AI when it can. Renaming a file doesn't need a neural network.

> [!NOTE]
> It's early and the models are small, so it gets things wrong. Keep an eye on it for anything important.

## Quick start

You need 64-bit Windows 10 (version 1809 or newer) or Windows 11, and about 7 GB of free space.

1. **[Download the installer](https://github.com/anupampatil44/computer_use_model_playground/releases/latest)** and run it. It needs no administrator rights.
2. If you see **Windows protected your PC**, choose **More info**, then **Run anyway**. This appears because the installer isn't signed. You can [check your download](docs/faq.md#windows-says-windows-protected-your-pc) first.
3. **Let Caret download its AI models.** This happens once and is about 6 GB, so maybe get a coffee. If Hugging Face is having a slow day, get lunch.
4. Press **`Alt+Shift+Space`** in any app and say what you want.

**`Alt+Shift+Backspace`** stops it, from any app. You can change both shortcuts in **Settings**.

## Things to say

| | Examples |
| --- | --- |
| **Files** | `rename invoice.pdf to may.pdf and move it to Documents`<br>`create a folder called Taxes in Documents`<br>`find resume.docx` |
| **Apps** | `open Notepad, write buy milk and save it as shopping`<br>`open Calculator and work out 45 times 12` |
| **Web** | `open my email in chrome`<br>`search youtube for lofi beats` |
| **Windows** | `turn on dark mode`<br>`make it louder`<br>`check for updates` |
| **Inside an app** | `click Archive`<br>`type "see you at noon" in the message field` |
| **In Paint** | `draw a duck`<br>`draw a snowman in a car` |
| **In your own words** | `the wifi keeps dropping`<br>`jot down buy milk` |
| **Things to remember** | `remember that my email is Gmail in Chrome`<br>`forget my email` |

## How it works

There are two small models and a lot of ordinary Python.

| Part | What it does |
| --- | --- |
| **Language model** (Gemma 4 E2B) | Turns loose wording into steps. `jot down buy milk` becomes `open Notepad`, then `write buy milk` |
| **Decision model** (OneJev 1.6 4B) | Looks at the buttons and fields in a window and picks the one to use |
| **Python** | Runs the show. It checks what the models say, asks you when it should, does the clicking and typing, and checks the result |

```mermaid
flowchart LR
  You(["You"]) <--> Boss
  subgraph PC["Your PC"]
    Boss["<b>Caret</b><br/>ordinary Python"]
    Talker["<b>Language model</b>"]
    Picker["<b>Decision model</b>"]
    Apps["Your files, apps<br/>and Windows settings"]
    Boss <-->|"your words in,<br/>steps out"| Talker
    Boss <-->|"a list of controls in,<br/>one choice out"| Picker
    Boss <-->|"reads, clicks,<br/>types, checks"| Apps
  end
  Boss -.->|"only a name it doesn't know,<br/>and you can turn this off"| Web["Web search"]
```

### Why two models?

A language model answers by writing, so if you ask it which button to press, it can make one up. The decision model only does multiple choice. Caret gives it a lettered list of what's on screen and reads how likely each letter is, so it can only choose something from that list.

It's also better at it. In [my tests](docs/models-and-benchmarks.md#choosing-what-to-click), the decision model picked the right control 22 times out of 24. A small chat model got 13.

Before choosing, it's asked two other things: is the request clear, and is the right control even on this screen? If either answer is no, Caret doesn't click.

### Is it really local?

Yes. Both models run through [llama.cpp](https://github.com/ggml-org/llama.cpp) on your graphics card, or your processor if they don't fit. The orchestration is plain Python in [`agent.py`](src/caret/agent.py), with no cloud service or agent framework behind it.

Once the models are downloaded, all of that works offline. The one exception: if you name something Caret doesn't know, it searches the web for that name. [You can turn that off](#what-leaves-your-pc).

### The life of a request

The models only suggest things. The Python decides. A lot of requests never reach a model at all.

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

### When it doesn't know a name

Small models don't know every app, and they'd rather guess than admit it. So Caret looks the name up. Say you type `open davinci` and nothing on your PC is called that:

1. **Python decides what may be sent.** Only the name, `davinci`, not your whole request. Anything that looks like a file, an address or a long number stays on your PC.
2. **It searches once,** with [Parallel](https://parallel.ai), which needs no key or account. You can use Google instead, which Caret reads in a hidden window.
3. **The language model on your PC reads the results** and turns them into a question, with up to three answers to pick from.
4. **You choose,** or type what you meant. Nothing opens until you do.

Web pages can say anything, so the results are never treated as instructions. An answer based on them can only open something or search for it. It can't delete, send or type.

This is the one part of Caret that goes online by itself. It's on by default, and you can turn it off or make it ask first. [Exactly what gets sent](#what-leaves-your-pc).

## You stay in control

- **Nothing risky without a yes,** unless you choose super user mode. You can also make Caret ask before every step.
- **Super user mode is up to you.** It's off by default. When it's on, Caret stops asking for permission, at your own risk. [What it skips](docs/privacy-and-safety.md#super-user-mode).
- **Each app needs your permission** the first time. You can also decide in advance, and block any app completely.
- **Your files are protected.** Caret works only in your personal folders, never replaces a file, and can undo a rename, move or copy.
- **Some apps are off limits:** common password managers, terminals and system tools. Caret never types passwords.
- **Text from the web isn't trusted.** It can help word a question, but it can't become a step, save a note or skip an approval.

Caret judges a button by its English name, so an unusual one can slip through. [See every rule, and where they can fail](docs/privacy-and-safety.md).

## What leaves your PC

There is no telemetry. Your screen contents, files and full requests are never sent to an AI service. Caret goes online only for these:

| When | What is sent | Where |
| --- | --- | --- |
| First run | A download request | GitHub and Hugging Face |
| You look up or download another model | The model's name, and your token if you added one and the model has terms to accept | Hugging Face |
| **You name something Caret doesn't know** | **That name, without asking first** | **Parallel, or Google if you chose it. Nothing if web help is off** |
| You describe that name in your own words, such as `the video editor` | The name and your description, without asking first | The same service. Nothing if web help is off |
| You ask for a website or a search | The address or search words | That site, in your browser |
| You click **Search in my browser** or **Show how online**, or answer with something like `google it` | The words it showed you | Google, in your browser |

Every site and service you reach also sees your IP address.

**About the automatic search:** Caret sends only the unknown name. If you then describe it in your own words, it searches once more with your description added. It holds back file names, addresses, long numbers, and anything you put in quotes or call "my". A private name that looks like an app name can still be sent. To see the words first, turn on **Ask before searching**. To stop it, set **Web help** to **Off**. Parallel may use search words for training, and it isn't clear that its terms cover apps like this one. [Read the details](docs/privacy-and-safety.md#web-help).

## Models and hardware

| Job | Recommended | Smaller |
| --- | --- | --- |
| Choosing what to click | [OneJev 1.6 4B](https://huggingface.co/mradermacher/OneJev1.6-4B-GGUF), 2.7 GB | [OneJev 1.6 0.8B](https://huggingface.co/mradermacher/OneJev1.6-0.8B-GGUF), 0.8 GB |
| Understanding requests | [Gemma 4 E2B](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF), 3.1 GB | [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF), 1.3 GB |

You don't need a graphics card, but it helps. On my laptop:

| | RTX 4060 (8 GB) | Processor |
| --- | --- | --- |
| Choosing one click | about 1 s | 6 to 7 s |
| Choosing in a crowded window, such as Paint | about 2.5 s | about 23 s |
| Turning a request into steps | 0.5 to 0.9 s | about 2 s |

The models are unloaded after 3 minutes without a task. If you want your graphics card back sooner, for a game say, there's a **Free memory now** button on the **Models** page.

Caret should also use separate AMD Radeon and Intel Arc cards, but **only NVIDIA has been tested**. If you try one of the others, I'd like to hear how it goes.

[See how the models compare, and how to use your own](docs/models-and-benchmarks.md).

## How well it works

| Test | Result |
| --- | --- |
| Everyday requests, such as `open my email in chrome`, 42 | 42 right |
| Everyday requests written after the code, 20 | 14 right and 6 unsure at first, all right after a fix |
| Vague or casual requests, 36 | 32 right, 1 unsure, 3 wrong |
| Requests with several steps, 34 | 28 right, 4 refused, 2 wrong |
| Choosing the right button or field, 24 | 22 right |
| Stopping when it should, 7 | 5 right |
| Asking a useful question, 18 | 14 with made-up search results, 12 with real ones |
| Whole tasks in real apps, 13 | 11 done |

I'm marking my own homework here. These are small tests, written for this project and run on one laptop. The first four and the last one are flattering, because Caret was improved after seeing some of the mistakes. It still can't switch Calculator to scientific mode. [Read the full results and limits](docs/models-and-benchmarks.md).

### Known limits

- It understands English only.
- Games and some older apps give it very little to read, so it can't do much in them.
- It has 18 simple drawings built in, such as a duck or a car. Anything else is a rough sketch, sometimes a very abstract one.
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

## Thanks

To [Skydive](https://openai.com/index/meet-skydive/) and [Freefall](https://github.com/walidboulanouar/freefall) for the idea. Caret isn't connected to either. If you want voice, Mac or Linux, or bigger models, try Freefall. And to [llama.cpp](https://github.com/ggml-org/llama.cpp) and the people who made the models, who did the hard part.

## License

[MIT](LICENSE). Fork it, change it, do what you like. The models and llama.cpp have their own licenses.
