**Caret can now see, and talk back.** Everything still runs on your own PC.

## What's new

- **Ask about what's on screen.** `what am I looking at?`, `when is my appointment?` and `what does this error mean?` get a written answer. Nothing is clicked.
- **Be vague.** `hmm`, `fix it` and `this isn't working` get a reply too. Caret looks for what's wrong and says what to try.
- **Describe things.** `click the gear icon`, `open the video with the car` and `click the yellow one` work in any app you allow. Before, Caret only looked at Paint.
- **One click means one click.** Caret no longer carries on when it isn't sure it has finished.

Screenshots stay in memory on your PC, and are never saved or sent. Answers aren't saved either, because they can repeat what was on your screen.

## Install

You need 64-bit Windows 10 (version 1809 or newer) or Windows 11, and about 7 GB of free space.

1. Download **`Caret-Setup-1.1.0.exe`** below and run it.
2. If you see **Windows protected your PC**, choose **More info**, then **Run anyway**. This appears because the installer isn't signed.
3. Let Caret download its AI models. This happens once and is about 7 GB.
4. Press `Alt+Shift+Space` in any app. `Alt+Shift+Backspace` stops it.

To check your download, run `Get-FileHash Caret-Setup-1.1.0.exe` in PowerShell and compare the result with `SHA256.txt` below.

If you have 1.0.0, quit it from the tray first, then install over it. Your settings and models stay.

## Good to know

- **It's still run by small AI models.** They can misread a screen, so check anything that matters.
- **Looking uses about 1 GB more graphics memory** on cards with 8 GB or more. On smaller ones it uses the processor, and takes about 3 seconds.
- **It can't click inside games** or other apps that don't tell Windows what's in them, but it can tell you what it sees.

[Guide](https://github.com/anupampatil44/caret/blob/v1.1.0/README.md) · [Privacy and safety](https://github.com/anupampatil44/caret/blob/v1.1.0/docs/privacy-and-safety.md) · [All changes](https://github.com/anupampatil44/caret/blob/v1.1.0/CHANGELOG.md) · [Help](https://github.com/anupampatil44/caret/blob/v1.1.0/docs/faq.md)
