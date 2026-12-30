# Using Parachute

## First run

You need Python 3.11 or later and Chrome or Chromium. Install with `uv tool install git+https://github.com/AnnaofArendelle/parachute`, and update with `uv tool upgrade parachute-cli`. Parachute runs on macOS and Linux; Windows is not supported yet.

Parachute drives a Chrome that listens on a debugging port, in background tabs that never come to the front: a link, form or `window.open` that would open a new window loads in the run's own tab instead, and a file input's native file picker is never shown. Start a Chrome with a profile of its own, so it never touches your everyday browser:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --remote-debugging-port=9222 --user-data-dir="$HOME/.parachute/chrome"   # macOS
google-chrome --remote-debugging-port=9222 --user-data-dir="$HOME/.parachute/chrome"                                                 # Linux
```

`parachute doctor` then checks Chrome and the model sign-in without calling the model. A first task:

```bash
parachute run "Open the Mystery category and find the price of 'Sharp Objects'." --start https://books.toscrape.com/
```

```
[task] done in 3.3s, 2 steps, $0.0038 API-equivalent
  answer: 'Sharp Objects' costs £47.82.
```

## Commands and flags

Every command and flag. `parachute COMMAND --help` prints a command's own.

| Command | What it does |
|---|---|
| `run "GOAL"` | does one or more tasks now, each in a new background tab |
| `start "GOAL"` | starts tasks in the background and prints an id for each at once |
| `status ID` | where a started run is (page, last steps, notes, time, cost), or its result |
| `wait ID` | blocks until a started run ends and prints its result as JSON |
| `resume ID` | carries on a run that stopped, in the tab a hand-off left open or from its last page |
| `steer ID "TEXT"` | tells a running run something, which it reads at its next step |
| `stop ID` | stops a running run at its next step |
| `page ID` | the page a run is on or stopped on, or an earlier one |
| `runs` | recent started runs, newest first, and whether each is still running |
| `doctor` | checks Chrome and the model sign-in, spending nothing |
| `modes` | lists the modes |
| `replay LOG` | renders a run's saved frames as a GIF, WebP or MP4 |
| `eval` | runs the eval tasks and scores success, time and cost |
| `report RESULTS...` | makes tables of speed, success and cost from eval results |

`parachute --version` prints the version, and the commit when Parachute was installed from git.

### run and start

| Flag | What it does |
|---|---|
| `--task FILE` | takes the tasks as JSON instead of a goal: an object, an array or one per line; `-` reads stdin |
| `--start URL` | the page to open first |
| `--hints TEXT` | tips for the model |
| `--id NAME` | a label for the saved log |
| `--no-goto` | forbids typing URLs after the start page |
| `--read-only`, `--no-read-only` | refuses risky clicks (the default), or lets the run press them |
| `--approve TEXT` | lets one refused click through, once, by its exact label (repeatable) |
| `--gate` | stops at a risky click not approved, with status `handoff`, instead of refusing it |
| `--act` | does the task up to its last step (forms, carts, checkouts), then stops with status `handoff` at a click that spends, sends, posts, books, submits, deletes or cancels, unless `--approve` names it, and at a button that signs in, which you press yourself |
| `--file PATH` | a file the run may upload (repeatable) |
| `--out FILE` | a JSON-lines file for the items the run saves |
| `--timeout SECONDS` | stops the run after this long (status `timeout`) |
| `--max-cost USD` | stops before a step once this much is spent, at API prices (status `over_budget`) |
| `--max-steps N` | stops after this many model turns (default 25); the last one takes only an answer |
| `--keep-tab` | leaves the tab open at the end |
| `--timeline` | includes the step timeline in the result |
| `--parallel N` | `run` only: how many tasks run at once (default 4) |
| `--json` | `run` only: prints each result as one JSON line and nothing else |
| `-q`, `--quiet` | `run` only: no progress lines on stderr |

`run`, `start` and `eval` also take these, and `doctor` takes `--api`, `--model`, `--base-url`, `--auth-file` and `--cdp`:

| Flag | What it does |
|---|---|
| `--mode MODE` | `basic`, `standard`, `fast` (the default) or `unlimited` |
| `--api API` | the decision API: `codex`, `openai`, `openrouter` or `chat` (default `$PARACHUTE_API` or `codex`) |
| `--model NAME` | the model (default `$PARACHUTE_MODEL` or `gpt-6.1-terra`) |
| `--base-url URL` | the API's base URL, required for `--api chat` |
| `--auth-file FILE` | the Codex `auth.json` to read the sign-in from (default `$PARACHUTE_CODEX_AUTH` or `$CODEX_HOME/auth.json`) |
| `--effort LEVEL` | overrides the mode's reasoning effort |
| `--set KEY=VALUE` | overrides any mode setting (repeatable) |
| `--cdp URL` | Chrome's debugging address (default `$PARACHUTE_CDP` or `http://127.0.0.1:9222`) |
| `--save-dir DIR` | where frames and page reads are kept; `none` keeps nothing (default `$PARACHUTE_SAVE_DIR` or `~/.parachute/captures`) |
| `--viewport WxH` | the tab's size (default 1280x800) |

