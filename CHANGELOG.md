# Changelog

This file lists the changes a user would notice. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## Unreleased

## 0.2.1 - 2026-12-28

### Fixed

- Pictures of a scrolled page are no longer blank. On a 2x (Retina) screen, 0.2.0 saved blank pictures of such pages, replays drew them, and in `basic` mode the model was shown them. In the other modes, on any screen and since 0.1.0, the picture the model gets when it asks for one was blank once the page had been scrolled.

## 0.2.0 - 2026-12-28

### Breaking

- The model no longer types into a password, card number, CVC, card expiry or one-time-code field, with or without `--no-read-only`. You fill the field in the open tab, or a password manager does.
- With `--no-read-only`, a page's confirm dialog is accepted. It was always cancelled before.
- The last step a run is allowed (`--max-steps`) takes only an answer, so a task that needed every step may need one more.
- A link, form or `window.open` that would open a new window loads in the run's own tab, and a click on a file input is refused unless the task names a file with `--file`.
- Read-only runs refuse more: Enter, Space and Control or Meta+Enter where they would press or send, and the button in a password field's form, whatever its label says.

### Added

- `--act` does a task up to its last step (fills forms, fills a cart, goes to the checkout) and stops there with status `handoff` and the tab left open. It stops at a click that signs in, spends, sends, posts, books, submits, deletes or cancels, at a button with no name, and at Enter in a chat box.
- `--approve TEXT` lets one such click through by its label, once. `--gate` stops a read-only run at a click it would refuse, and `parachute resume ID --approve TEXT` carries on in the same tab. An approval counts only while the page stands as it did at the stop: not loaded again, with the same field values and the same amounts of money.
- `--out FILE` saves items as JSON lines, for lists too long for an answer. The answer starts with the number of items in the file, counted from the file.
- `read all` shows the model a whole page, up to 300,000 characters, with every item of a list drawn first, and then only what is new, as after a "Load more" button.
- `resume --say TEXT` gives a finished run its next task in the same tab.
- Frames are read in place and can be clicked and typed in, including ones from other sites, such as support chats and payment forms.
- `--file PATH` lets a run upload that file, and no other.
- The result lists the files a run downloaded (`downloads`). `$PARACHUTE_DOWNLOADS` says where Chrome saves them when it is not `~/Downloads`.
- The model can hover, press key combinations such as `Control+A`, wait for a text to show, and scroll inside a box.
- `parachute replay --start-at` and `--end-at` cut a replay to one part of a run.
- `parachute --version` names the commit when Parachute was installed from git.
- `evals/compare.py` times fast mode against Hermes Agent's browser tools on a task list you give it with `--tasks`, and `evals/capabilities.json` tests thirteen abilities on public pages.

### Changed

- Fast mode shows the model a page's whole text when it is at most 20,000 characters. Longer pages keep the 3,000-character window.
- A `find` that matches nothing tries the phrase's longest word, and the next step shows the text around the first match.
- Text that a feed drops as it scrolls stays in the model's view until the page changes.
- A page that says it is still loading is read once it has loaded, at most 2.5 s later.
- Answers are short plain lines, and a value the page does not show is answered as not shown.
- Replays play at the run's real speed, with a clock that ticks steadily from 0.0.
- A run no longer brings Chrome to the front, and a page's `window.print()` does nothing.
- A picture the run takes only for its record gives up after 1 s, and the full-page one at the end after 2 s, so a tab that is slow to draw no longer holds up a run.
- Benchmarks were run again on 18 December (eval label `v0.4`), with a section on thirteen everyday tasks.

### Fixed

- A mistyped run id, a missing or broken task file, a bad `--viewport` or `--api chat` without `--base-url` says what is wrong and exits with code 2, instead of a traceback.
- When a sandbox such as Codex's blocks the connection to Chrome or the folder runs are kept in, Parachute says so. It used to say Chrome was not running, or print a traceback.
- `parachute run` keeps the same run folder as `start`, so a run that stopped for you can be resumed by its `id`.
- A radio button or checkbox drawn by its label's style can be clicked. The click used to do nothing and count as done.
- Date and time fields take their value, and typed text ends with a key press, so date pickers and masks that listen for keys keep it.
- Text a page hides by its style, such as a closed cart or menu, is left out of the page read.
- A button in a custom element, a heading or box that a script made clickable, and a picture with alt text can be named and clicked.
- A page the run has already read says so, so a run stops going back to it.
- The text a fast run sees follows the scroll position past a fixed header or sidebar.
- A web address over 100 characters is cut in what the model reads. Results and logs keep it whole.
- A tracker's hidden form no longer replaces the page being read.
- A download link is clicked once.

