---
name: parachute
description: "Use for a Chrome task that should finish fast and unattended. Runs Parachute."
---

# Parachute: fast Chrome tasks

Parachute does one browser task in a background tab of the Chrome you already drive over CDP, and returns when the task is done. Use it instead of step-by-step browser tools when the task is clear and you only need the result.

## Run

```bash
parachute run "GOAL IN PLAIN WORDS" --start https://example.com --json
```

It prints one JSON object with `id` (pass it to `resume` after a hand-off), `status`, `reason`, `answer`, `final_url`, `wall_s`, `steps`, `cost_usd`, `notes`, `log` (the run's saved frames and page reads), `image` (a full-page screenshot of where it ended, taken as it ended), `page_text` (that page's text, in a file) and, when the tab was left open, `tab`, plus `pages` (every page read: step, title, url, image, text), `key_pages` (the pages the run marked as holding the answer, each with a full-page image and why) and `downloads` (each file it downloaded: url, name, state, path). With `--out`, it also gives `out` and `saved`. To show the user what the run found, send the `key_pages` images, or `image` when there are none.

Every command, flag, result field and exit code is in [docs/usage.md](https://github.com/AnnaofArendelle/parachute/blob/main/docs/usage.md), with how to run in the background (`start`, `status`, `steer`, `stop`, `page`, `wait`, `resume`), several tasks at once, and replays. `parachute COMMAND --help` prints a command's own flags.

- To fill a form or a cart, add `--act`. The run stops before a click that spends, sends, posts, books, submits or deletes: it exits 6, leaves the tab open, and `handoff.confirm` names the button. `parachute resume ID --approve "LABEL"` presses that one, and prints the new run's id to `wait` on.
- The model never types a password, card number, CVC or one-time code; fill those from your credential store on the tab. At a button that signs in (`handoff.confirm.signin`), press it in that tab yourself, then run `parachute resume ID`.
- For a list of items, add `--out FILE` and check `saved` against the page's own total, since an item can be saved twice or missed.
- Point `PARACHUTE_SAVE_DIR` at the folder your harness keeps browser captures in, in a subfolder of its own.

## Rules

- Give the start URL and say what "done" looks like, for example "reply with the price".
- `--no-goto` stops it typing URLs after the start page, for games or sites that should be walked by links.
- A run whose `status` is not `done` did not finish. Read `reason`, then `log`, before trying again, and use `resume` rather than starting over.
- The read-only guard checks labels, and for a sign-in the password field's form, and with `--no-read-only` nothing pauses before paying, sending or deleting; use `--approve` and `--gate` for a run that should take one such step. Give it only goals you would run unattended, and never put a password in the goal.
