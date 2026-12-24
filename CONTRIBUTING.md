# Contributing

I made this for fun and I'm not sure how actively I'll work on it. **If you want to take it somewhere, fork it.** You don't need to ask.

Issues and pull requests are welcome too, but I may be slow to reply. Small fixes are the easiest to say yes to. Results from AMD and Intel graphics cards would be especially useful, because nobody has tested them yet.

AI-written code is fine, since most of this is. Just read it and test it first.

## Set up

You need Windows 10 or 11 and Python 3.11 or newer.

```powershell
git clone https://github.com/anupampatil44/computer_use_model_playground.git
cd computer_use_model_playground
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m caret                      # the app
.venv\Scripts\python -m caret "open Calculator"    # one request, from the terminal
.venv\Scripts\python -m pytest
```

The app downloads its models, about 6 GB, the first time you open it. The tests don't need them. They also never touch your real settings or history, and they don't click or type on your PC.

[How Caret works](docs/how-it-works.md) explains which file does what.

## Rules that keep people safe

Please keep these true. If a change needs to bend one, say so clearly in the pull request.

- **Models only suggest.** Approvals, permissions and limits live in ordinary code, never in a prompt.
- **Risky actions ask first**, unless the user turned on super user mode, and what was shown is exactly what gets done.
- **Text from the web and from other apps is untrusted.** It can't become a step, save a note or skip an approval.
- **Files stay safe.** Personal folders only, never replace, delete only to the Recycle Bin.
- **Nothing new leaves the PC** without being listed in the README and the [privacy page](docs/privacy-and-safety.md).
- **No telemetry.**

## Making a change

- Keep it small, and match the code around it. Prefer the standard library to a new dependency.
- Add a test for each bug you fix, and for anything that touches files, approvals or privacy.
- Write messages in plain words that say what happened and what to do next.
- If you change a prompt, a check or a model, run the matching [benchmark](docs/models-and-benchmarks.md#run-the-tests-yourself) before and after, and put both results in the pull request.

Two easy places to start in `src/caret`:

- **A website or app name Caret should know:** `SITES` and `ONLINE` in `sites.py`. Everyday words, such as "inbox", are in `EVERYDAY` there.
- **A Windows setting it should open:** `PAGES` in `actions.py`.

## Pictures

If you change how the app looks, retake the pictures. Both scripts use sample data and need Microsoft Edge.

```powershell
.venv\Scripts\python docs\screenshots.py    # the still pictures
.venv\Scripts\python docs\demo.py           # the moving one, about a minute
```

Please don't add pictures of your own screen. They can show private names and files.

## Build the installer

Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) with `winget install JRSoftware.InnoSetup`, then run:

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

This makes `dist\Caret-Setup-<version>.exe` and checks that the packaged app starts.

## Publish a release

1. Change the version in `src/caret/__init__.py`.
2. Add it to `CHANGELOG.md`, and write `docs/release-notes-<version>.md`.
3. Push a matching tag, such as `v1.0.0`.

GitHub Actions then runs the tests, builds the installer and publishes it with those notes and a `SHA256.txt`.

## License

Your contributions are shared under the [MIT license](LICENSE).