### The other commands

| Command | Flag | What it does |
|---|---|---|
| `status` | `--json` | prints JSON instead of text |
| `status` | `-f`, `--follow` | prints again as the run moves, until it ends |
| `wait` | `--timeout SECONDS` | how long to wait |
| `resume` | `--approve TEXT` | approves a risky click by its label (repeatable); in a run that stops for approval, only while the tab it left open still stands |
| `resume` | `--say TEXT` | what to do next: a new task in the same tab for a run that had finished (started with `--keep-tab`), else a word on the task it had |
| `resume` | `--timeout`, `--max-cost`, `--max-steps` | the new run's limits |
| `stop` | `--why TEXT` | the reason the result will give |
| `page` | `--step N` | the page the run read at step N |
| `page` | `--save-dir DIR` | where the screenshot and text go |
| `page` | `--json` | prints JSON instead of text |
| `runs` | `--limit N` | how many runs to list (default 20) |
| `runs` | `--json` | one JSON line for each run |
| `replay` | `--out FILE` | the output file: `.gif`, `.webp` or `.mp4` (default `replay.gif`) |
| `replay` | `--speed N` | playing speed (default 1) |
| `replay` | `--width N`, `--fps N` | pixels wide (default the frames' own) and frames a second (default 10) |
| `replay` | `--title TEXT` | the replay's title |
| `replay` | `--start-at TEXT` | begins at the first action this names, with the clock at 0.0 |
| `replay` | `--end-at TEXT` | ends at the first later action or page this names |
| `eval` | `--tasks FILE`, `--only IDS` | the tasks file (default `evals/tasks.json`), and only these task ids, comma-separated |
| `eval` | `--modes LIST`, `--repeat N` | the modes to run (default all four), and how many times |
| `eval` | `--out DIR`, `--label TEXT` | the results folder (default `evals/results`), and a tag for these rows |
| `report` | `--baseline FILE` | a baseline JSON to compare against |
| `report` | `--label TEXT`, `--only IDS` | only rows with this label (default the unlabelled rows), and only these task ids |

## From an agent

Any agent that can run a shell command can use Parachute, including Claude Code, Codex and Hermes Agent. With `--json`, Parachute prints one result object per task with these fields: `id` (the run's id, for `status`, `page`, `wait` and `resume`, as from `start`), `status`, `reason`, `answer`, `final_url`, `wall_s`, `steps`, `cost_usd`, `notes`, `log`, `image`, `page_text`, `tab`, `pages`, `key_pages`, `downloads`, `out` and `saved`.

`image` is a full-page screenshot of the page the run ended on, taken as it ended, so a total or a confirmation at the bottom of the page is in it. `page_text` is that page's text in a file beside it. Both go under `--save-dir` (default `$PARACHUTE_SAVE_DIR` or `~/.parachute/captures`). `tab` is set when the tab was left open: after a hand-off, or with `--keep-tab`. A download is saved by Chrome's own setting; `$PARACHUTE_DOWNLOADS` tells Parachute where that is when it is not `~/Downloads`.

The last page is not always the one that matters, so the result also lists `pages`, every page the run read (step, title, URL, and the paths of its saved picture and text), and `key_pages`, the pages the model marked as holding what was asked for, each with a full-page picture taken when it was marked and a line saying why. A hand-off's page is always a key page. `parachute page ID --step N` gives any of them.

`status` is one of:

- `done`
- `failed`: the model gave up, and `reason` says why
- `max_steps`: it ran out of steps; `answer` holds what it had found by then
- `timeout`
- `over_budget`
- `stopped`: `parachute stop` asked it to
- `handoff`: a plugin or the gate stopped it for a person's step, and left the tab open; `handoff` says why
- `error`

The exit code follows the status:

| Exit code | Meaning |
|---|---|
| 0 | done |
| 1 | failed or out of steps |
| 2 | bad arguments, such as a run id that does not exist or a task file that can't be read |
| 3 | timeout, over budget or stopped |
| 4 | error, including a problem setup must fix, such as no Chrome, no sign-in or a used-up usage limit |
| 5 | still running (from `wait`) |
| 6 | handed off for a person's step |

```bash
parachute run "GOAL" --start URL --json --timeout 120 --max-cost 0.10
```

Examples here are from real runs, with long paths shortened to `…` and long JSON trimmed:

```
$ parachute run "Get from Pizza to Mona Lisa by clicking links, then give the path" --start https://en.wikipedia.org/wiki/Pizza --no-goto --json
{"status": "done", "answer": "Pizza → Italy → Leonardo da Vinci → Mona Lisa",
 "final_url": "https://en.wikipedia.org/wiki/Mona_Lisa", "steps": 2, "wall_s": 7.666, "cost_usd": 0.004189,
 "image": "…/2026-12-18/144556.524_en.wikipedia.org_5BCF7648.jpg", "page_text": "…/144556.524_en.wikipedia.org_5BCF7648.txt",
 "pages": [{"step": 1, "title": "Pizza - Wikipedia", …}, {"step": 2, "title": "Italy - Wikipedia", …}, {"step": 2, "title": "Mona Lisa - Wikipedia", …}], …}
```

To work asynchronously, start a run and collect it later. `wait` blocks until the run ends, without polling.

```bash
parachute start "GOAL" --start URL          # prints {"id": ..., "status": "running"} at once
parachute status ID                         # state, page, last five steps, notes, time and cost so far
parachute status ID --follow                # the same, again each time the run moves, until it ends
parachute steer ID "use the 2024 figures"   # the run reads this at its next step and follows it
parachute stop ID                           # ends the run at its next step (status stopped)
parachute page ID                           # a fresh full-page screenshot and the text of its page, if its tab is open
parachute page ID --step 3                  # the page it read at step 3, as saved then
parachute wait ID --timeout 300             # blocks, then prints the result
parachute resume ID                         # carries on from its steps so far, in the tab a hand-off left open
parachute resume ID --approve "Place order" # the same, with the step a gate stopped at approved
parachute runs                              # recent runs, and which are still running
```

`resume` starts a new run and prints its id, so pass that new id to `wait`. The old id keeps the result it had.

`start` runs a task in the background and prints its id at once:

```
$ parachute start "List the title and price of every book on the first page of the Travel category, one per line." --start https://books.toscrape.com/
{"id": "20261216-181652-88efdc", "dir": "…/runs/20261216-181652-88efdc", "pid": 32075, "status": "running"}

$ parachute status 20261216-181652-88efdc
20261216-181652-88efdc  running  4s  $0.0018  List the title and price of every book on the first page of the Travel category, one per line.
  page: Travel | Books to Scrape - Sandbox (https://books.toscrape.com/catalogue/category/books/travel_2/index.html)
  1. click "Travel" → Travel | Books to Scrape - Sandbox (https://books.toscrape.com/catalogue/category/books/travel_2/index.html)
```

`steer` changes the task while it runs; the run reads it at its next step. `wait` blocks until the run ends, without polling, and prints the result:

```
$ parachute steer 20261216-181652-88efdc "Only the three cheapest books, with their prices."
$ parachute wait 20261216-181652-88efdc
{"status": "done", "wall_s": 15.275, "answer": "The Road to Little Dribbling: Adventures of an American in Britain (Notes From a Small Island #2) — £23.21\n1,000 Places to See Before You Die — £26.08\nThe Great Railway Bazaar — £30.54", …}
```

`page` gets any page a run read:

```
$ parachute page 20261216-181652-88efdc --step 1
id: 20261216-181652-88efdc
status: done
step: 1
title: All products | Books to Scrape - Sandbox
url: https://books.toscrape.com/
image: …/2026-12-16/181652.435_books.toscrape.com_B79E2D86.jpg
text: …/2026-12-16/181652.435_books.toscrape.com_B79E2D86.txt
```

`status`, `page` and `runs` print text for a person; add `--json` for a program. `start` and `wait` always print JSON.

To run several tasks at once, each in its own tab, pass them as JSON, one object per line, from a file or from stdin. The keys are `goal`, `start`, `hints`, `id`, `no_goto`, `read_only`, `approve`, `gate`, `act`, `files` and `out`.

```bash
printf '%s\n' '{"goal": "...", "start": "https://..."}' '{"goal": "...", "start": "https://..."}' | parachute run --task - --json
```

For Hermes Agent, copy [`integrations/hermes/SKILL.md`](../integrations/hermes/SKILL.md) into your skills folder. For Claude Code or Codex, paste this prompt:

> Install Parachute with `uv tool install git+https://github.com/AnnaofArendelle/parachute`, read its README, then use `parachute run "<goal>" --start <url> --json` for any browser task I give you, instead of clicking step by step.

Codex runs commands in a sandbox that blocks the connection to Chrome and the folder where Parachute keeps its runs. Let Codex run `parachute` outside the sandbox. Or allow the sandbox network access, and point `PARACHUTE_RUNS` and `PARACHUTE_SAVE_DIR` at folders it can write.

## Many items

An answer holds about 600 tokens in fast mode, too few for 50 orders or 100 posts. Give `--out FILE` (or `"out": "FILE"` in a task) and the model saves each item with `{"save": {...}}` or `{"save": [{...}, ...]}`; each item is appended to FILE as one JSON line as it arrives, and a reply has no length limit. Many pages fill in a list only where it is on screen, so such a run reads each page as it loads with every item drawn, whole (up to 300,000 characters a turn), and when the page grows, as at a "Load more" button, it is shown only what is new; a page that never stops growing is read as far as it got, and the model is told so. An item it saves again, field for field, is skipped; the step history says how many were skipped and how many are saved so far. The result gives `out`, the file, and `saved`, how many items it holds (a resumed run counts those saved before it); `answer` starts with that same number, and the model's own words follow. On a long list the model can still save an item twice, with a field written differently, or skip one, so check `saved` against the total the page gives. Give each task its own file: tasks run together (`--task` with several) write to theirs at the same time, and a shared file can get their lines mixed. The `save` action is explained in the prompt only when a task has an output file.

```bash
parachute run "Save the title and price of every book in this category, across all its pages" --start URL --out books.jsonl
```

## Read-only by default

Runs are read-only unless you say otherwise. Parachute refuses a click on any control labelled buy, add to cart, pay, send, post, delete, follow or sign in, or on a button in the form of a password field, whatever its label, Enter or Space on a focused button or link like that, Enter in a field whose form's submit button is one, and Control or Meta+Enter in a field with no form (which sends in many chat and post boxes; approve it as `--approve Meta+Enter`), and it tells the model why. A click by pixel is checked by the label of what is under it. Any other button with no readable label still goes through. A plugin can refuse other clicks too.

Page dialogs are answered as they open, and the next page read says what each asked and what was done. An alert or a leave-page check is closed. A confirm is cancelled, unless it is the first dialog an approved click raises before the page settles, or the run is `--no-read-only`: then it is accepted. A prompt is always cancelled.

The model never types a secret. A `type` into a password, card number, CVC, card expiry or one-time-code field (known by its input type, its `autocomplete`, or words in its name, id or label such as card number, CVV or verification code) is refused, and the model is told that your credential store fills it. A promo, coupon, discount, gift, zip or postal code is not a secret. A secret field reads as `input card-number "Card number"`, and once filled as `value="(filled)"`, and the page draws it masked like a password, so its value reaches neither the model, the saved page text nor a screenshot.

To let a run take such a step:

- `--approve TEXT` (or `"approve": ["TEXT", ...]` in a task) lets one refused click through when its label is TEXT, case and spacing aside. Each approval is used once; repeat it to allow the step twice. The prompt tells the model which steps are approved, and the log records each approval on the click it allowed. The model cannot approve anything itself, and no approval overrides a plugin's refusal.
- `--gate` (or `"gate": true`) stops the run at a refused click that no approval covers, instead of telling the model no. The status is `handoff` (exit 6), the tab stays open, and `handoff.confirm` is `{"label", "url", "tab", "step", "page"}`, with `empty` naming any card, password or code field still to fill from your credential store. To go on, run `parachute resume ID --approve TEXT`: it carries on in that tab with only the approvals given to `resume`. The approval is for the page as it stood (`page` is its mark): if it was loaded again, or a field's value or an amount of money on it changed, the run stops at the step again with `"changed": true`. Filling a card, password or code field does not count as a change.
- `--act` (or `"act": true`) is `--gate` for a task that acts: filling a cart and going to the checkout go through, and the run stops the same way at a button that signs in (one in the form of a password field on show, or, when that field has no form, one outside any form), where `handoff.confirm` has `"signin": true`, at a step that spends, sends, posts, books, submits, deletes or cancels, and at a button with no name. It knows a sign-in by the page, in any language, and the other steps by English words in the label, so "Save changes", "Continue" and labels in other languages do not stop it. The model is told, not made, to leave a sign-in through another provider ("Continue with Google") alone.
- `--no-read-only`, or `"read_only": false` in a task, lets every such click through, for a goal such as submitting a form.

At a sign-in, you sign in and the run goes on. When `handoff.confirm` has `"signin": true`, press the button in the open tab, finish any code step there, and run `parachute resume ID`. A run with `--act` also stops when the model tries to type into a password, card or code field, and `handoff.vault` gives the field's `kind`, `url` and `tab`: fill it in that tab, then resume. The stop at a sign-in button has been tested on local test pages, not yet on a real site. It misses a button in a different frame from its password field, a button inside a closed shadow root, and Enter in a field with no form.

```bash
parachute start "Delete the draft named Test" --start URL --gate     # stops at Delete: status handoff, handoff.confirm
parachute resume ID --approve Delete                                  # carries on, with that one click approved
```

## Pages: popups, frames, uploads and downloads

A link, form or `window.open` that would open a new window or tab (a popup sign-in, say) loads in the run's own tab, so the run follows it and Chrome never comes to the front; a `window.open` with no click behind it does nothing, as Chrome's popup blocker would. A page's `window.print()` does nothing either, since a print sheet would come to the front; the next page read says the page asked to print. When a page meant as a popup closes itself, as a sign-in popup does when it is finished, the tab stays open and the next page read says so, so the model goes back to the page that opened it. A sign-in that needs the popup's link to its opener (`window.opener`) can't finish this way, and the page shows its own error.

A page read includes the text and controls of each same-origin iframe, in place and numbered like the page's own, so the model can click and type in them (a rich-text editor in a frame included; typing replaces its text). A frame from another site (a support chat, a payment form) is read, clicked and typed in the same way; one that can't be read shows as one line, `[frame: https://host/path]`.

A run uploads only files you name: `--file PATH` (repeatable), or `"files": [...]` in a task. The prompt then lists them and explains the `upload` action, which gives a file input, or the button that opens one, an allowed file; any other path is refused. File inputs a page hides behind a styled button are listed in the page read for such a task. Chrome's file picker never opens: a click on a file input is refused, and a picker a button opens is answered with the file.

A file a run downloads is saved where Chrome saves downloads, `~/Downloads` unless Chrome's settings say otherwise; Parachute leaves that setting alone, because it is the whole browser's and other tabs share it. The next page read says when a download starts and ends, and the result lists each one as `{"url", "name", "state", "path", "folder"}`: `state` is `completed`, `canceled` or `inProgress` (a run waits up to 5 s at its end for one still going), and `path` is the file found by its name in `folder`, Chrome's `name (1).ext` for a second copy included, or `null` when it is not there, for example because Chrome saves elsewhere.

```bash
parachute run "Attach my CV to the application and stop before sending" --start URL --file ~/cv.pdf
```

## Modes

Each mode trades cost for speed. Every setting is in [`modes.json`](../src/parachute/modes.json), and `--set key=value` overrides any of them for one run.

Cost is per hour of running, at OpenAI's API prices.

| Mode | What the model reads | Actions per model call | Reasoning | Waits | Cost per hour |
|---|---|---|---|---|--:|
| `basic` | a screenshot every turn, and it clicks by pixel | one | medium | a fixed 1 s | $2.77 |
| `standard` | 12,000 characters of page text, and a screenshot on request | every action on the current page | low | browser events | $2.48 |
| `fast` (default) | the whole page up to 20,000 characters, else 3,000 around the visible part or a `find`'s first hit, plus `read all` for one turn | a whole plan, run as it streams | none | browser events | $2.37 |
| `unlimited` | the whole page text, with priority processing | a whole plan, run as it streams | none | browser events | $25.09 |

## Models and decision APIs

| Decision API | `--api` | Credential | Tested |
|---|---|---|---|
| ChatGPT sign-in through the Codex endpoint (Responses) | `codex` | Codex's `auth.json`, read only | live, all evals |
| OpenAI API (Responses) | `openai` | `OPENAI_API_KEY` | request format, unit tests |
| OpenRouter (Chat Completions) | `openrouter` | `OPENROUTER_API_KEY` | request format, unit tests |
| Any Chat Completions server, such as vLLM, Ollama or Gemini's OpenAI endpoint | `chat --base-url URL` | `PARACHUTE_API_KEY` | request format, unit tests |

Choose the model with `--model`. The prices behind the cost figures are in [`prices.json`](../src/parachute/prices.json). Parachute drives Chrome or Chromium over CDP and no other browser.

## Captures and replays

Parachute saves every page read, frame, action and decision under `--save-dir`, which defaults to `~/.parachute/captures`. Pass `--save-dir none` to keep nothing. Each run gets one `.jsonl` file with nanosecond timestamps, plus `.jpg` frames, in `<dir>/<YYYY-MM-DD>/`.

Replays need Pillow, which the `replay` extra installs: `uv tool install "parachute-cli[replay] @ git+https://github.com/AnnaofArendelle/parachute"`.

```bash
parachute replay RUN.jsonl --out run.gif      # or .webp, or .mp4 with ffmpeg
```

`--start-at` and `--end-at` cut it, as for the README's demo:

```bash
parachute replay …/2026-12-16/134730_wikispeedruns.jsonl --start-at click --end-at /finish --out demo.gif
```

`--start-at` begins the replay at the first action it names, with the clock at 0.0 there (a verb such as `click`, or part of the action's label), and `--end-at` ends it at the first later action or page it names (part of a URL works too). For a game round, `--start-at click --end-at /finish` shows only the time from the start click to the finish page. Each run's log is the `log` field of its result.

A replay is drawn from the run's saved screenshots and timestamps; the tab runs in the background, so no screen recording of it exists. Under the page it says, in plain words, the one thing the run is doing at that moment ("Thinking…" while the model reads the page, "Clicking "Mahjong"", "Searching the page for "tiles": found once"), with a box on the element an action used and a drawn cursor. The pages visited so far fill in as a route, and the clock is the run's real time. Actions a model sends together run within milliseconds of each other, so the replay shows them one at a time, each for at least 0.6 s, and catches up in the waits that follow; the total stays close to the run's real time.

## What leaves your computer

The page text, and a screenshot when one is used, go to the decision API you chose. Parachute sends nothing anywhere else and has no telemetry. Give it a Chrome profile that is signed in only where you want it to act. [SECURITY.md](../SECURITY.md) has the details.

## Roadmap

- An MCP server alongside the CLI.
- Live evals on OpenRouter and local models.
- Continuous frame capture for pages that change without navigating, such as video and canvas apps.
