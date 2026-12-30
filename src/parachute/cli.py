"""parachute: run a Chrome task fast, run the evals, or render a replay."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from . import __version__
from .agent import MODES, run
from .cdp import BadArgument, SetupError
from .models import APIS

DEFAULT_CDP = os.environ.get("PARACHUTE_CDP", "http://127.0.0.1:9222")
DEFAULT_SAVE = os.environ.get("PARACHUTE_SAVE_DIR", "~/.parachute/captures")


def add_model_args(p: argparse.ArgumentParser):
    p.add_argument("--mode", default="fast", choices=list(MODES), help="throughput mode (default: fast)")
    p.add_argument("--api", default=os.environ.get("PARACHUTE_API", "codex"), choices=list(APIS),
                   help="decision API (default: codex, your ChatGPT sign-in)")
    p.add_argument("--model", default=os.environ.get("PARACHUTE_MODEL", "gpt-6.1-terra"), help="model name (default: %(default)s)")
    p.add_argument("--base-url", default=os.environ.get("PARACHUTE_BASE_URL"),
                   help="API base URL (default: $PARACHUTE_BASE_URL; required for --api chat if unset)")
    p.add_argument("--auth-file", help="Codex auth.json to read the sign-in from (default: $CODEX_HOME/auth.json)")
    p.add_argument("--effort", help="override the mode's reasoning effort (none, low, medium, ...)")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="override any mode setting, e.g. --set text_budget=4000 --set tier=priority (JSON values)")
    p.add_argument("--cdp", default=DEFAULT_CDP, help=f"Chrome DevTools endpoint (default: {DEFAULT_CDP})")
    p.add_argument("--save-dir", default=DEFAULT_SAVE,
                   help="where frames and page reads are kept; 'none' keeps nothing (default: %(default)s)")
    p.add_argument("--max-steps", type=int, default=25, help="stop after this many model turns (default: 25)")
    p.add_argument("--viewport", type=size, default="1280x800", help="tab size, WxH (default: %(default)s)")


def size(text: str) -> tuple[int, int]:
    w, h = (int(v) for v in text.lower().split("x"))
    return w, h


def parse_sets(pairs: list[str]) -> dict:
    out = {}
    for pair in pairs:
        key, _, value = pair.partition("=")
        try:
            out[key] = json.loads(value)
        except ValueError:
            out[key] = value
    return out


def common(args) -> dict:
    w, h = args.viewport
    return dict(**parse_sets(args.set), mode=args.mode, api=args.api, model=args.model, base_url=args.base_url, auth_file=args.auth_file,
                cdp_url=args.cdp, save_dir=None if args.save_dir == "none" else args.save_dir,
                max_steps=args.max_steps, width=w, height=h, effort=args.effort)


def read_tasks(args) -> list[dict]:
    """The task(s) to run: the goal on the command line, or --task FILE ('-' for stdin) holding a JSON object, a
    JSON array of objects, or one object per line."""
    if args.task:
        raw = sys.stdin.read() if args.task == "-" else Path(args.task).read_text()
        try:
            data = json.loads(raw)
        except ValueError:
            try:
                data = [json.loads(line) for line in raw.splitlines() if line.strip()]
            except ValueError as e:
                raise BadArgument(f"--task {args.task} is not JSON: {e}") from None
        tasks = data if isinstance(data, list) else [data]
        if not tasks or not all(isinstance(t, dict) and t.get("goal") for t in tasks):
            raise BadArgument(f"--task {args.task}: each task is a JSON object with a goal")
    elif args.goal:
        tasks = [{"goal": args.goal}]
    else:
        print("parachute: give a goal or --task FILE", file=sys.stderr)
        raise SystemExit(2)
    flags = {"start": args.start, "hints": args.hints, "id": args.id if args.id != "task" else None,
             "no_goto": args.no_goto or None, "read_only": args.read_only, "approve": args.approve,
             "gate": args.gate or None, "act": args.act or None, "files": args.file, "out": args.out}
    return [{"id": f"task{i + 1}" if len(tasks) > 1 else "task", **t, **{k: v for k, v in flags.items() if v is not None}}
            for i, t in enumerate(tasks)]


def run_options(args) -> dict:
    return dict(**common(args), keep_tab=args.keep_tab, timeout_s=args.timeout, max_cost=args.max_cost)


def show(out: dict, as_json: bool):
    if as_json:
        print(json.dumps(out), flush=True)
        return
    cost = f"${out['cost_usd']:.4f}" if out.get("cost_usd") is not None else "unpriced"
    print(f"[{out['task']}] {out['status']} in {out['wall_s']:.1f}s, {out['steps']} steps, {cost} API-equivalent")
    for key in ("answer", "reason", "log"):
        if out.get(key):
            print(f"  {key}: {out[key]}")


async def run_all(tasks: list[dict], opts: dict, parallel: int, log, timeline: bool, as_json: bool) -> list[str]:
    """Run tasks at once, each in its own tab over one connection, printing each result as it finishes."""
    import os

    from .cdp import CDP
    from .jobs import record, result_dict, task_from, write_json
    gate = asyncio.Semaphore(max(1, parallel))
    cdp = await CDP.connect(opts["cdp_url"])

    async def one(t: dict) -> str:
        async with gate:
            tag = (lambda m: log(f"[{t['id']}] {m}")) if log else None
            # The same folder start keeps, so a run that hands off can be resumed, waited for or looked at by id.
            run_id, d, lock = record(t, opts)
            try:
                result = await run(task_from(t), log=tag, cdp=cdp, progress=lambda p: write_json(d / "progress.json", p),
                                   **opts)
                out = {"id": run_id, **result_dict(result, timeline)}
                write_json(d / "result.json", {**out, "resumed_from": None})
            finally:
                os.close(lock)
        show(out, as_json)
        return result.status
    try:
        return await asyncio.gather(*(one(t) for t in tasks))
    finally:
        await cdp.close()


def cmd_run(args) -> int:
    from .jobs import EXIT
    tasks = read_tasks(args)
    log = None if args.json or args.quiet else (lambda m: print(m, file=sys.stderr, flush=True))
    statuses = asyncio.run(run_all(tasks, run_options(args), args.parallel, log, args.timeline, args.json))
    return max(EXIT[s] for s in statuses)


def cmd_start(args) -> int:
    from . import jobs
    tasks = read_tasks(args)
    handles = [jobs.start(t, {**run_options(args), "timeline": args.timeline}) for t in tasks]
    for h in handles:
        print(json.dumps(h))
    return 0


def glance(out: dict) -> str:
    """A run's status for a person: state, goal, page, the last few steps, notes, time and cost."""
    p = out.get("progress") or {}
    cost = f"${out['cost_usd']:.4f}" if out.get("cost_usd") is not None else "unpriced"
    secs = out.get("wall_s") if out.get("wall_s") is not None else out.get("elapsed_s")
    lines = [f"{out['id']}  {out['status']}  {secs or 0:.0f}s  {cost}  {out.get('goal') or out.get('task') or ''}"]
    if p.get("url"):
        lines.append(f"  page: {p.get('title')} ({p['url']})" if p.get("title") else f"  page: {p['url']}")
    elif out.get("final_url"):
        lines.append(f"  page: {out['final_url']}")
    lines += [f"  {h}" for h in (p.get("history") or out.get("history") or [])[-5:]]
    lines += [f"  note: {n}" for n in (p.get("notes") or out.get("notes") or [])]
    lines += [f"  {k}: {out[k]}" for k in ("answer", "reason", "image", "page_text", "tab") if out.get(k)]
    lines += [f"  key page: step {k['step']} {k.get('title')} ({k['url']}): {k['why']} -> {k.get('image')}"
              for k in out.get("key_pages") or p.get("key_pages") or []]
    if pages := out.get("pages") or p.get("pages"):
        lines.append(f"  {len(pages)} pages saved; page ID --step N shows one, status --json lists them")
    return "\n".join(lines)


