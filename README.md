<div align="center">

<img src="docs/images/logo.svg" width="88" alt="">

# Caret

**A language model plans. Jev picks the click.**<br>
Type or speak what you want done. A small language model works out the steps, OneJev chooses from buttons that are really there, and plain Python keeps them both in line.<br>
The models run on your PC. No account, API key or subscription.

[![Build](https://github.com/anupampatil44/caret/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/anupampatil44/caret/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/anupampatil44/caret?color=0b6b63)](https://github.com/anupampatil44/caret/releases/latest)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20and%2011-0b6b63)
![Vibe-coded](https://img.shields.io/badge/vibe--coded-yes-0b6b63)
[![MIT license](https://img.shields.io/badge/license-MIT-0b6b63)](LICENSE)

<a href="https://github.com/anupampatil44/caret/releases/latest"><img src="https://img.shields.io/badge/Download_for_Windows-0b6b63?style=for-the-badge" height="40" alt="Download for Windows"></a>

[How it clicks](#jev-picks-the-click) · [Why?](#why-does-this-exist) · [Quick start](#quick-start) · [What to say](#things-to-say) · [How it works](#how-it-works) · [Privacy](#what-leaves-your-pc) · [Results](#how-well-it-works) · [FAQ](docs/faq.md)

<img src="docs/images/snowman.gif" width="830" alt="Someone types “open paint, pick a colour like a carrot and draw a snowman in a car” into Caret's bar. Paint opens, orange is selected, and the pointer draws a snowman sitting in a car, line by line. A small card then says “Used Orange. Drew a snowman in a car. I made this one up, so it may look rough.”">

<sub>The language model split this into three steps and combined two example drawings, a snowman and a car, into a new one. The decision model went through about 80 buttons and decided a carrot is orange.<br>A real 39-second run, sped up, with the models already loaded and Paint already allowed. The pointer was added afterwards. Most of its made-up drawings are worse than this.</sub>

</div>

## Jev picks the click

Most computer-use agents give one planner the screen and ask it to write the next click. [Skydive](https://openai.com/index/meet-skydive/) does that with OpenAI's model. [Freefall](https://github.com/walidboulanouar/freefall) does it with any model you pick, including a local one through Ollama, LM Studio or vLLM. A decision model, which can be Jev, then answers short questions such as whether a step is done or risky. The planner still writes the click.

Caret splits the job the other way. A small language model works out the steps. OneJev, a local Jev model, picks from a list of buttons and fields that are really there. Ordinary Python checks both. Neither model is very clever, so each gets one narrow job.

| | A planner that watches the screen | Caret |
| --- | --- | --- |
| **What the planner sees** | Streamed frames of the screen, sent to the model you pick. That model can be in the cloud or on your own machine | The names of buttons and fields, and [a screenshot](#does-it-use-screenshots) when names aren't enough. Both stay on your PC |
| **How it picks a click** | The planner writes a click, sometimes at a pixel or a numbered control | OneJev picks from a list of what's really there, so it can't invent a button |
| **Local** | Possible. You run a vision model yourself, and keep speech and the decision model local too | The models come with Caret. No extra server |
| **What it costs** | Your model usage, or electricity with a local model | Electricity |
| **Without internet** | A local model can keep working | Keeps working, apart from websites and looking up unknown names |
| **How clever it is** | As clever as the model you pick | Fine with short, clear tasks. Easily confused by the rest |

If you want the cleverest one, use a big planner. I wanted a small Jev model to do the clicking.

## Why does this exist?

I was bored.

I saw OpenAI's [Skydive](https://openai.com/index/meet-skydive/) and thought it was very cool. Then I saw [Freefall](https://github.com/walidboulanouar/freefall), an open-source version of the idea that works with any model, including a local one. Also cool. I wanted to try a different split: a small language model plans, and a Jev model picks the click from buttons that are actually there.

They're fast because they watch your screen as it changes. Skydive sends a [live video of your whole desktop](https://openai.com/index/meet-skydive/) to OpenAI's model, and Freefall streams your screen to the model you pick. No stopping for a screenshot after every click. Doing that with small models on my laptop seemed optimistic, so Caret reads the list of buttons and takes a single screenshot when it needs one. It's slower, and it can't follow a game or a video as it plays.

It's Windows only because that's what I use (I like gaming, but I work full time and I'm usually too tired to play, so at least the graphics card gets some use).

### Why "Caret"?

A caret is the blinking line where your typing goes, and typing or speaking is how you use this. It's also the `^` in the logo. And it's Latin for "it lacks", which is fair for models this small.

(Not carrot, although it does know what colour those are.)

### Is this maintained?

Probably not very actively. I vibe-coded it for fun, as a proof of concept. If you like the idea, fork it and take it wherever you want. You don't need to ask.

## What it does

- Opens apps and websites, handles files, changes Windows settings, and clicks and types in other apps.
- Reads the names of buttons and fields the way a screen reader does, and [looks at the window](#does-it-use-screenshots) for things names can't tell it, such as `the yellow one`.
- Answers questions about what's in front of you, such as `what does this error mean?`, without clicking anything. `hmm` works too.
- Follows on from what you just did. Ask for `open the first video` on a YouTube results page, or `add a tree` to a drawing, and it carries on there.
- Asks before it deletes, sends, buys, installs or signs in, unless you turn that off.
- Asks what you meant when it isn't sure. Pick an answer or type your own.
- Thinks for a moment on a bigger request, shows that thought, and asks before acting when the request is unclear.
- Lets you speak a request into the bar. The words appear as you talk, and a 2 second pause runs them. The recording stays in memory only until then.
- After a task, keeps a card on the side so you can ask for the next step there. **Clear** forgets that sitting.
- Suggests real buttons when it gets lost inside an app, so you don't have to work out what they're called.
- Finds your files by roughly what they're called. `open my resume` opens `Anupam_s_Resume.pdf` when that folder is in front of you, and asks first when it isn't.
- [Looks things up](#when-it-doesnt-know-something) on the web when nothing on your PC fits, and the model on your PC reads the results.
- Remembers useful findings, such as which calendar you use, in a plain text file you can edit.
- Skips the AI when it can. Renaming a file doesn't need a neural network.

> [!NOTE]
> It's early and the models are small, so it gets things wrong. Keep an eye on it for anything important.

## Quick start

You need 64-bit Windows 10 (version 1809 or newer) or Windows 11, and about 7 GB of free space.

1. **[Download the installer](https://github.com/anupampatil44/caret/releases/latest)** and run it. It needs no administrator rights.
2. If you see **Windows protected your PC**, choose **More info**, then **Run anyway**. This appears because the installer isn't signed. You can [check your download](docs/faq.md#windows-says-windows-protected-your-pc) first.
3. **Let Caret download its AI models.** This happens once and is about 7 GB, so maybe get a coffee. If Hugging Face is having a slow day, get lunch.
4. Press **`Alt+Shift+Space`** in any app and type or speak what you want. The first time you use the mic, Caret downloads a speech model of about 460 MB.

**`Alt+Shift+Backspace`** stops the current task and puts Caret away, from any app. You can change both shortcuts in **Settings**.

## Things to say

| | Examples |
| --- | --- |
| **Files** | `rename invoice.pdf to may.pdf and move it to Documents`<br>`create a folder called Taxes in Documents`<br>`find resume.docx` |
| **Apps** | `open Notepad, write buy milk and save it as shopping`<br>`open Calculator and work out 45 times 12` |
| **Web** | `open my email in chrome`<br>`search youtube for lofi beats` |
| **Windows** | `turn on dark mode`<br>`make it louder`<br>`check for updates` |
| **Inside an app** | `click Archive`<br>`click the gear icon`<br>`scroll down`<br>`go to home page`<br>`type "see you at noon" in the message field` |
| **About what's on screen** | `what am I looking at?`<br>`when is my appointment?`<br>`this isn't working` |
| **In Paint** | `draw a duck`<br>`draw a car at a traffic signal`<br>`add more detail` |
| **In your own words** | `the wifi keeps dropping`<br>`jot down buy milk` |
| **Things to remember** | `remember that my email is Gmail in Chrome`<br>`forget my email` |

## How it works

There are two small models and a lot of ordinary Python.

| Part | What it does |
| --- | --- |
| **Language model** (Gemma 4 E2B) | Turns loose wording into steps. `jot down buy milk` becomes `open Notepad`, then `write buy milk`. Inside an app, it suggests what to try next. It also looks at screenshots, answers questions about the window, and makes up drawings |
| **Decision model** (OneJev 1.6 4B) | A local Jev model. Picks which button or field to use from a list, and says when a step is finished |
| **Python** | Runs the show. It checks what the models say, asks you when it should, does the clicking and typing, and checks the result |

```mermaid
flowchart LR
  You(["You"]) <--> Boss
  subgraph PC["Your PC"]
    Boss["<b>Caret</b><br/>ordinary Python,<br/>makes every decision"]
    Talker["<b>Language model</b>"]
    Picker["<b>Decision model</b>"]
    Apps["Your apps, files<br/>and Windows settings"]
    Boss <-->|"<b>in:</b> your words, the window's title, your last request,<br/>and a screenshot when it has to look<br/><b>out:</b> steps, questions, answers, what to try next"| Talker
    Boss <-->|"<b>in:</b> a list of buttons and fields<br/><b>out:</b> one of them, or none"| Picker
    Boss <-->|"<b>in:</b> clicks, typing, drawing, file changes<br/><b>out:</b> names of buttons and fields, screenshots"| Apps
  end
  Boss <-.->|"<b>in:</b> a name, or a few everyday words<br/><b>out:</b> a few results. You can turn this off"| Web["Web search"]
```

The two models never talk to each other, and neither can click anything. Everything goes through the Python in the middle.

### Why two models?

A language model answers by writing, so if you ask it which button to press, it can make one up. OneJev only does multiple choice: it gets a lettered list of what's on screen, and can only answer with a letter.

It's also better at it. In [my tests](docs/models-and-benchmarks.md#choosing-what-to-click), the decision model picked the right control 22 times out of 24. A small chat model got 13.

Before choosing, it's asked two other things: is the request clear, and is the right control even on this screen? If either answer is no, Caret doesn't click.

### Is it really local?

Yes. Both models run through [llama.cpp](https://github.com/ggml-org/llama.cpp) on your graphics card, or your processor if they don't fit. The rest is plain Python in [`agent.py`](src/caret/agent.py), with no cloud service or agent framework behind it. The one exception is [looking things up](#when-it-doesnt-know-something), which you can turn off.

### The life of a request

The models suggest, the Python decides, and a lot of requests never reach a model at all.

**First, Caret works out the steps:**

```mermaid
flowchart TD
  A["You type or speak a request"] --> B{"Does Caret know<br/>this wording?"}
  B -->|yes| E["One or more steps"]
  B -->|no| C["Language model suggests steps.<br/>It also knows which window is in front<br/>and what you just did"]
  C --> D{"Do the steps match<br/>what you asked?"}
  D -->|yes| E
  D -->|"no, or unclear"| Q["Caret asks what you meant"]
  E -->|"a name nobody here knows"| V["Checks the open folder, your files,<br/>then the window and a screenshot"]
  V -->|"one clear match"| J
  V -->|"a few, or not sure"| Q
  V -->|"nothing"| W["Looks the name up online,<br/>if that's allowed"]
  W --> Q
  Q -->|"you pick or type an answer"| B
  E --> F{"Is there a direct way<br/>to do this step?"}
  F -->|"no, it's inside an app"| G["See the next diagram"]
  F -->|yes| H{"Is it risky,<br/>or a guess?"}
  H -->|no| J["Caret does it, checks the result<br/>and saves it to history"]
  H -->|yes| I["Caret asks you"]
  I -->|Allow| J
```

**Inside an app, it goes one action at a time:**

```mermaid
flowchart TD
  R["Reads the buttons and fields<br/>in the window"] --> N{"Did you name it or count it?<br/><i>click Reply, open the first video</i>"}
  N -->|yes| H{"Is it a risky button?"}
  N -->|no| P["Language model looks at a screenshot,<br/>decision model reads the names.<br/>Together they pick one"]
  P -->|"picked one"| H
  P -->|"none fits, or it's unclear"| L["Looks up how, if that's allowed.<br/>Language model suggests<br/>up to 3 buttons on screen"]
  L --> Q["You pick one,<br/>or type its name"]
  Q --> H
  H -->|no| C["Clicks it and reads<br/>the window again"]
  H -->|yes| I["Caret asks you"]
  I -->|Allow| C
  C --> Z{"Finished?"}
  Z -->|yes| Done["Next step"]
  Z -->|no| X["Language model suggests what's next.<br/>If that fails, the decision model<br/>gets one try"]
  X -->|"has an idea"| H
  X -->|"out of ideas"| L
```

### Does it use screenshots?

Yes, in any app you let it use. They stay in memory on your PC, and are never saved or sent. Caret takes one:

- **To find something you describe,** such as `click the gear icon` or `open the video with the car`.
- **To answer a question** about what's in front of you, such as `what am I looking at?`. It reads the window's text as well.
- **In Paint,** to find an empty spot to draw in, and to see what you've drawn when you ask for `add more detail`.

A small model is bad at pointing. Asked where something was, it was right about half the time. So Caret, which already knows where every button is, puts a number on each one in the picture and asks "which number?". Icons with no name get a close-up each. The picture shows only the window you're working in, even if something else is covering it.

If you name a button exactly or count, as in `open the second video`, no picture is needed. If Caret looks and can't see what you mean, it asks.

[Follow one request from start to finish](docs/how-it-works.md), with the code behind each part.

### When it doesn't know something

Small models would rather guess than admit they don't know, so Caret looks things up. Your PC comes first and the web comes last. There are two cases.

**A name it doesn't know.** You type `open davinci`. Caret checks the folder you have open, then your own folders, then the names in the window, then a screenshot of it. If something might fit, it shows you and asks. Only when nothing does, it searches the web for that name, and the language model turns the results into a question with up to three answers.

**How to do something in an app.** You're in Gmail, you type `remind me about this tomorrow`, and no button is called that. Caret searches for `how to remind me about this tomorrow in Gmail`, and then offers buttons that are really on your screen, such as **Snooze**. Pick one, and it carries on from there.

In both cases:

1. **Python decides what may be sent.** A name can't look like a file, an address or a long number. A "how to" is sent only if every word is on [a fixed list of everyday words](src/caret/lookup.py), such as "move", "page" and "bigger", and only with the name of an installed app or a well-known website. `show the chat with Priya` isn't searched, because "Priya" isn't on the list.
2. **It uses** [Parallel](https://parallel.ai), which needs no key or account, or Google if you prefer.
3. **You choose.** Nothing opens and nothing is clicked until you do. If you answer that it's a file or a folder, Caret looks there and doesn't search again.

Web pages can say anything, so the results are never treated as instructions. They can only help word a question. A risky button still needs its own yes.

This is the one thing Caret does online by itself. It's on by default, and you can turn it off or make it ask first. If it can't search, it suggests buttons without the web's help. [Exactly what gets sent](#what-leaves-your-pc).

## You stay in control

- **Nothing risky without a yes,** unless you choose super user mode. You can also make Caret ask before every step.
- **Super user mode is up to you.** It's off by default. When it's on, Caret stops asking for permission, at your own risk. [What it skips](docs/privacy-and-safety.md#super-user-mode).
- **Each app needs your permission** the first time. You can also decide in advance, and block any app completely.
- **Your files are protected.** Caret works only in your personal folders, never replaces a file, and can undo a rename, move or copy.
- **Some apps are off limits:** common password managers, terminals and system tools. Caret never types passwords.
- **Text from the web isn't trusted.** It can't save a note or skip an approval.

Caret judges a button by its English name, so an unusual one can slip through. [See every rule, and where they can fail](docs/privacy-and-safety.md).

## What leaves your PC

There is no telemetry. Your screen, your files and your history are never sent anywhere. Caret goes online only for these:

| When | What is sent | Where |
| --- | --- | --- |
| First run | A download request | GitHub and Hugging Face |
| You use the mic, the first time | A download request for the speech model | GitHub |
| You look up or download another model | The model's name, and your token if you added one and the model has terms to accept | Hugging Face |
| **You name something Caret doesn't know** | **That name, without asking first** | **Parallel, or Google if you chose it. Nothing if web help is off** |
| You describe that name in your own words, such as `the video editor` | The name and your description, without asking first | The same service. Nothing if web help is off |
| You ask for something in an app and Caret can't tell how | `how to`, what you asked for and the app's name, without asking first. Only if every word is on a list of everyday words | The same service. Nothing if web help is off |
| You ask for a website or a search | The address or search words | That site, in your browser |
| You click **Search in my browser** or **Show how online**, or answer with something like `google it` | The words it showed you | Google, in your browser |

Every site and service you reach also sees your IP address.

**About the automatic search:** it also holds back anything you put in quotes or call "my", but a private name that looks like an app name can still be sent. To see a name before it's sent, turn on **Ask before searching**. That also stops "how to" searches. To stop all of it, set **Web help** to **Off**. Parallel may use search words for training, and it isn't clear that its terms cover apps like this one. [Read the details](docs/privacy-and-safety.md#web-help).

## Models and hardware

| Job | Recommended | Smaller |
| --- | --- | --- |
| Choosing what to click | [OneJev 1.6 4B](https://huggingface.co/mradermacher/OneJev1.6-4B-GGUF), 2.7 GB | [OneJev 1.6 0.8B](https://huggingface.co/mradermacher/OneJev1.6-0.8B-GGUF), 0.8 GB |
| Understanding requests | [Gemma 4 E2B](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF), 3.1 GB | [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF), 1.3 GB |
| Turning speech into words | Parakeet TDT 0.6B, about 460 MB | Parakeet CTC 110M, about 100 MB |

Gemma also needs a 1 GB add-on to look at screenshots. It uses the graphics card if there's room, as on my 8 GB one, where a look takes under a second. Otherwise it uses the processor, which takes about 3 seconds. The smaller Qwen model can't look at all, so with that one Caret goes by names and text.

The speech model is downloaded the first time you use the mic, and you can change it on the **Models** page. Speech is recognised on this PC. The recording is never saved.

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

- It understands English only, including speech.
- Speech is one short request at a time, not a long dictation.
- Games and some older apps have no buttons it can read. It can tell you what it sees there, but not click on it.
- Answers come from a small model. It can miss something or get it wrong, so check anything that matters.
- It has 19 simple drawings built in, such as a duck or a car, and can put them side by side. Anything else is a rough sketch, sometimes a very abstract one. "Add more detail" adds things from the same list, and its taste is questionable: it once parked a boat above a car.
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

To [Skydive](https://openai.com/index/meet-skydive/) and [Freefall](https://github.com/walidboulanouar/freefall) for the idea. Caret isn't connected to either. If you want Mac or Linux, a bigger planner, or a model that watches the screen as it changes, try Freefall. It can run locally too. Windows and Linux there are still a preview. And to [llama.cpp](https://github.com/ggml-org/llama.cpp) and the people who made the models, who did the hard part.

## License

[MIT](LICENSE). Fork it, change it, do what you like. The models and llama.cpp have their own licenses.
