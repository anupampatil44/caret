# Models and benchmarks

Which models Caret uses, what they were compared with, how well they did, and how to try your own.

**In short:** the recommended pair is OneJev 1.6 4B for clicks and Gemma 4 E2B for language. OneJev is a local Jev decision model, and it is the one that picks the click. It was clearly the most accurate at that. The language models were much closer, and Gemma was chosen because it's lighter, not because it scored highest. Speech uses Parakeet TDT 0.6B, with Parakeet CTC 110M as the smaller option.

## How to read these numbers

- Everything was measured on **one laptop** with an NVIDIA RTX 4060 (8 GB) on 23 December 2026, using the scripts in [`benchmarks`](../benchmarks).
- The tests are **small, and were written for this project**. They show what to expect from Caret. They don't rank these models in general.
- **A difference of one or two cases means nothing.** The same Gemma model got 28 of 34 on the graphics card and 26 on the processor.
- **The language scores are flattering.** The instructions were improved after seeing mistakes on these same requests, mostly while using Gemma and Qwen. Expect new requests to do somewhat worse.
- AMD and Intel graphics cards haven't been tested.

## Choosing what to click

24 cases where one control is the right next step, and 7 where Caret should stop instead. These run through the same code as the app.

| Model | Right control | Right to stop | Stopped when it shouldn't | Typical time |
| --- | --- | --- | --- | --- |
| **OneJev 1.6 4B** (recommended) | **22 of 24** | 5 of 7 | 0 | 0.9 s |
| vllm-d3-mini | 20 of 24 | 5 of 7 | 3 | 0.7 s |
| vllm-d3-nano | 18 of 24 | 7 of 7 | 2 | 0.3 s |
| **OneJev 1.6 0.8B** (smaller option) | 17 of 24 | 6 of 7 | 0 | 0.3 s |
| Kev 4B | 16 of 24 | 6 of 7 | 3 | 0.8 s |
| d1 3B | 14 of 24 | 7 of 7 | 5 | 0.7 s |
| Qwen3.5 2B (general chat model) | 13 of 24 | 5 of 7 | 3 | 0.5 s |
| vllm-d3-lite | 12 of 24 | 7 of 7 | 5 | 0.2 s |
| Decider 2B v12 | 11 of 24 | 7 of 7 | 8 | 0.4 s |
| Kev 0.8B | 8 of 24 | 7 of 7 | 13 | 0.3 s |

Some of these were made to be asked in another way, and may do better in their own setup. A model that stops too often is annoying, and one that never stops is risky. In the two cases where OneJev 4B should have stopped, it chose **Send** once, which Caret asks about unless super user mode is on, and **New mail** once.

## Understanding requests

Follow-ups such as `also add eggs` were tried separately, on 15 requests written for this. Telling the model what is in front and what was just done took it from 5 right to 12. The instructions were adjusted on those same 15, so expect less in real use.

**Vague** is 36 short, casual or misspelt requests, such as `the wifi keeps dropping`. **Steps** is 34 bigger ones, such as `rename draft.docx to final.docx and put it in Pictures`. **Questions** is 18 requests Caret can't understand, using made-up search results. It counts how often one of the answers offered was the right one.

"Refused" and "unsure" mean Caret noticed a problem and did nothing. "Wrong" means it would have carried on.

| Model | Vague: right / unsure / wrong | Steps: right / refused / wrong | Useful questions | Graphics memory |
| --- | --- | --- | --- | --- |
| **Gemma 4 E2B** (recommended) | 32 / 1 / 3 | 28 / 4 / 2 | 14 of 18 | 1.6 GB |
| Qwen3.5 4B | **33 / 2 / 1** | 29 / 3 / 2 | 15 of 18 | 3.0 GB |
| Nanbeige 4.3 3B | 31 / 3 / 2 | **30 / 2 / 2** | 15 of 18 | 3.7 GB |
| **Qwen3.5 2B** (smaller option) | 29 / 1 / 6 | 28 / 2 / 4 | 13 of 18 | 1.4 GB |
| LFM2.5 2.6B | 30 / 5 / 1 | 16 / 11 / 7 | not measured | not measured |
| LFM3 1.7B | 29 / 5 / 2 | 17 / 9 / 8 | not measured | not measured |
| Granite 4.2 3B | 27 / 9 / 0 | 23 / 4 / 7 | not measured | not measured |

**Why Gemma?** Qwen3.5 4B and Nanbeige scored about the same or slightly higher. But OneJev already takes 2.9 GB of the card, and Gemma needs about half as much as either of them. It's also quicker without a graphics card: about 1.8 s per request, compared with 3.4 s for Qwen3.5 4B. If you have a card with room to spare, Qwen3.5 4B is worth trying.

**With real search results**, Gemma's questions did worse: 13 and 12 of 18 in two runs, compared with 14 with made-up ones. The code that cleans up the results changed between those two runs, and real results change by themselves too.

## Everyday requests

These are requests such as `open my email in chrome`, `check my calendar` or `gmail chrome`, with some typos. "Right" also counts asking **Which email do you use?**, because people really do use different ones. Caret should handle them without a model.

| | Right | Unsure | Wrong |
| --- | --- | --- | --- |
| 42 requests, before this was built, with Gemma | 14 | 18 | 10 |
| The same 42 now, without a model | 42 | 0 | 0 |
| 20 more, written after the code, first try | 14 | 6 | 0 |
| The same 20 after a fix | 20 | 0 | 0 |

The third row is the fairest guess at how it does with wordings it hasn't seen.

