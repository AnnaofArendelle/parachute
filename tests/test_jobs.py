"""Background runs and the CLI's task input, without a browser or a model."""

import asyncio
import fcntl
import io
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from parachute import __version__, cli, jobs
from parachute.agent import Result


def fake_result(task, status="done", answer="42"):
    return Result(task=task.id, mode="fast", model="m", done=status == "done", answer=answer, final_url="u",
                  final_text="", steps=1, actions=1, wall_s=0.1, model_s=0.1, first_token_s=[], usage={},
                  cost_usd=0.001, gotos=0, log=None, status=status)


def make_run(root, run_id, task, options=None, progress=None):
    d = root / run_id
    d.mkdir()
    (d / "job.json").write_text(json.dumps({"id": run_id, "task": task, "options": options or {}}))
    (d / "lock").touch()
    if progress:
        (d / "progress.json").write_text(json.dumps(progress))
    return d


def test_a_started_run_returns_at_once_and_wait_gives_its_result(tmp_path, monkeypatch):
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    # Nothing listens on this port, so the run ends quickly with status error: the whole process path runs.
    handle = jobs.start({"goal": "x", "start": "https://example.com"}, {"cdp_url": "http://127.0.0.1:9"})
    assert handle["status"] == "running" and (tmp_path / handle["id"] / "job.json").exists()
    out = jobs.wait(handle["id"], timeout=30)
    assert out["status"] == "error" and out["reason"] and jobs.EXIT[out["status"]] == 4
    assert jobs.status(handle["id"]) == out
    assert jobs.listing()[0]["id"] == handle["id"]


def test_wait_times_out_on_a_run_that_is_still_going(tmp_path, monkeypatch):
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    d = make_run(tmp_path, "r1", {"goal": "x"})
    fd = os.open(d / "lock", os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)              # held, as by a live run
    try:
        out = jobs.wait("r1", timeout=0.2)
        assert out["status"] == "running" and jobs.EXIT["running"] == 5
    finally:
        os.close(fd)
    assert jobs.status("r1")["status"] == "died"     # lock free and no result


def test_resume_starts_from_the_last_page_with_the_steps_so_far(tmp_path, monkeypatch):
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    make_run(tmp_path, "r2", {"goal": "count", "start": "https://a.test/1"}, {"mode": "fast", "timeout_s": 60},
             {"url": "https://a.test/3", "history": ["1. click Next → 2"]})
    started = {}

    def fake_start(task, opts, resumed_from=None):
        started.update(task=task, opts=opts, resumed_from=resumed_from)
        return {"id": "r3"}
    monkeypatch.setattr(jobs, "start", fake_start)
    assert jobs.resume("r2", {"timeout_s": 30}) == {"id": "r3"}
    assert started["task"] == {"goal": "count", "start": "https://a.test/3"} and started["resumed_from"] == "r2"
    notes = started["opts"].pop("notes")
    assert started["opts"] == {"mode": "fast", "timeout_s": 30, "history": ["1. click Next → 2"]} and "loaded again" in notes[0]