### Known limits

- The stop at a sign-in button was tested on local test pages, not on a real site. It misses a button in a different frame from its password field, one inside a closed shadow root, and Enter in a field that has no form.
- On a long list, the model can still save an item twice, with a field written differently, or skip one. Check `saved` against the page's own total.
- The other stops know a step by English words in its label, so "Save changes", "Continue" and labels in other languages do not stop a run.
- Windows is not supported yet.

## 0.1.0 - 2026-12-17

The first release.

### Added

- Replays show one action at a time in plain words (for example: Thinking…, Clicking "Mahjong", Searching the page for "tiles": found once), with the route of pages so far and the run's real clock. Actions sent together are shown in turn, each for at least 0.6 s. The README demo is re-rendered this way from the same run.
- The `parachute` CLI with `run`, `start`, `status`, `wait`, `resume`, `steer`, `stop`, `page`, `runs`, `doctor`, `eval`, `report`, `replay` and `modes`.
- Background runs: `start` returns a handle at once, `wait` blocks until the run ends, and `resume` carries on a stopped run from its last page.
- Steering a running run: `steer ID TEXT` gives it a correction it follows from its next step, and `stop ID` ends it there.
- `status` reads at a glance (goal, state, page, last five steps, notes, time and cost so far), with `--json` for programs and `--follow` to keep watching; `runs` shows which runs are live.
- Every result carries `image`, a full-page screenshot of where the run ended taken as it ended, `page_text`, and `tab` when the tab was left open. `page ID` takes a fresh one.
- Every result lists the pages the run read (`pages`: step, title, URL, picture and text), and `key_pages`: pages the model marked with the new `keep` action, each with a full-page picture and a reason. A hand-off's page is always one. `page ID --step N` returns any of them.
- The model is told when its steps or time are nearly used, so a long run hands in what it found instead of nothing.
- `evals/bubench.py` runs BU Bench V2.1 tasks and scores them with the benchmark's own judge.
- A status and reason on every result (`done`, `failed`, `max_steps`, `timeout`, `over_budget`, `stopped`, `handoff`, `error`), with matching exit codes.
- `--timeout` and `--max-cost` limits, and several tasks at once from a JSON file or stdin, each in its own tab.
- `parachute doctor`, which checks Chrome and the model sign-in without spending anything.
- Four throughput modes: basic, standard, fast and unlimited.
- Decision APIs for a ChatGPT sign-in through Codex, the OpenAI API, OpenRouter and any Chat Completions server.
- `note` and `find` actions: the model keeps facts across pages and searches a long page without a model call.
- Plugins: modules in `src/parachute/plugins/` can act on a page, refuse a click or hand a run off with details for the caller.
- Captures of every page read, frame, action and decision, and a 1x replay renderer that shows each action on the frame. A click that scrolls the page first saves a frame showing where it clicked.
- Short and long eval tasks, a Hermes Agent baseline and the recorded runs, with tables in `BENCHMARKS.md`.
- A Wikispeedruns task that plays the real Wikipedia game, and a demo replay of it.
- A Hermes Agent skill in `integrations/hermes/`.

### Changed

- Runs are read-only by default. Pass `--no-read-only` to let a run press buy, send, delete and similar controls.
- Reports price Skydive at API-equivalent rates (about $120 an hour at Default) instead of a plan's price per hour.

### Fixed

- Chrome, sign-in and usage-limit problems print one line saying what to do, with exit code 4, instead of a traceback.
- The page read includes `display: contents` content, keeps words and table cells apart, and shows values drawn as icons, such as star ratings.
- Going back never leaves the run's first page, and a browser timeout is no longer reported as the run's time limit.
- A model request that fails before any text arrives is retried once.
- Clicks no longer get lost when a screenshot or a page load lands at the same moment.
- A page restored from the back/forward cache counts as loaded, so actions after going back no longer wait 10 s each.
- Typing into something that is not a text field fails instead of clicking it.
- Pages that share a title are told apart by URL in the step history, and each find's first hit stays in the history, so long runs no longer re-read pages they have already read.
- An answer cut off at the reply-length limit is asked for again without the limit, instead of failing to parse until the run runs out of steps.
- A page whose timers never run (a raw text file, for one) no longer ends the run with an error.
- Page dialogs are closed as they open (confirm and prompt cancelled), so an alert can no longer freeze a run.
- A page read while the page has no document element reads as empty instead of failing the run.
- A filled password field reads as `value="(filled)"`, so a password never reaches the model or the saved page reads.