def cmd_status(args) -> int:
    import time

    from . import jobs
    out = jobs.status(args.run)
    print(json.dumps(out) if args.json else glance(out), flush=True)
    while args.follow and out["status"] == "running":    # a page read rewrites progress, at most every second
        time.sleep(1)
        before, out = out, jobs.status(args.run)
        if (out.get("progress") or {}).get("history") != (before.get("progress") or {}).get("history") \
                or out["status"] != "running":
            print(json.dumps(out) if args.json else "\n" + glance(out), flush=True)
    return 0


def cmd_steer(args) -> int:
    from . import jobs
    try:
        jobs.steer(args.run, say=" ".join(args.message)) if args.cmd == "steer" else jobs.steer(args.run, stop=args.why)
    except ValueError as e:
        print(f"parachute: {e}", file=sys.stderr)
        return 2
    return 0


def cmd_page(args) -> int:
    from . import jobs
    try:
        out = asyncio.run(jobs.page(args.run, args.save_dir, args.step))
    except ValueError as e:
        print(f"parachute: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out) if args.json else "\n".join(f"{k}: {v}" for k, v in out.items() if v))
    return 0


def cmd_wait(args) -> int:
    from . import jobs
    out = jobs.wait(args.run, args.timeout)
    print(json.dumps(out))
    return jobs.EXIT.get(out["status"], 4)


def cmd_resume(args) -> int:
    from . import jobs
    extra = {k: v for k, v in {"timeout_s": args.timeout, "max_cost": args.max_cost,
                                "max_steps": args.max_steps}.items() if v is not None}
    print(json.dumps(jobs.resume(args.run, extra, approve=args.approve, say=args.say)))
    return 0


def cmd_runs(args) -> int:
    from . import jobs
    for row in jobs.listing(args.limit):
        print(json.dumps(row) if args.json else glance(row).splitlines()[0])
    return 0


def cmd_eval(args) -> int:
    from .evals import run_evals
    return run_evals(args, common)


def cmd_replay(args) -> int:
    from .replay import render
    try:
        import PIL  # noqa: F401
    except ImportError:
        raise SetupError('replays need Pillow: pip install pillow, or install with the extra, '
                         '"parachute-cli[replay] @ git+https://github.com/AnnaofArendelle/parachute"') from None
    try:
        out = render(args.log, args.out, speed=args.speed, width=args.width, fps=args.fps, title=args.title,
                     start_at=args.start_at, end_at=args.end_at)
    except ValueError as e:
        raise SetupError(str(e)) from None
    print(out)
    return 0


def cmd_report(args) -> int:
    from .evals import report
    rows = [json.loads(line) for path in args.results for line in Path(path).read_text().splitlines() if line.strip()]
    if args.label is not None:
        rows = [r for r in rows if r.get("label", "") == args.label]
    baseline = json.loads(Path(args.baseline).read_text()) if args.baseline else None
    if args.only:
        keep = set(args.only.split(","))
        rows = [r for r in rows if r["task"] in keep]
        if baseline:
            baseline = {k: v for k, v in baseline.items() if k in keep or not isinstance(v, dict)}
    print(report(rows, baseline))
    return 0


CHROME = {"darwin": '"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"',
          "win32": r'"C:\Program Files\Google\Chrome\Application\chrome.exe"'}


def cmd_doctor(args) -> int:
    """Check Chrome and the model sign-in without spending anything; say how to fix each problem."""
    from .cdp import _version, no_chrome
    from .models import Decider
    ok = True
    try:
        v = _version(args.cdp)
        print(f"ok    Chrome at {args.cdp}: {v.get('Browser', 'unknown version')}")
    except (OSError, ValueError) as e:
        ok = False
        chrome = CHROME.get(sys.platform, "google-chrome")
        blocked = isinstance(getattr(e, "reason", e), PermissionError)      # a sandbox: another Chrome won't help
        print(f"fix   {no_chrome(args.cdp, e)}" if blocked else
              f"fix   no Chrome at {args.cdp} ({e}). Start one with a profile of its own:\n"
              f"      {chrome} --remote-debugging-port=9222 --user-data-dir=$HOME/.parachute/chrome")
    try:
        Decider(api=args.api, model=args.model, base_url=args.base_url, auth_file=args.auth_file)
        print(f"ok    {args.api} sign-in found for {args.model} (not called: doctor spends nothing)")
    except (SetupError, ValueError) as e:
        ok = False
        print(f"fix   {e}")
    return 0 if ok else 4


def cmd_modes(args) -> int:
    for name, m in MODES.items():
        print(f"{name:10} {m['about']}")
    return 0


def version() -> str:
    """The version, with the commit it was built from when it was installed from git, which pip and uv record then."""
    try:
        source = json.loads(distribution("parachute-cli").read_text("direct_url.json") or "{}")
    except PackageNotFoundError:
        source = {}
    commit = source.get("vcs_info", {}).get("commit_id")
    return f"{__version__} ({commit[:7]})" if commit else __version__


class Version(argparse.Action):
    """--version, worked out only when asked, so no other command reads the install record."""

    def __call__(self, parser, *_):
        print(f"parachute {version()}")
        parser.exit()


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="parachute", description="Parachute: Skydive for the rest of us. It does a task in a "
                                "background Chrome tab and returns the answer.",
                                epilog="Every command and flag: https://github.com/AnnaofArendelle/parachute/blob/main/docs/usage.md")
    p.add_argument("--version", action=Version, nargs=0,
                   help="show the version, and the commit when installed from git, and exit")
    sub = p.add_subparsers(dest="cmd", required=True)

    def task_args(r):
        r.add_argument("goal", nargs="?", help="what to do, in plain words")
        r.add_argument("--task", metavar="FILE", help="task(s) as JSON instead: an object, an array or one per line "
                       "(keys goal, start, hints, id, no_goto, read_only, approve, gate, act, files, out); '-' reads stdin")
        r.add_argument("--start", help="URL to open first")
        r.add_argument("--hints", help="tips for the model")
        r.add_argument("--id", default="task", help="label for the saved log")
        r.add_argument("--no-goto", action="store_true", help="forbid typing URLs after the start page")
        r.add_argument("--read-only", action=argparse.BooleanOptionalAction, default=None,
                       help="refuse clicks on controls labelled buy, add to cart, pay, send, post, delete, follow or "
                       "sign in (on by default; --no-read-only lets the run press them)")
        r.add_argument("--approve", action="append", metavar="TEXT", help="let the run click one control this "
                       "read-only run would refuse, once, by its exact label (repeat the flag for more)")
        r.add_argument("--gate", action="store_true", help="at a risky click not approved, stop with status handoff "
                       "(handoff.confirm says what and where) instead of refusing it; resume ID --approve TEXT goes on")
        r.add_argument("--act", action="store_true", help="do the task up to its last step (forms, carts, "
                       "checkouts), and stop with status handoff at a click that spends, sends, posts, books, submits, deletes or "
                       "cancels, unless --approve names it (resume ID --approve TEXT goes on), and at a button that "
                       "signs in, for you to press in the open tab (then resume ID)")
        r.add_argument("--file", action="append", metavar="PATH", help="a file the run may upload (repeatable); "
                       "it can upload no other")
        r.add_argument("--out", metavar="FILE", help="a JSON-lines file for the items the run saves, for more than fit "
                       "in the answer (the result says how many: saved)")
        r.add_argument("--timeout", type=float, help="stop after this many seconds (status timeout)")
        r.add_argument("--max-cost", type=float, help="stop before a step once this many API-equivalent dollars "
                       "are spent (status over_budget)")
        r.add_argument("--keep-tab", action="store_true", help="leave the tab open at the end")
        r.add_argument("--timeline", action="store_true", help="include the step timeline in the result")
        add_model_args(r)

    exits = ("Exit codes: 0 done; 1 failed or out of steps; 2 bad arguments; 3 timeout, over budget or stopped; "
             "4 error; 5 still running (wait); 6 handed off by a plugin or the gate for a person or another agent.")
    r = sub.add_parser("run", help="do one or more tasks now, each in a new background tab", epilog=exits)
    task_args(r)
    r.add_argument("--parallel", type=int, default=4, help="tasks run at once, with several tasks (default 4)")
    r.add_argument("--json", action="store_true", help="print each result as one JSON line, nothing else")
    r.add_argument("-q", "--quiet", action="store_true", help="no progress lines on stderr")
    r.set_defaults(func=cmd_run)

    st = sub.add_parser("start", help="start task(s) in the background and print a handle for each at once",
                        epilog="Then: parachute status ID, steer ID, wait ID, page ID, resume ID. " + exits)
    task_args(st)
    st.set_defaults(func=cmd_start)
    for name, func, about in (("status", cmd_status, "where a started run is (page, last steps, notes, time, cost) "
                                                     "or its result"),
                              ("wait", cmd_wait, "block until a started run ends and print its result as JSON"),
                              ("resume", cmd_resume, "carry on a run that stopped, from its steps so far, in the tab "
                                                     "a hand-off left open or from its last page; prints a new id to wait on"),
                              ("steer", cmd_steer, "tell a running run something; it reads it at its next step"),
                              ("stop", cmd_steer, "stop a running run at its next step (status stopped)"),
                              ("page", cmd_page, "the page a run is on or stopped on (a fresh full-page screenshot "
                                                 "and its text, if its tab is open), or with --step an earlier one")):
        c = sub.add_parser(name, help=about, epilog=exits)
        c.add_argument("run", help="the id that start printed")
        if name in ("wait", "resume"):
            c.add_argument("--timeout", type=float, help="seconds: how long to wait (wait) or the new run's limit")
        if name == "resume":
            c.add_argument("--max-cost", type=float)
            c.add_argument("--max-steps", type=int)
            c.add_argument("--approve", action="append", metavar="TEXT", help="approve a risky click by its label, "
                           "such as the one a gate stopped at (repeatable)")
            c.add_argument("--say", metavar="TEXT", help="what to do next: a new task in the same tab for a run that "
                           "had finished (start it with --keep-tab), else a word on the one it had")
        if name == "status":
            c.add_argument("--json", action="store_true", help="print JSON instead of text")
            c.add_argument("-f", "--follow", action="store_true", help="keep printing as the run moves, until it ends")
        if name == "steer":
            c.add_argument("message", nargs="+", help="a correction or hint, in plain words")
        if name == "stop":
            c.add_argument("--why", default="stopped by request", help="the reason the result will give")
        if name == "page":
            c.add_argument("--json", action="store_true", help="print JSON instead of text")
            c.add_argument("--save-dir", default=DEFAULT_SAVE, help="where the screenshot and text go")
            c.add_argument("--step", type=int, help="an earlier page instead: the one the run read at this step "
                                                    "(status --json lists them under pages)")
        c.set_defaults(func=func)
    ls = sub.add_parser("runs", help="recent started runs, newest first, and whether each is still running")
    ls.add_argument("--limit", type=int, default=20)
    ls.add_argument("--json", action="store_true", help="one JSON line each instead of text")
    ls.set_defaults(func=cmd_runs)

    e = sub.add_parser("eval", help="run the eval tasks and score success, time and cost")
    e.add_argument("--tasks", default="evals/tasks.json")
    e.add_argument("--only", help="comma-separated task ids")
    e.add_argument("--modes", default="basic,standard,fast,unlimited")
    e.add_argument("--repeat", type=int, default=1)
    e.add_argument("--out", default="evals/results", help="folder for the results JSONL")
    e.add_argument("--label", default="", help="tag for these rows, e.g. the setting under test")
    add_model_args(e)
    e.set_defaults(func=cmd_eval)

    v = sub.add_parser("replay", help="render a run's saved frames at 1x speed with a drawn cursor")
    v.add_argument("log", help="the run's .jsonl")
    v.add_argument("--out", default="replay.gif", help="output file: .gif (default), .webp or .mp4")
    v.add_argument("--speed", type=float, default=1.0)
    v.add_argument("--width", type=int, help="pixels wide (default: the frames' own width)")
    v.add_argument("--fps", type=int, default=10, help="frames a second (default 10: one frame per tenth on the clock)")
    v.add_argument("--title", default=None)
    v.add_argument("--start-at", help="begin at the first action this names, with the clock at 0.0: a verb "
                   "('click') or part of its label")
    v.add_argument("--end-at", help="end at the first row after the start this names: a verb, part of a label, "
                   "or part of a page URL ('/finish')")
    v.set_defaults(func=cmd_replay)

    rp = sub.add_parser("report", help="markdown tables of speed, success and cost from eval results")
    rp.add_argument("results", nargs="+", help="eval results .jsonl files")
    rp.add_argument("--baseline", help="baseline JSON to compare against, e.g. evals/baseline-hermes.json")
    rp.add_argument("--label", default="", help="only rows with this label ('' = unlabelled rows)")
    rp.add_argument("--only", help="only these task ids, comma-separated")
    rp.set_defaults(func=cmd_report)

    dr = sub.add_parser("doctor", help="check Chrome and the model sign-in, spending nothing, and say what to fix")
    for flag in ("--api", "--model", "--base-url", "--auth-file", "--cdp"):
        action = next(a for a in r._actions if flag in a.option_strings)
        dr.add_argument(flag, default=action.default, help=action.help, choices=action.choices)
    dr.set_defaults(func=cmd_doctor)

    m = sub.add_parser("modes", help="list the throughput modes")
    m.set_defaults(func=cmd_modes)

    return p


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except SetupError as e:             # Chrome, the sign-in or an argument: one line saying what to do, no traceback
        why, code = str(e), e.code
    except OSError as e:                # a file the command was given, or a folder it keeps runs or captures in
        if not e.filename:
            raise
        why, code = f"can't use {e.filename}: {e.strerror}", 4
        if isinstance(e, FileNotFoundError):
            code = 2
        elif isinstance(e, PermissionError):
            why += (". Under a sandbox, such as Codex's, point $PARACHUTE_RUNS and --save-dir at a folder it may write, "
                    "or run parachute outside it")
    if getattr(args, "json", False):
        print(json.dumps({"status": "error", "reason": why}))
    print(f"parachute: {why}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