def test_steer_and_stop_reach_a_live_run_once_each_and_status_reads_at_a_glance(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    d = make_run(tmp_path, "r3", {"goal": "find the price"}, {"model": "gpt-6.1-terra"},
                 {"url": "https://shop.test/p", "title": "Item", "history": ["1. click Item → Item", "2. find price"],
                  "notes": ["price is $4"], "usage": {"input": 10000, "output": 100}})
    fd = os.open(d / "lock", os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)              # held, as by a live run
    try:
        inbox = jobs.inbox(d)
        assert inbox() == []
        assert cli.main(["steer", "r3", "check", "the", "sale", "price"]) == 0
        assert cli.main(["stop", "r3"]) == 0
        assert inbox() == [{"say": "check the sale price"}, {"stop": "stopped by request"}] and inbox() == []
        capsys.readouterr()
        assert cli.main(["status", "r3"]) == 0
        text = capsys.readouterr().out
        for part in ("running", "find the price", "Item (https://shop.test/p)", "2. find price", "price is $4", "$0.0105"):
            assert part in text
        assert cli.main(["status", "r3", "--json"]) == 0
        assert json.loads(capsys.readouterr().out)["cost_usd"] == 0.0105
    finally:
        os.close(fd)
    assert cli.main(["steer", "r3", "too late"]) == 2 and "not running" in capsys.readouterr().err


def test_page_returns_any_page_a_finished_run_saved(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    d = make_run(tmp_path, "r4", {"goal": "g"}, {}, {})
    pages = [{"step": 1, "title": "Home", "url": "https://a.test/", "image": "/c/1.jpg", "text": "/c/1.txt"},
             {"step": 2, "title": "Item", "url": "https://a.test/i", "image": "/c/2.jpg", "text": "/c/2.txt"}]
    (d / "result.json").write_text(json.dumps({"status": "done", "image": "/c/2.jpg", "pages": pages,
                                               "key_pages": [{**pages[0], "why": "the price"}]}))
    assert cli.main(["page", "r4", "--step", "1", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"id": "r4", "status": "done", **pages[0]}
    assert cli.main(["status", "r4"]) == 0
    assert "key page: step 1 Home (https://a.test/): the price -> /c/1.jpg" in capsys.readouterr().out
    assert cli.main(["page", "r4", "--step", "5", "--json"]) == 0      # still on Item at step 5
    assert json.loads(capsys.readouterr().out)["title"] == "Item"
    assert cli.main(["page", "r4", "--step", "0"]) == 2


def test_tasks_come_from_stdin_as_json_lines_and_run_at_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    lines = [json.dumps({"goal": "a", "start": "https://a.test"}), json.dumps({"goal": "b"})]
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n".join(lines) + "\n"))
    running, peak = [], []

    async def fake_run(task, cdp=None, log=None, **opts):
        running.append(task.id)
        peak.append(len(running))
        await asyncio.sleep(0.01)
        running.remove(task.id)
        return fake_result(task, "done" if task.goal == "a" else "failed")

    class FakeCDP:
        @classmethod
        async def connect(cls, url):
            return cls()

        async def close(self):
            pass

    monkeypatch.setattr(cli, "run", fake_run)
    monkeypatch.setattr("parachute.cdp.CDP", FakeCDP)
    code = cli.main(["run", "--task", "-", "--json", "--save-dir", "none"])
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert sorted(r["task"] for r in rows) == ["task1", "task2"] and max(peak) == 2
    assert code == 1                              # one task failed, so the batch did not all finish


def test_tasks_are_read_only_unless_the_flag_or_the_task_says_otherwise():
    parse = cli.parser().parse_args
    assert "read_only" not in cli.read_tasks(parse(["run", "x"]))[0]              # the Task default applies
    assert cli.read_tasks(parse(["run", "x", "--no-read-only"]))[0]["read_only"] is False
    assert jobs.task_from({"goal": "x"}).read_only is True
    assert jobs.task_from({"goal": "x", "read_only": False}).read_only is False


def test_base_url_defaults_to_environment_and_cli_overrides_it(monkeypatch):
    monkeypatch.setenv("PARACHUTE_BASE_URL", "https://env.example/v1")
    parse = cli.parser().parse_args

    args = parse(["run", "x"])
    assert args.base_url == "https://env.example/v1"

    args = parse(["run", "x", "--base-url", "https://flag.example/v1"])
    assert args.base_url == "https://flag.example/v1"


def test_a_setup_problem_prints_one_line_saying_what_to_do_and_exits_4(monkeypatch, capsys):
    from parachute.cdp import CDP

    async def fail(cls, url):
        from parachute.cdp import SetupError
        raise SetupError(f"can't reach Chrome at {url}")
    monkeypatch.setattr(CDP, "connect", classmethod(fail))
    assert cli.main(["run", "x", "--json", "--cdp", "http://127.0.0.1:1"]) == 4
    out, err = capsys.readouterr()
    assert json.loads(out) == {"status": "error", "reason": "can't reach Chrome at http://127.0.0.1:1"}
    assert err.strip() == "parachute: can't reach Chrome at http://127.0.0.1:1"


def test_no_goal_is_a_usage_error(capsys):
    try:
        cli.main(["run"])
        raise AssertionError("expected exit 2")
    except SystemExit as e:
        assert e.code == 2 and "give a goal" in capsys.readouterr().err


def test_a_mistake_in_the_command_prints_one_line_and_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    broken, no_goal = tmp_path / "broken.json", tmp_path / "no-goal.json"
    broken.write_text("{goal")
    no_goal.write_text('{"start": "https://a.test"}')
    for argv, says in ((["status", "nope"], "no run 'nope'"), (["wait", "nope"], "no run 'nope'"),
                       (["run", "--task", str(tmp_path / "none.json")], "none.json: No such file"),
                       (["run", "--task", str(broken)], "is not JSON"), (["start", "--task", str(no_goal)], "with a goal"),
                       (["replay", str(tmp_path / "none.jsonl")], "none.jsonl: No such file")):
        assert cli.main(argv) == 2
        err = capsys.readouterr().err
        assert says in err and err.count("\n") == 1


def test_a_sandbox_that_blocks_chrome_or_the_run_folder_is_named(monkeypatch, capsys):
    import urllib.error

    from parachute import cdp

    def refuse(*_, **__):
        raise urllib.error.URLError(PermissionError(1, "Operation not permitted"))
    monkeypatch.setattr(cdp.urllib.request, "urlopen", refuse)
    assert cli.main(["run", "x"]) == 4 and "sandbox" in capsys.readouterr().err
    assert cli.main(["doctor", "--api", "openrouter"]) == 4
    out = capsys.readouterr().out
    assert "sandbox" in out and "--user-data-dir" not in out          # starting another Chrome would not help

    def locked(*_):
        raise PermissionError(1, "Operation not permitted", "/home/u/.parachute/runs")
    monkeypatch.setattr(jobs, "record", locked)
    assert cli.main(["start", "x"]) == 4 and "PARACHUTE_RUNS" in capsys.readouterr().err


def test_doctor_says_what_to_fix_without_calling_anything(capsys):
    code = cli.main(["doctor", "--cdp", "http://127.0.0.1:1", "--api", "openrouter"])
    out = capsys.readouterr().out
    assert code == 4
    assert "--remote-debugging-port=9222" in out and "OPENROUTER_API_KEY" in out


def test_approvals_and_the_gate_come_from_flags_or_the_task():
    parse = cli.parser().parse_args
    [t] = cli.read_tasks(parse(["run", "x", "--approve", "Add to Cart", "--approve", "Place order", "--gate"]))
    assert t["approve"] == ["Add to Cart", "Place order"] and t["gate"] is True
    assert "approve" not in cli.read_tasks(parse(["run", "x"]))[0]
    task = jobs.task_from({"goal": "x", "approve": "Submit", "gate": True})
    assert task.approve == ["Submit"] and task.gate


def test_resume_carries_only_the_new_approvals(tmp_path, monkeypatch):
    # An approval is for one step: one the first run used up, or never needed, is not given again.
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    make_run(tmp_path, "r5", {"goal": "buy", "approve": ["Add to Cart", "Gift wrap"], "gate": True}, {},
             {"url": "https://shop.test/checkout"})
    started = {}
    monkeypatch.setattr(jobs, "start", lambda task, opts, resumed_from=None: started.update(task=task) or {"id": "r6"})
    (tmp_path / "r5" / "result.json").write_text(json.dumps({"id": "r5", "status": "handoff", "tab": "T1",
                                                               "handoff": {"confirm": {"label": "Place your order", "page": "m1"}}}))
    jobs.resume("r5", {}, approve=["Place your order"])
    assert jobs.task_from(started["task"]).stopped_at == {"label": "Place your order", "page": "m1"}
    assert started["task"]["approve"] == ["Place your order"] and started["task"]["gate"] is True
    jobs.resume("r5", {})
    assert "approve" not in started["task"]


def test_an_approval_counts_only_in_the_tab_it_was_given_for(tmp_path, monkeypatch):
    # A page loaded again has empty fields, so an approval given for the filled-in form is not one for this page.
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))
    make_run(tmp_path, "r7", {"goal": "buy", "act": True}, {}, {"url": "https://shop.test/checkout"})
    (tmp_path / "r7" / "result.json").write_text(json.dumps({"id": "r7", "status": "done", "tab": None}))
    started = {}
    monkeypatch.setattr(jobs, "start", lambda task, opts, resumed_from=None: started.update(task=task, opts=opts) or {"id": "r8"})
    jobs.resume("r7", {}, approve=["Place your order"], say="now order it")
    assert "approve" not in started["task"] and "is gone" in started["opts"]["notes"][-1] and started["task"]["goal"] == "now order it"


def test_files_to_upload_come_from_flags_or_the_task():
    parse = cli.parser().parse_args
    [t] = cli.read_tasks(parse(["run", "x", "--file", "a.pdf", "--file", "b.png"]))
    assert t["files"] == ["a.pdf", "b.png"] and jobs.task_from(t).files == ["a.pdf", "b.png"]
    assert "files" not in cli.read_tasks(parse(["run", "x"]))[0]


def test_an_output_file_comes_from_the_flag_or_the_task():
    parse = cli.parser().parse_args
    [t] = cli.read_tasks(parse(["run", "x", "--out", "rows.jsonl"]))
    assert t["out"] == "rows.jsonl" and jobs.task_from(t).out == "rows.jsonl"


def test_a_hand_off_from_run_can_be_resumed_like_one_from_start(tmp_path, monkeypatch, capsys):
    # run used to keep no record, so its hand-off said "resume with this run's id" and there was none.
    monkeypatch.setenv("PARACHUTE_RUNS", str(tmp_path))

    async def fake_run(task, cdp=None, log=None, progress=None, **opts):
        progress({"url": "https://shop.test/cart", "history": ["1. click Checkout -> failed: stopped"], "notes": []})
        r = fake_result(task, "handoff", None)
        r.tab, r.handoff = "TAB9", {"confirm": {"label": "Place order"}}
        return r

    class FakeCDP:
        @classmethod
        async def connect(cls, url):
            return cls()

        async def close(self):
            pass
    monkeypatch.setattr(cli, "run", fake_run)
    monkeypatch.setattr("parachute.cdp.CDP", FakeCDP)
    assert cli.main(["run", "buy it", "--gate", "--json", "--save-dir", "none"]) == 6
    out = json.loads(capsys.readouterr().out)
    assert out["id"] and jobs.status(out["id"])["status"] == "handoff"
    started = {}
    monkeypatch.setattr(jobs, "start", lambda task, opts, resumed_from=None: started.update(
        task=task, opts=opts, resumed_from=resumed_from) or {"id": "next"})
    jobs.resume(out["id"], {}, approve=["Place order"])
    assert started["opts"]["tab"] == "TAB9" and started["resumed_from"] == out["id"]
    assert started["opts"]["history"] == ["1. click Checkout -> failed: stopped"]
    assert started["task"]["approve"] == ["Place order"] and started["task"]["gate"] is True


def test_a_single_file_or_approval_given_as_a_string_is_one_item():
    task = jobs.task_from({"goal": "x", "files": "cv.pdf", "approve": "Send"})
    assert task.files == ["cv.pdf"] and task.approve == ["Send"]


def test_version_names_the_commit_it_was_installed_from(monkeypatch):
    def installed(record):
        monkeypatch.setattr(cli, "distribution", lambda name: SimpleNamespace(read_text=lambda file: record))
        return cli.version()

    assert installed('{"url": "u", "vcs_info": {"vcs": "git", "commit_id": "a02b49a40627"}}') == f"{__version__} (a02b49a)"
    assert installed('{"url": "u", "dir_info": {}}') == installed(None) == __version__   # from a folder, or a package index


def test_usage_lists_every_command_and_flag_and_no_other():
    import argparse
    import re

    from parachute.cli import parser
    top = parser()
    commands = next(a for a in top._actions if isinstance(a, argparse._SubParsersAction)).choices
    flags = {o for p in (top, *commands.values()) for a in p._actions for o in a.option_strings} - {"-h", "--help"}
    usage = (Path(__file__).parents[1] / "docs/usage.md").read_text()
    section = usage.split("\n## Commands and flags\n")[-1].split("\n## ")[0]
    listed = set(re.findall(r"(?<![\w-])--?[a-z][a-z-]*", section)) - {"--help"}
    assert listed == flags
    assert set(re.findall(r"^\| `([a-z]+)[ `]", section.split("\n### ")[0], re.M)) == set(commands)