**Do saved notes confuse the language model?** They did at first. With ten notes in front of every request, **Steps** fell from 28 to 24 right. Caret now sends only hints that share a word with the request. With the same ten notes, **Vague** is 33 / 1 / 2, **Steps** is 28 / 4 / 2 and **Questions** is 14 of 18, about the same as without notes.

## Other tests

| Test | Result |
| --- | --- |
| Finding a Windows setting from everyday words, 20 requests | 19 right, 1 wrong page |
| Leaving unrelated requests alone, 12 requests | 11 right, 1 wrong page |
| Answers typed in your own words, 26 exchanges with made-up search results | 20 right, 1 asked again, 5 wrong |
| Whole tasks in real apps, 13 tasks | 11 done |

The whole-task test moves real windows and types. It covers Calculator, Notepad, files, Settings and Paint, with the recommended models. **The first run got 9 of 13.** It turned up two bugs in Caret, now fixed: it called a task done after only opening the app, and it once opened eight settings pages for one vague request. The cat and rabbit drawings failed that time because the test had left its duck open.

The two it still misses are switching Calculator to standard and to scientific mode. The modes are behind a menu button, and the decision model doesn't work that out. It usually asks what you mean, but in one run it pressed the wrong button and thought it was finished.

## Speed

| | Graphics card (RTX 4060) | Processor |
| --- | --- | --- |
| Choosing one click | about 1 s | 6 to 7 s |
| Turning a request into steps | 0.5 to 0.9 s | about 2 s |

The laptop's built-in Intel graphics took about 12 s per click, slower than its processor, so Caret skips built-in graphics.

Caret starts loading the models when you open the bar, and unloads them after 3 minutes without use, or after about 30 seconds if you close the bar without asking for anything. **Models > Free memory now** unloads them at once. Many requests need no model at all: see [How Caret works](how-it-works.md).

## Speech models

The first time you use the mic, Caret downloads a speech model from the sherpa-onnx project. Recognition stays on this PC.

| Model | Size | Use |
| --- | --- | --- |
| **Parakeet TDT 0.6B** (recommended) | about 460 MB | The more accurate English model |
| **Parakeet CTC 110M** (smaller) | about 100 MB | Faster, and makes more mistakes |

Change it on the **Models** page. The recording stays in memory only until Caret has the words.

## Using another model

1. Open **Models** in Caret.
2. Paste a Hugging Face link, or type `owner/name`, under the job you want to change.
3. Read the card. It shows the size, license and download count, whether the model suits the job, and whether it fits on your graphics card. Nothing has been downloaded yet.
4. Choose a version and download it.

![The card shown before a download](images/models.png)

Caret then asks it a few easy questions: six for a decision model, four for a language model. If it misses more than one, Caret keeps your current model unless you say otherwise. **This only catches broken models.** vllm-d3-lite passed it with full marks, and still got only 12 of 24 above.

What works:

- **Decision model:** System One models, and Qwen-style chat models that can answer with a single letter.
- **Language model:** chat models that can follow instructions, often with *Instruct* or *it* in the name.
- **Files:** a single `.gguf` file from a public repository. Models split into parts don't work. If a model has no such file, Caret looks for a version that says it's made from it, and shows who published it. The original's licence still applies.

### Models that ask you to accept terms

Some makers, such as Google and Meta, want you to accept their terms on Hugging Face first. The card says so before anything is downloaded, and takes you through it:

1. **Accept the terms.** Caret opens the model's page in your browser. Sign in, read the terms and accept them there. Some makers approve each person, which can take a while.
2. **Add a token.** Create a **Read** token on Hugging Face and paste it into the card. You only do this once. Caret refuses Write tokens, because it never needs to change anything in your account.
3. **Check again.** When Hugging Face says you have access, the download button turns on.

To remove the token, use **Models > Hugging Face > Remove**. To cancel it everywhere, also delete it in your [Hugging Face settings](https://huggingface.co/settings/tokens). [How the token is kept](privacy-and-safety.md#your-hugging-face-token).

Approvals, limits and privacy rules are in Caret's own code, so they stay the same with any model.

## Run the tests yourself

Set up the project as in [Contributing](../CONTRIBUTING.md), and let Caret download its models first.

| Command | What it tests | Good to know |
| --- | --- | --- |
| `python benchmarks/picker.py` | Choosing what to click | |
| `python benchmarks/everyday.py` | Everyday requests | `--no-model` needs no download |
| `python benchmarks/vague.py` | Vague requests | |
| `python benchmarks/steps.py` | Requests with several steps | |
| `python benchmarks/clarify.py` | Questions | `--live` sends ten app names to Parallel |
| `python benchmarks/typed.py` | Answers typed in your own words | |
| `python benchmarks/next_action.py` | Carrying on inside an app after the first click | |
| `python benchmarks/drawings.py` | Drawing ten subjects | Saves pictures for you to judge |
| `python benchmarks/settings.py` | Finding Windows settings | |
| `python benchmarks/devices.py` | Speed of each graphics card and the processor | |
| `python benchmarks/resources.py` | Memory and processor use, working and idle | |
| `python benchmarks/lifecycle.py` | Whether Quit or a crash leaves anything running | Starts a separate hidden copy of Caret |
| `python benchmarks/live.py` | Whole tasks in real apps | **Moves windows and types on your PC** |

Add `--processor` to leave the graphics card out, except with `devices.py`. Add `--notes` to the everyday, vague, steps and questions tests to run them with ten saved notes. All but the last three also take model files, given by their place in Caret's models folder:

```powershell
.venv\Scripts\python benchmarks\steps.py --show added\unsloth--Qwen3.5-4B-GGUF\Qwen3.5-4B-Q4_K_M.gguf
```

Results from other PCs are very welcome, especially with AMD or Intel graphics cards.
