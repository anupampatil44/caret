**Caret now looks on your PC before it asks the internet.** Say `open my resume` and it opens your resume, instead of searching the web for one.

## What's new

- **Finds your files by roughly what they're called.** `open anupams resume` finds `Anupam_s_Resume.pdf`. If it's in the folder in front of you, it opens. If it's somewhere else, or several files fit, Caret shows you and asks.
- **The web comes last.** Caret checks the open folder, your own folders, the window in front and then a screenshot of it. It searches online only when none of them fit.
- **It listens to your answers.** Reply `in downloads` or `the pdf one` and it looks there. Before, it went back to the web or opened something else.
- **Opens files in File Explorer.** It used to only select them.
- **More private.** A name with your Windows user name in it is never searched for online.

## Install

You need 64-bit Windows 10 (version 1809 or newer) or Windows 11, and about 7 GB of free space.

1. Download **`Caret-Setup-1.1.1.exe`** below and run it.
2. If you see **Windows protected your PC**, choose **More info**, then **Run anyway**. This appears because the installer isn't signed.
3. Let Caret download its AI models. This happens once and is about 7 GB.
4. Press `Alt+Shift+Space` in any app. `Alt+Shift+Backspace` stops it.

To check your download, run `Get-FileHash Caret-Setup-1.1.1.exe` in PowerShell and compare the result with `SHA256.txt` below.

If you have an older version, quit it from the tray first, then install over it. Your settings and models stay.

## Good to know

- **It never opens programs or scripts from your folders.** Open those yourself.
- **It looks at one window at a time,** the one in front.
- **It's still run by small AI models.** They can misread a screen, so check anything that matters.

[Guide](https://github.com/anupampatil44/caret/blob/v1.1.1/README.md) · [Privacy and safety](https://github.com/anupampatil44/caret/blob/v1.1.1/docs/privacy-and-safety.md) · [All changes](https://github.com/anupampatil44/caret/blob/v1.1.1/CHANGELOG.md) · [Help](https://github.com/anupampatil44/caret/blob/v1.1.1/docs/faq.md)
