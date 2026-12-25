# Troubleshooting and FAQ

- [Installing](#installing)
- [Using Caret](#using-caret)
- [Speed and models](#speed-and-models)
- [Privacy](#privacy)
- [Other agents](#other-agents)
- [Reporting a problem](#reporting-a-problem)

## Installing

### Windows says "Windows protected your PC"

The installer isn't signed, because a signing certificate costs money. Choose **More info**, then **Run anyway**.

To check your download first, open PowerShell in your Downloads folder and run:

```powershell
Get-FileHash Caret-Setup-1.2.0.exe
```

The result should match `SHA256.txt` on the [release page](https://github.com/anupampatil44/caret/releases/latest). Capital letters don't matter.

### The download stopped

Open Caret and choose **Try again**. It carries on from where it stopped. The models are about 7 GB, and Caret needs about 1 GB more free while it downloads.

### Can I use it on a PC without internet?

Setup needs the internet once. The first time you use the mic, Caret also downloads a speech model. After that, everything works offline except web help, looking up models, and opening websites.

### How do I update or remove it?

To update, run the newer installer. Your settings, history and models stay. To remove Caret, use **Settings > Apps > Installed apps** in Windows. It asks whether to delete your models, settings, notes and history too.

## Using Caret

### The shortcut does nothing

Another app may already use it. Open Caret from the Start menu or the tray and look at **Settings**: a warning appears if a shortcut isn't working. Click the keys there and press new ones. Two of Ctrl, Alt and Shift with almost any key works, and so does Ctrl+Space. If the keys can't be used, Caret says why next to the button and keeps the old ones. **Reset** brings the default back. If your usual keys are taken at startup, Caret tries two spare pairs by itself, so check there which one it's using.

### It opens the wrong email, browser or app

Tell it once. Open **Settings > Memory** and write a note such as `My email is Gmail. Open it in Chrome.`, or type `remember that my email is Gmail in Chrome` in the bar. Caret also writes a note when it finds something useful, such as which calendar you use. The page shows what it understood, so you can reword or delete a note.

### How do I keep it running, or stop it?

Caret waits in the tray, next to the clock. Closing the window keeps it running, so the shortcut still works. To stop it, right-click the tray icon and choose **Quit**. Windows may hide the icon behind the small arrow.

To have it ready after you sign in, turn on **Start with Windows** in **Settings**, or on the last page of setup.

### The bar opens as a blank box

Caret checks that the bar was really drawn each time it opens, and loads it again if not. If you still see a blank box, please [report it](#reporting-a-problem) with `caret.log`, which notes each time this happens.

### Caret says it couldn't find an app

It finds apps in the same list as **All apps** in the Start menu. Try the full name you see there. Terminals and system tools are left out on purpose.

### It asked a question instead of doing the task

It wasn't sure, and it does nothing when it isn't sure. These help:

- Name the thing: `delete old-draft.txt`, not `delete the old one`.
- Put text to type in quotes: `type "see you at noon" in the message field`.
- Use the name on the button: `click Reply all`.
- Ask for one thing at a time.

### A question appeared but I can't type in it

You were using another app, so Caret left the keyboard there. Click the box or press your Caret shortcut, then type.

### How do I speak a request?

Turn on **Settings > Voice input**. Opening the bar with the shortcut starts listening if **Mic on when the bar opens** is on. Speak, and the words appear in the bar. Pause for 2 seconds, or press Enter. While it is listening, the mic button becomes **Stop listening**. The first use downloads a speech model. You can change that model on the **Models** page. **Stop listening when I type** decides whether typing cancels the mic. Windows may also ask for microphone permission. The recording stays in memory only until Caret has the words.

### The mic does nothing

Check **Settings > Voice input**, and that the mic on the bar is on. Windows may also need to allow the microphone. If the first download failed, open the bar and try the mic again.

### How do follow-ups work?

After a task, the card on the side stays. Ask for the next step there, by typing or speaking. **Clear** forgets that sitting. **Activity** still keeps the tasks you already ran, until you delete history.

### A question appeared. Can I answer by voice?

Yes, if the mic is on. You can pick Yes or No, or say or type a more specific answer.

### Scroll did nothing

Caret first sends Page Down or Page Up. If the page does not move, as on Spotify, it scrolls with the mouse wheel over that page. Clicking into the window first is not needed: Caret brings it forward and gives the page the keyboard.

### It got stuck partway

Caret asks what to do when nothing it tries changes the screen, or when one step takes more than 80 actions or 10 minutes. The card says what is done and what isn't. Pick one of the buttons it suggests, let it try again, choose **Show how online**, or choose **Stop here** and finish by hand. You can also press `Alt+Shift+Backspace` at any time: that stops the task and puts Caret away.

### How do I close it completely?

The **X** only closes the window. Caret stays in the tray, next to the clock, so your shortcut keeps working. To close it completely, right-click its tray icon and choose **Quit**. That also unloads the models.

### It can't see anything in my app

Caret can only click what an app describes to Windows. Games, drawing canvases and some older apps describe little or nothing. Caret can still look at them and tell you what it sees, but it doesn't click on a guess. Paint is the exception: it draws only where the picture is empty. It also can't work with apps running as administrator.

### "Documents already has something called…"

Caret never replaces a file. Choose another name.

### Can I undo what it did?

Renames, moves, copies, new folders, volume changes and dark mode have an **Undo** button on the card until you start another task. Deleted files are in the Recycle Bin. Clicks and typing inside an app can't be undone by Caret, though the app's own `Ctrl+Z` often works.

### Does it work in other languages?

Not properly. It understands English requests, and it recognizes risky buttons by their English names. **On a PC set to another language, don't rely on it to ask before pressing a risky button.**

## Speed and models

### Does it need a graphics card?

No. It's slower without one: 6 to 7 seconds to choose a click, compared with about 1 second on the RTX 4060 laptop we tested. Many tasks, such as opening apps and moving files, need no model at all. The smaller models under **Models** help too, but make more mistakes.

### Does it work with AMD or Intel graphics cards?

It should use a separate Radeon RX, Radeon Pro or Intel Arc card, but **nobody has tested that yet**. If the card fails, Caret switches to the processor. Graphics built into a processor are skipped, because they were slower than the processor itself in our test. If you try it, please [tell us how it went](https://github.com/anupampatil44/caret/issues).

### How much memory does it use?

With a graphics card, the two recommended models take about 4.6 GB of its memory and 2.3 GB of normal memory, plus about 1 GB for the part that looks at pictures. Without one, they need normal memory instead. They're unloaded after 3 minutes without use, or after about 30 seconds if you close the bar without asking for anything. To unload them at once, choose **Models > Free memory now**. We haven't measured the smallest PC it works on.

### Can I use a different model?

Yes. See [Models and benchmarks](models-and-benchmarks.md#using-another-model).

### A model asks me to accept terms

Its maker wants you to agree to them on Hugging Face first. The card under **Models** shows the three steps: accept the terms in your browser, add a Read token, then check again. [More about these models](models-and-benchmarks.md#models-that-ask-you-to-accept-terms).

If it still doesn't work, the card says why. Usually the terms were accepted with a different account from the one that made the token, or the maker hasn't approved you yet.

## Privacy

### Is it completely private?

Your screen and files are never sent anywhere. Two things go to a search service by default: a name Caret doesn't know, with your description if you explain it, and `how to` questions about an app, if they contain only everyday words. You can turn both off. [Everything that leaves your PC is listed here](privacy-and-safety.md#what-leaves-your-pc).

### Does it record my screen?

No. During a task, it may take a single screenshot of the window you're working in, so the language model on your PC can find something or answer you. It does that only in apps you've allowed. Screenshots are never saved or sent.

### What does it remember?

Your settings, the notes in **Settings > Memory**, and a history of what you asked. Memory keeps what you write and useful findings, such as which calendar you use. It is not a log of every task. Notes are never sent to a web search. [Here is where it's kept and how to delete it](privacy-and-safety.md#what-is-stored-and-where).

## Other agents

### How is this different from Freefall?

[Freefall](https://github.com/walidboulanouar/freefall) gives one planner the screen and asks it to write the next click. That planner can be a cloud model or a local one through Ollama, LM Studio or vLLM. A decision model, which can be Jev, answers short questions such as whether a step is done or risky. Caret uses OneJev, a local Jev model, to pick the click itself, from a list of buttons that are really there. Freefall's full app is on Mac. Its Windows and Linux builds are a preview. Caret is a Windows app, and it ships its own models.

## Reporting a problem

[Open an issue](https://github.com/anupampatil44/caret/issues) with:

- what you typed or said, and what happened instead;
- your Windows version, and your graphics card if it's about speed;
- anything useful from `caret.log`. Paste `%LOCALAPPDATA%\Caret` into File Explorer to find it.

**Check for private details first.** Requests, file names and the log can contain them.
