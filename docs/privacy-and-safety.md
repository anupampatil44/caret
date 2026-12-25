# Privacy and safety

What Caret asks about, what it refuses, what leaves your PC, and how to delete everything.

## When Caret asks first

| Before it… | You see |
| --- | --- |
| Deletes a file or folder | What it is and where it is. It goes to the Recycle Bin |
| Changes a file's type, such as `.txt` to `.csv` | A warning that it may stop opening |
| Presses a button whose name suggests a risk | The button and the app. This covers words such as send, post, share, buy, pay, book, delete, install, sign in, allow, confirm, replace and restart |
| Presses an icon that has no name and that you call the trash, a bin, a cart or a cross | What you called it, and the app |
| Presses Enter after typing in any app but Notepad | A note that this may send what was typed |
| Changes a file or a Windows setting after guessing what a short request meant | "This is Caret's best guess at what you mean" |
| Uses an app for the first time, also just to answer a question about it | *Allow once*, *Always allow* or *No* |

Unless you turn on [super user mode](#super-user-mode), nothing happens until you choose. There is no time limit, and pressing Stop counts as no. If you're busy in another app when a question appears, it doesn't take the keyboard. Click its box or press your Caret shortcut to type an answer.

For more control, turn on **Settings > Approvals > Ask before every step**. To decide about an app before Caret uses it, or to block it, see [Permissions for each app](#permissions-for-each-app).

![An approval before deleting a file](images/approval.png)

**Where this can fail.** Caret judges a button by its name, in English. A risky button with an unusual name, or in another language, may not be caught. Watch Caret when the result matters.

## Permissions for each app

Under **Permissions**, search for any installed app and choose:

- **Allow:** Caret uses it without asking first. Risky actions still ask.
- **Ask:** Caret asks once in each task.
- **Never:** Caret doesn't open it, switch to it, close it or work in it, even in super user mode. That includes files, folders and websites that Windows would open in it. Caret tells you the app is set to Never and stops.

**Where Never can't help:**

- **Another app opens it.** If Caret clicks a link in an email, or presses Alt+Tab because you asked, a blocked app can come to the front. Caret still won't work in it.
- **Windows doesn't say what will open.** This happens when a file type has no default app, or an installed app takes over a website's links. The app may open, but Caret won't work in it.
- **The app has no window of its own name.** Control Panel, for example, opens inside File Explorer. Block File Explorer to stop work there.
- **The app's name changes,** such as when Blender 5.3 becomes 5.4. Set it again after an update like that.

## Super user mode

**Permissions > Super user mode** makes Caret go ahead without asking for permission. It's off until you turn it on and confirm, it stays on after a restart, and you use it at your own risk.

**What it skips:** everything in the table above, **Ask before every step** and **Ask before searching**. Those choices are kept, and apply again when you turn it off.

**What can go wrong:** Caret can misunderstand you or press the wrong button. A sent message, a payment or something deleted inside an app may be impossible to undo. Text in an email or on a page could also mislead the model that chooses buttons, and there would be no question to catch it.

**What still holds:**

- Apps you set to **Never** stay blocked, and so does everything under [What Caret won't do](#what-caret-wont-do).
- Stop works, and web help that is off stays off.
- Caret still asks what you meant when it can't tell, what to do when it's stuck, and whether to remember a preference.
- Caret still checks with you when one step takes more than 80 actions or 10 minutes. That's a limit, not a permission.
- **Activity** adds "Done without asking" to each step that would have asked.

**Turning it off** works at once, even during a task. A red **Super user** label shows in the bar and on the task card while it's on, and the main window shows a notice.

Only the switch in Caret's window turns it on. A request, a preference, a web result or a model can't, and it can't be turned on while a task is running. Like all settings it's kept in an ordinary file, so another program running under your Windows account could change it.

## What Caret won't do

- **Touch files outside your personal folders:** Desktop, Documents, Downloads, Pictures, Music and Videos. A link inside them that leads elsewhere doesn't count.
- **Replace a file.** If the name is taken, it stops.
- **Delete for good.** If a drive has no Recycle Bin, it doesn't delete.
- **Change a file that changed after you were asked.**
- **Run programs or scripts from your folders,** or rename a file into one.
- **Type or read passwords.**
- **Use terminals, the registry editor, Task Manager or common password managers,** such as 1Password, Bitwarden, KeePass, LastPass and Dashlane.
- **Press the Windows key,** or control apps running as administrator.

Renaming, moving and copying files can be undone from the card right after the task, until you start another one. So can new folders, volume changes and dark mode. Clicks and typing inside an app can't.

## What leaves your PC

Caret has no telemetry, no account and no server of its own. Your screen, your files and your history are never sent anywhere. Of your requests, only the words listed here are.

| When | What is sent | Where |
| --- | --- | --- |
| First run | A download request | GitHub and Hugging Face |
| You use the mic, the first time | A download request for the speech model | GitHub |
| You look up or download another model | The model's name | Hugging Face |
| You add a Hugging Face token, or use a model with terms to accept | Your token, and the model's name | Hugging Face |
| You name something Caret doesn't know and can't find on your PC | That name, without asking first. Never one with your Windows user name in it, or one you said is a file or folder | Parallel, or Google if you chose it. Nothing if web help is off |
| You describe that name in your own words, such as `the video editor` | The name and your description, without asking first | The same service. Nothing if web help is off |
| You ask for something in an app and Caret can't tell how | `how to`, what you asked for and the app's name, without asking first. Only if every word is on a list of everyday words | The same service. Nothing if web help is off |
| You ask for a website or a search | The address or search words | That site, in your browser |
| You click **Search in my browser** or **Show how online**, or answer with something like `google it` | The words Caret showed you | Google, in your browser |

Every site and service you reach also sees your IP address.

### Web help

Change it under **Settings > Privacy**.

![The Settings page, with shortcuts, approvals, memory and privacy](images/settings.png)

| Choice | How it works | What to know |
| --- | --- | --- |
| **Parallel** (default) | Sends the words to Parallel's search service | Parallel may use search words for training. See its [terms](https://parallel.ai/customer-terms) and [privacy policy](https://parallel.ai/privacy-policy). It isn't clear that its terms cover apps like this one, so access could stop |
| **Google** | Reads a normal results page in a hidden window, without your Google account or cookies | Google doesn't allow automated searches and may show a robot check. Caret then stops, and doesn't try to get past it |
| **Off** | Caret never searches by itself | It asks you what you meant |

The card shows each search while it runs:

![A card saying Searching the web for “obs”, with a Stop button](images/searching.png)

**What can be sent:** the unknown name from your request, at most 60 characters. If you answer Caret's question by describing it, such as `the video editor`, it searches once more for the name and your description together. That makes two searches at most for a name.

When you ask for something inside an app and Caret can't tell how, it may also search for `how to`, what you asked for, and the app's name, such as `how to make it black and white in Photos`. It does that only when:

- there are at most 10 words, and every one is on a fixed list of everyday words in [`lookup.py`](../src/caret/lookup.py). A name, a number, "my" or any other word means nothing is sent;
- the app is installed on your PC, or is a website Caret knows by name, such as Gmail. In a browser, Caret reads that name from the window's title, and sends nothing else from it;
- **Ask before searching** and **Ask before every step** are both off, or super user mode is on. Otherwise Caret suggests buttons without searching.

Parallel also gets a fixed phrase saying what to find, and Caret's version number.

**What is never sent:** the rest of your request, the rest of a window's title, screen text, screenshots, file contents, history or your notes.

**Names that are held back:**

- file names and paths, and the name of any file in your personal folders;
- email and web addresses;
- phone numbers and long numbers;
- anything in quotes, or that you asked Caret to type or send;
- anything you call "my", such as "my journal", and any description with "my" or "our" in it.

These rules look at how the words are written. **A private name that looks like an app name can still be sent.** Turn on **Ask before searching** to see the words first (super user mode skips this), or turn web help off.

**What comes back is treated as untrusted.** It can help word a question, and nothing more. It can't become a step by itself, save a note, skip an approval or turn on super user mode. An answer based on it can only open something, search for something, or use a button that's on your screen, and only after you pick it or type words that match it. A risky button still needs its own yes. Describing a name never opens your browser by itself. The text appears in **Activity** until Caret closes, so you can see what was used.

### The models

They run in a separate process on your PC, reachable only from your PC and protected by a new random key each time. Windows closes it if Caret crashes. Downloads are fixed to one exact version and checked by fingerprint, and Caret never runs code from a model's repository.

### Your Hugging Face token

You only need one for models whose maker asks you to accept terms. Without one, Caret looks up and downloads models without saying who you are.

- **Where it's kept:** Windows Credential Manager, under `Caret/huggingface`. It isn't in Caret's settings, history, exports or log. Other programs running under your Windows account can read it there, as with any saved Windows credential.
- **Where it goes:** only to `huggingface.co`, over a secure connection, and only for models with terms. Files come from other servers, which don't get the token.
- **How to remove it:** **Models > Hugging Face > Remove**. Uninstalling Caret removes it too if you choose to delete your data.

## What is stored, and where

Everything except a [Hugging Face token](#your-hugging-face-token) is in `%LOCALAPPDATA%\Caret`. Paste that into File Explorer's address bar to see it.

| Item | What's in it |
| --- | --- |
| `settings.json` | Settings, app permissions, how Caret read your notes, and offers you said no to |
| `memory.txt` | Notes you wrote, and useful findings Caret kept for next time, as plain text |
| `history.jsonl` | Each request as you typed or said it, its steps, result and time, and the graphics card or processor used |
| `models.json` | Which models you chose |
| `models\`, `runtime\` | The AI models and the program that runs them |
| `speech\` | The speech model. Recordings are not kept here |
| `caret.log` | Errors since Caret last started |

These are ordinary files and aren't encrypted, so anyone who can use your Windows account can read them. **History keeps your full request**, including any text you asked Caret to type.

What Caret read from your screen is different: the text is kept in memory for the last 50 tasks and is gone when Caret closes. Answers to your questions can repeat private text, so they're shown on the card and never saved. History only says that Caret answered.

**Recordings** from the mic stay in memory only while Caret turns speech into words. They are never written to disk, history, or the speech folder.

**Screenshots** are never saved, not even in memory after the model has looked. Caret takes one only of the window you're working in, only during a task, and only in an app you've allowed. Windows on top of it don't show up in the picture. A password shown as dots stays dots, but one you've made visible would be in the picture, like anything else on screen.

Each history entry carries a fingerprint of the one before, so an edited entry, or one removed from the middle, shows when you export. This catches accidents and simple edits. It can't stop someone from rebuilding the whole file.

## Deleting it

| To delete | Do this |
| --- | --- |
| History | **Settings > Privacy > Delete history**. Caret asks once, because it can't be undone |
| Notes | **Settings > Memory**: delete a line and save, or choose **Forget everything** |
| A model you added | **Models > Remove** |
| Everything | Uninstall from **Settings > Apps > Installed apps** in Windows, and answer **Yes** when asked about models, settings and history. You can also quit Caret and delete the folder above |

## Reporting a security problem

Please don't put the details in a public issue. Open an issue that says only that you found a security problem, and ask for a private way to share it.
