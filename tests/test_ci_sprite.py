"""The gate's steps run on the Sprite and report what happened there.

`tools/ci_sprite.py` is the `check` job's shell on the Sprite lane
(docs/harness.md, "The physical layer"; ADR-0028): each `run:` step of the
workflow executes on the Sprite, and the job on the hosted runner passes or
fails on what the driver reports. A driver that reports wrongly has no error
to show for itself: a step that failed there and passed here is a green gate
over a red tree. So this module runs the driver and the agent end to end
against a stand-in for the Sprite's API that executes on this machine.

Completeness ledger
-------------------
property:   a step's exit status and output are its script's, run in the
            checked-out tree; its `GITHUB_OUTPUT` and `GITHUB_STEP_SUMMARY`
            reach the runner and its `GITHUB_ENV` and `GITHUB_PATH` reach the
            later steps; one job holds the Sprite at a time; and every way
            the Sprite can fail under a step fails that step.
domain:     the step's own outcome {passes, fails, killed} x what it writes
            {output, summary, environment, path, nothing}; the claim {free,
            held and fresh, held and stale, lost mid-step}; the Sprite's
            answers {in form, refused once, refused for good, unauthorized,
            process gone}; who made a folder {a command, a file write};
            the checkout {a commit that exists, one that does
            not, a tree left dirty}; the variables a step is given {the
            run's identity, the gate's settings, the driver's settings, the
            token, anything else}.
registry:   `ci_sprite.travels` is the one rule for what reaches the Sprite;
            `_check_job_variables()` reads every `env:` key the check job
            writes, so a variable added to the workflow that the rule drops
            fails `test_every_variable_the_gate_gives_a_step_reaches_the_sprite`.
held by:    a Pin (this module). The driver and the agent are two processes
            on two machines speaking JSON; no type crosses the wire.
does not prove:  that the Sprite's API behaves as the stand-in does. The
            stand-in implements the three calls the driver makes from the
            API's own reference (`ssh docs@sprites.dev`): the write, the
            exec with its event stream, and their HTTP errors. The API
            writes as root and runs commands as the Sprite's user; on one
            machine with one user the stand-in models that by mode bits (a
            folder a write made takes no new file, a written file takes no
            change), which a test run as root would not feel. It refuses a
            request that names no API version, where docs.fly.io/sprites/api
            says the older API answers one; what the Sprite's API does with
            such a request is not shown here. The token's
            scope, the ten-minute exec bound and the keep-awake hold exist
            only on the Sprite and are shown by a gate run there. Nor that
            GitHub evaluates the job's `shell:` expression as written: the
            workflow tests read it as text.
red under:  `test_a_step_fails_as_its_script_fails` fails if the driver
            returns anything but the script's status;
            `test_a_step_whose_process_is_gone_fails` fails if the poll loop
            stops asking whether the process lives;
            `test_a_second_job_waits_for_the_first` fails if `acquire` hands
            out a held claim; `test_a_job_that_lost_the_sprite_fails` fails
            if `poll` stops reporting the owner;
            `test_the_token_never_reaches_the_sprite` fails if `travels`
            lets the token through;
            `test_every_request_names_the_api_version` fails if `_call`
            drops the version header;
            `test_no_folder_on_the_sprite_is_made_by_a_file_write` fails if
            `enter` writes before it makes the job's folders, and with the
            folders left to the write every step fails as it did on the
            Sprite (run 52180730595, 2026-12-27).
"""

from __future__ import annotations

import http.server
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
import urllib.parse
from collections.abc import Iterator
from typing import Any

import pytest
import yaml

_REPO = pathlib.Path(__file__).resolve().parent.parent
_DRIVER = _REPO / "tools" / "ci_sprite.py"
_WORKFLOW = _REPO / ".github" / "workflows" / "ci.yml"
_TOKEN = "fm2_the-token-under-test"
# The API version the stand-in is written from. Without it the API answers as its older version.
_VERSION = "2026-12-01"
_NAME = "gate-box"


class _Sprite:
    """A stand-in for one Sprite behind its HTTP API, executing on this machine."""

    def __init__(self, home: pathlib.Path) -> None:
        self.home = home
        self.root = home / "gate"
        self.refuse: list[int] = []
        self.calls: list[str] = []
        self.versions: list[str | None] = []
        self.writes: list[dict[str, list[str]]] = []
        self.env: dict[str, str] = {}
        bin_dir = home / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "python3").symlink_to(sys.executable)
        self._path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def _answer(self, code: int, body: bytes) -> None:
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _serve(self, method: str) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                url = urllib.parse.urlsplit(self.path)
                outer.calls.append(f"{method} {url.path}")
                if self.headers.get("Authorization") != f"Bearer {_TOKEN}":
                    return self._answer(401, b'{"error":{"code":"unauthorized","message":"bad token"}}')
                outer.versions.append(self.headers.get("Sprites-Api-Version"))
                if outer.versions[-1] != _VERSION:
                    return self._answer(400, b'{"error":{"code":"not_this_api","message":"no version named"}}')
                if outer.refuse:
                    return self._answer(outer.refuse.pop(0), b'{"error":"try later"}')
                prefix = f"/v1/sprites/{_NAME}"
                if method == "PUT" and url.path == f"{prefix}/fs/write":
                    # The stand-in's disk is its home: a write anywhere else on this machine is refused.
                    inside = os.path.realpath(outer.home) + os.sep
                    target = os.path.realpath(urllib.parse.parse_qs(url.query)["path"][0])
                    if not target.startswith(inside):
                        return self._answer(400, b'{"error":{"code":"invalid_path"}}')
                    query = urllib.parse.parse_qs(url.query)
                    outer.writes.append(query)
                    if not outer.wrote(target, body, query.get("mkdirParents", ["true"])[0] != "false"):
                        return self._answer(400, b'{"error":{"code":"no_such_directory"}}')
                    return self._answer(200, json.dumps({"path": target, "size": len(body)}).encode())
                if method == "POST" and url.path == f"{prefix}/exec":
                    return self._answer(200, outer.exec(json.loads(body)))
                return self._answer(404, b'{"error":{"code":"not_found"}}')

            def do_PUT(self) -> None:
                self._serve("PUT")

            def do_POST(self) -> None:
                self._serve("POST")

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.api = f"http://127.0.0.1:{self._server.server_address[1]}/v1"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def wrote(self, target: str, body: bytes, makes_folders: bool) -> bool:
        """One fs/write. The API writes as root and a command runs as the Sprite's user.

        This machine has one user, so what root owns is modelled by its
        consequence: a folder the write makes is one no command can write
        in, and a file it writes is one no command can change.
        """
        missing = []
        folder = os.path.dirname(target)
        while not os.path.isdir(folder):
            missing.append(folder)
            folder = os.path.dirname(folder)
        if missing and not makes_folders:
            return False
        for made in reversed(missing):
            os.mkdir(made)
        if os.path.lexists(target):
            os.unlink(target)
        with open(target, "wb") as handle:
            handle.write(body)
        os.chmod(target, 0o444)
        for made in missing:
            os.chmod(made, 0o555)
        return True

    def exec(self, request: dict[str, Any]) -> bytes:
        env = {"PATH": self._path, "HOME": str(self.home), **self.env}
        events: list[dict[str, Any]] = [{"type": "exec_status", "status": "running"}]
        try:
            done = subprocess.run(
                ["/bin/sh", "-c", request["command"]], cwd=self.home, env=env,
                capture_output=True, text=True, check=False, timeout=request["timeout_ms"] / 1000,
            )
            events.append({"type": "exec", "exit_status": done.returncode,
                           "stdout": done.stdout, "stderr": done.stderr})
        except subprocess.TimeoutExpired:
            events.append({"type": "error", "error": {"code": "exec_timeout", "message": "timed out"}})
        return "".join(json.dumps(event) + "\n" for event in events).encode()

    def close(self) -> None:
        self._server.shutdown()


class _Ran:
    def __init__(self, done: subprocess.CompletedProcess[str], output: str, summary: str) -> None:
        self.returncode = done.returncode
        self.stdout = done.stdout
        self.stderr = done.stderr
        self.output = output
        self.summary = summary


class _Job:
    """One gate job's driver, as the hosted runner would run it."""

    def __init__(self, sprite: _Sprite, tmp: pathlib.Path, run_id: int, origin: pathlib.Path, sha: str) -> None:
        self.sprite = sprite
        self.temp = tmp / f"runner-{run_id}"
        self.temp.mkdir()
        self.job = f"{run_id}-1"
        self.env = {
            "PATH": os.environ["PATH"],
            "CI_SPRITE_API": sprite.api,
            "CI_SPRITE_ROOT": str(sprite.root),
            "CI_SPRITE": _NAME,
            "SPRITES_TOKEN": _TOKEN,
            "CI_SPRITE_POLL_SECONDS": "0.05",
            "CI_SPRITE_PATIENCE_SECONDS": "3",
            "RUNNER_TEMP": str(self.temp),
            "GITHUB_RUN_ID": str(run_id),
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": sha,
            "GITHUB_SERVER_URL": origin.parent.as_uri(),
            "GITHUB_REPOSITORY": origin.name,
            "GITHUB_OUTPUT": str(self.temp / "output"),
            "GITHUB_STEP_SUMMARY": str(self.temp / "summary"),
            "CI": "true",
        }

    def drive(self, *args: str, env: dict[str, str] | None = None, timeout: float = 60) -> _Ran:
        for name in ("output", "summary"):
            (self.temp / name).write_text("")
        done = subprocess.run(
            [sys.executable, str(_DRIVER), *args], env={**self.env, **(env or {})},
            capture_output=True, text=True, check=False, timeout=timeout, cwd=str(_REPO),
        )
        return _Ran(done, (self.temp / "output").read_text(), (self.temp / "summary").read_text())

    def step(self, script: str, env: dict[str, str] | None = None) -> _Ran:
        path = self.temp / "step.sh"
        path.write_text(script)
        return self.drive("step", str(path), env=env)

    def start(self, script: str) -> subprocess.Popen[str]:
        path = self.temp / "long.sh"
        path.write_text(script)
        return subprocess.Popen(
            [sys.executable, str(_DRIVER), "step", str(path)], env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=str(_REPO),
        )

    def agent(self, *words: str) -> dict[str, Any]:
        """One agent verb, sent as the driver sends it."""
        command = " ".join(["python3", str(self.sprite.root / "jobs" / self.job / "ci_sprite.py"), "agent", *words])
        last = json.loads(self.sprite.exec({"command": command, "timeout_ms": 30000}).decode().splitlines()[-1])
        answer: dict[str, Any] = json.loads(last["stdout"].strip().splitlines()[-1])
        return answer


def _git(repo: pathlib.Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        capture_output=True, text=True, check=True,
    )
    return done.stdout.strip()


class _World:
    def __init__(self, tmp: pathlib.Path) -> None:
        self.tmp = tmp
        self.origin = tmp / "origin"
        self.origin.mkdir()
        _git(self.origin, "init", "-q")
        _git(self.origin, "config", "uploadpack.allowAnySHA1InWant", "true")
        (self.origin / "file.txt").write_text("under test\n")
        _git(self.origin, "add", "-A")
        _git(self.origin, "commit", "-q", "-m", "one")
        self.sha = _git(self.origin, "rev-parse", "HEAD")
        self.sprite = _Sprite(tmp / "sprite-home")
        self._runs = 100

    def job(self) -> _Job:
        self._runs += 1
        return _Job(self.sprite, self.tmp, self._runs, self.origin, self.sha)

    def entered(self) -> _Job:
        job = self.job()
        ran = job.drive("enter")
        assert ran.returncode == 0, ran.stdout + ran.stderr
        return job


@pytest.fixture
def world(tmp_path: pathlib.Path) -> Iterator[_World]:
    made = _World(tmp_path)
    yield made
    made.sprite.close()


def _until(what: str, done: Any, seconds: float = 20) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        time.sleep(0.05)


def test_a_step_runs_in_the_checked_out_tree(world: _World) -> None:
    job = world.entered()
    ran = job.step("cat file.txt\npwd\n")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert ran.stdout.splitlines() == ["under test", str((world.sprite.root / "src").resolve())]


@pytest.mark.parametrize("status", [1, 3, 127])
def test_a_step_fails_as_its_script_fails(world: _World, status: int) -> None:
    """Red under: `step` returning anything but the status the Sprite reports."""
    job = world.entered()
    ran = job.step(f"echo before\nexit {status}\n")
    assert ran.returncode == status
    assert "before" in ran.stdout


def test_a_step_stops_at_its_first_failing_command(world: _World) -> None:
    job = world.entered()
    ran = job.step("echo one\nfalse\necho two\n")
    assert ran.returncode == 1
    assert "one" in ran.stdout and "two" not in ran.stdout


def test_a_killed_step_fails(world: _World) -> None:
    job = world.entered()
    ran = job.step("kill -KILL $$\n")
    assert ran.returncode == 128 + 9


def test_a_long_step_reports_all_of_its_output_once(world: _World) -> None:
    job = world.entered()
    lines = [f"line {n} " + "x" * 200 for n in range(3000)]
    script = "".join(f"echo '{line}'\n" if n % 500 else f"sleep 0.2\necho '{line}'\n" for n, line in enumerate(lines))
    ran = job.step(script)
    assert ran.returncode == 0, ran.stderr
    assert ran.stdout.splitlines() == lines


def test_output_that_is_not_ascii_arrives_whole(world: _World) -> None:
    job = world.entered()
    text = "passed — ✓ 测试 " * 20000
    (world.origin / "text").write_text(text)
    _git(world.origin, "add", "-A")
    _git(world.origin, "commit", "-q", "-m", "two")
    job.env["GITHUB_SHA"] = _git(world.origin, "rev-parse", "HEAD")
    assert job.drive("enter").returncode == 0
    ran = job.step("cat text\n")
    assert ran.stdout == text


def test_what_a_step_outputs_reaches_the_runner(world: _World) -> None:
    job = world.entered()
    ran = job.step('echo "verdict=run" >> "$GITHUB_OUTPUT"\necho "key=abc" >> "$GITHUB_OUTPUT"\n'
                   'echo "reuse: run" >> "$GITHUB_STEP_SUMMARY"\n')
    assert ran.returncode == 0, ran.stderr
    assert ran.output.splitlines() == ["verdict=run", "key=abc"]
    assert ran.summary.splitlines() == ["reuse: run"]


def test_a_failed_step_still_reports_what_it_output(world: _World) -> None:
    job = world.entered()
    ran = job.step('echo "verdict=run" >> "$GITHUB_OUTPUT"\nexit 1\n')
    assert ran.returncode == 1
    assert ran.output.splitlines() == ["verdict=run"]


def test_the_environment_and_path_a_step_sets_reach_the_later_steps(world: _World) -> None:
    job = world.entered()
    first = job.step('mkdir -p "$RUNNER_TOOL_CACHE/venv/bin"\n'
                     'printf \'#!/bin/sh\\necho from the venv\\n\' > "$RUNNER_TOOL_CACHE/venv/bin/gate-tool"\n'
                     'chmod +x "$RUNNER_TOOL_CACHE/venv/bin/gate-tool"\n'
                     'echo "$RUNNER_TOOL_CACHE/venv/bin" >> "$GITHUB_PATH"\n'
                     'echo "CI_REUSE_STORE=$RUNNER_TOOL_CACHE/greens" >> "$GITHUB_ENV"\n')
    assert first.returncode == 0, first.stdout + first.stderr
    second = job.step('gate-tool\necho "$CI_REUSE_STORE"\n')
    assert second.returncode == 0, second.stdout + second.stderr
    cache = (world.sprite.root / "cache").resolve()
    assert second.stdout.splitlines() == ["from the venv", f"{cache}/greens"]


def test_the_tool_cache_is_on_the_sprite_and_outlives_the_job(world: _World) -> None:
    first = world.entered()
    assert first.step('echo kept > "$RUNNER_TOOL_CACHE/stamp"\n').returncode == 0
    assert first.drive("leave").returncode == 0
    second = world.entered()
    assert second.step('cat "$RUNNER_TOOL_CACHE/stamp"\n').stdout == "kept\n"


def test_a_multi_line_environment_value_is_refused(world: _World) -> None:
    """Red under: `_settle_files` reading a line it cannot parse as no variable."""
    job = world.entered()
    ran = job.step('printf \'NOTES<<EOF\\none\\ntwo\\nEOF\\n\' >> "$GITHUB_ENV"\n')
    assert ran.returncode == 1
    assert "GITHUB_ENV" in ran.stdout and "multi-line" in ran.stdout


def test_a_step_is_given_the_runs_identity_and_the_gates_settings(world: _World) -> None:
    job = world.entered()
    ran = job.step('echo "$GITHUB_SHA $GITHUB_RUN_ID $CI $CI_REUSE $CI_REUSE_KEY"\n',
                   env={"CI_REUSE": "off", "CI_REUSE_KEY": "k1"})
    assert ran.stdout == f"{world.sha} {job.env['GITHUB_RUN_ID']} true off k1\n"


def test_the_token_never_reaches_the_sprite(world: _World) -> None:
    """Red under: `travels` passing `SPRITES_TOKEN`, or the driver writing it anywhere."""
    job = world.entered()
    ran = job.step("env\n")
    assert ran.returncode == 0
    assert _TOKEN not in ran.stdout
    assert "SPRITES_TOKEN" not in ran.stdout and "CI_SPRITE" not in ran.stdout
    held = [path for path in world.sprite.root.rglob("*") if path.is_file() and _TOKEN.encode() in path.read_bytes()]
    assert held == []


def _check_job_variables() -> set[str]:
    check = yaml.safe_load(_WORKFLOW.read_text())["jobs"]["check"]
    names = set(check.get("env", {}))
    for step in check["steps"]:
        names |= set(step.get("env", {}))
    return names


def _driver_module() -> Any:
    spec = importlib.util.spec_from_file_location("ci_sprite", _DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_variable_the_gate_gives_a_step_reaches_the_sprite() -> None:
    """Red under: an `env:` key in the check job that `travels` drops, so the step differs by lane."""
    travels = _driver_module().travels
    names = _check_job_variables()
    assert {"CI_REUSE", "CI_REUSE_KEY", "SPRITES_TOKEN", "CI_SPRITE"} <= names
    drivers_own = {"SPRITES_TOKEN", "CI_SPRITE"}
    assert {name for name in names if not travels(name)} == drivers_own


def test_no_file_a_step_writes_on_the_runner_is_named_to_the_sprite() -> None:
    travels = _driver_module().travels
    for name in ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH", "GITHUB_STEP_SUMMARY", "GITHUB_WORKSPACE",
                 "GITHUB_TOKEN", "SPRITES_TOKEN", "HOME", "PATH"):
        assert not travels(name), name


def test_the_checkout_is_the_commit_under_test_and_nothing_else(world: _World) -> None:
    job = world.entered()
    assert job.step("echo stray > left-behind\necho changed > file.txt\n").returncode == 0
    assert job.drive("enter").returncode == 0
    ran = job.step("cat file.txt\nls\ngit status --porcelain\ngit rev-parse HEAD\n")
    assert ran.stdout.splitlines() == ["under test", "file.txt", world.sha]


def test_a_commit_that_does_not_exist_fails_the_job(world: _World) -> None:
    job = world.job()
    job.env["GITHUB_SHA"] = "0" * 40
    ran = job.drive("enter")
    assert ran.returncode == 1
    assert "::error" in ran.stdout and "git fetch" in ran.stdout


def test_a_second_job_waits_for_the_first(world: _World) -> None:
    """Red under: `_acquire` answering held while another job's claim is fresh."""
    first = world.entered()
    second = world.job()
    waiting = subprocess.Popen(
        [sys.executable, str(_DRIVER), "enter"], env=second.env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=str(_REPO),
    )
    try:
        _until("the second job to ask", lambda: (world.sprite.root / "jobs" / second.job).exists())
        time.sleep(0.5)
        assert waiting.poll() is None
        assert first.step("echo still mine\n").stdout == "still mine\n"
        assert first.drive("leave").returncode == 0
        out, _ = waiting.communicate(timeout=30)
    finally:
        waiting.kill()
    assert waiting.returncode == 0, out
    assert f"waiting behind gate job {first.job}" in out
    assert second.step("echo now mine\n").stdout == "now mine\n"


def test_leaving_stops_the_jobs_processes(world: _World) -> None:
    job = world.entered()
    marker = world.tmp / "alive"
    running = job.start(f"while true; do date > {marker}; sleep 0.1; done\n")
    try:
        _until("the step to start", marker.exists)
        assert job.drive("leave").returncode == 0
        time.sleep(0.5)
        before = marker.read_text()
        time.sleep(0.5)
        assert marker.read_text() == before
    finally:
        running.kill()
        running.communicate()


def test_a_job_whose_driver_went_quiet_loses_the_sprite_and_its_processes(world: _World) -> None:
    first = world.entered()
    marker = world.tmp / "alive"
    running = first.start(f"while true; do date > {marker}; sleep 0.1; done\n")
    _until("the step to start", marker.exists)
    running.kill()
    running.communicate()
    world.sprite.env["CI_SPRITE_STALE_SECONDS"] = "0.5"
    time.sleep(1)
    second = world.entered()
    time.sleep(0.5)
    before = marker.read_text()
    time.sleep(0.5)
    assert marker.read_text() == before
    assert second.step("echo mine\n").stdout == "mine\n"
    assert not (world.sprite.root / "jobs" / first.job).exists()


def test_a_job_that_lost_the_sprite_fails(world: _World) -> None:
    """Red under: `poll` not reporting the owner, or `step` not reading it."""
    first = world.entered()
    running = first.start("sleep 30\n")
    try:
        _until("the step to start", lambda: any((world.sprite.root / "jobs" / first.job / "steps").glob("*.pid")))
        (world.sprite.root / "lease.json").write_text(json.dumps({"owner": "999-1", "beat": time.time()}))
        out, _ = running.communicate(timeout=30)
    finally:
        running.kill()
    assert running.returncode == 1
    assert "lost the Sprite to gate job 999-1" in out


def test_a_step_whose_process_is_gone_fails(world: _World) -> None:
    """Red under: the poll loop waiting on a status file no process will write."""
    job = world.entered()
    running = job.start("sleep 30\n")
    try:
        steps = world.sprite.root / "jobs" / job.job / "steps"
        _until("the step to start", lambda: any(steps.glob("*.pid")))
        group = int(next(steps.glob("*.pid")).read_text())
        os.killpg(group, 9)
        out, _ = running.communicate(timeout=30)
    finally:
        running.kill()
    assert running.returncode == 1
    assert "is gone and left no result" in out


def test_a_sprite_that_fails_once_is_asked_again(world: _World) -> None:
    job = world.entered()
    world.sprite.refuse = [503, 429]
    ran = job.step("echo through\n")
    assert ran.returncode == 0, ran.stdout
    assert "through" in ran.stdout and "trying again" in ran.stdout


def test_a_sprite_that_stays_down_fails_the_step_and_says_it_is_no_verdict(world: _World) -> None:
    job = world.entered()
    world.sprite.refuse = [503] * 200
    ran = job.step("echo through\n")
    assert ran.returncode == 1
    assert "::error" in ran.stdout and "no verdict on the change" in ran.stdout


def test_a_refused_token_fails_at_once(world: _World) -> None:
    job = world.job()
    before = len(world.sprite.calls)
    ran = job.drive("enter", env={"SPRITES_TOKEN": "fm2_wrong"})
    assert ran.returncode == 1
    assert "HTTP 401" in ran.stdout
    assert len(world.sprite.calls) == before + 1
    assert "fm2_wrong" not in ran.stdout + ran.stderr


@pytest.mark.parametrize("missing", ["SPRITES_TOKEN", "CI_SPRITE"])
def test_a_job_routed_here_without_the_sprites_settings_fails(world: _World, missing: str) -> None:
    job = world.job()
    ran = job.drive("enter", env={missing: ""})
    assert ran.returncode == 1
    assert f"`{missing}` is not set" in ran.stdout


def test_leaving_a_sprite_never_entered_warns_and_passes(world: _World) -> None:
    ran = world.job().drive("leave")
    assert ran.returncode == 0
    assert "::warning" in ran.stdout and "was not released" in ran.stdout


def test_a_root_outside_the_sprites_disk_is_refused_by_the_stand_in(world: _World, tmp_path: pathlib.Path) -> None:
    """The stand-in writes only under its home, so a driver that wrote elsewhere would fail here."""
    job = world.job()
    ran = job.drive("enter", env={"CI_SPRITE_ROOT": str(tmp_path / "elsewhere")})
    assert ran.returncode == 1
    assert "HTTP 400" in ran.stdout
    assert not [path for path in (tmp_path / "elsewhere").rglob("*") if path.is_file()]


def test_no_folder_on_the_sprite_is_made_by_a_file_write(world: _World) -> None:
    """Red under: `enter` writing before `_folder`, or `_put` leaving the API free to make folders."""
    job = world.entered()
    assert job.step("echo here > made-by-the-step\n").returncode == 0
    assert len(world.sprite.writes) == 3
    assert all(write.get("mkdirParents") == ["false"] for write in world.sprite.writes)


def test_the_jobs_folder_is_gone_when_the_job_leaves(world: _World) -> None:
    job = world.entered()
    assert job.step("true\n").returncode == 0
    folder = world.sprite.root / "jobs" / job.job
    assert {"ci_sprite.py", "steps"} <= {path.name for path in folder.iterdir()}
    assert job.drive("leave").returncode == 0
    assert not folder.exists()


def test_a_step_on_a_sprite_never_entered_fails(world: _World) -> None:
    ran = world.job().step("true\n")
    assert ran.returncode == 1
    assert "HTTP 400" in ran.stdout


def test_every_request_names_the_api_version(world: _World) -> None:
    """Red under: `_call` sending no `Sprites-Api-Version`, which the stand-in refuses as the older API."""
    job = world.entered()
    assert job.step("echo here\n").returncode == 0
    assert job.drive("leave").returncode == 0
    assert set(world.sprite.versions) == {_VERSION}
    assert {call.split()[0] for call in world.sprite.calls} == {"PUT", "POST"}


def test_the_router_and_the_driver_name_one_api_version() -> None:
    router = (_REPO / "tools" / "ci-route.sh").read_text()
    named = [line.partition("=")[2] for line in router.splitlines() if line.startswith("SPRITES_API_VERSION=")]
    assert named == [_VERSION]
    assert _driver_module().API_VERSION == _VERSION


def test_a_verb_sent_twice_does_its_work_once(world: _World) -> None:
    job = world.entered()
    steps = world.sprite.root / "jobs" / job.job / "steps"
    steps.mkdir(exist_ok=True)
    (steps / "7.sh").write_text("echo ran >> $GITHUB_WORKSPACE/../count\nsleep 0.3\n")
    (steps / "7.env").write_text("{}")
    job.agent("start", "7")
    job.agent("start", "7")
    _until("the step to finish", (steps / "7.status").exists)
    assert (world.sprite.root / "count").read_text() == "ran\n"
    assert job.agent("acquire") == {"held": True, "owner": job.job}
    assert job.agent("acquire") == {"held": True, "owner": job.job}


def test_the_drivers_waits_fit_inside_the_claims_life() -> None:
    """A driver still trying has not lost its claim; red under either bound passing STALE_SECONDS."""
    module = _driver_module()
    assert module.PATIENCE_SECONDS + 15 + module.POLL_SECONDS < module.STALE_SECONDS
    assert module.CHECKOUT_SECONDS + 30 < module.STALE_SECONDS


# The workflow's wiring. A parse cannot show GitHub evaluating it; it shows
# the clauses are the ones written.


def _check() -> dict[str, Any]:
    check: dict[str, Any] = yaml.safe_load(_WORKFLOW.read_text())["jobs"]["check"]
    return check


def _named(step: dict[str, Any]) -> str:
    return str(step.get("name") or step.get("uses"))


def test_the_sprite_lanes_shell_is_the_driver_and_the_other_lanes_keep_the_default() -> None:
    shell = _check()["defaults"]["run"]["shell"]
    assert shell == ("${{ needs.route.outputs.lane == 'sprite' && 'python3 tools/ci_sprite.py step {0}' "
                     "|| 'bash -e {0}' }}")


def test_only_the_sprite_lane_holds_the_token() -> None:
    env = _check()["env"]
    assert env["SPRITES_TOKEN"] == "${{ needs.route.outputs.lane == 'sprite' && secrets.SPRITES_TOKEN || '' }}"
    for step in _check()["steps"]:
        assert "SPRITES_TOKEN" not in step.get("env", {}), _named(step)


def test_the_steps_that_run_on_the_runner_are_the_drivers_own() -> None:
    """Every other `run:` step takes the job's shell, so on the Sprite lane it runs on the Sprite."""
    on_runner = {_named(step): step for step in _check()["steps"] if "run" in step and "shell" in step}
    assert set(on_runner) == {"The route picked a lane", "The Sprite takes the job", "The Sprite is released"}
    for step in on_runner.values():
        assert step["shell"] == "bash"
    assert on_runner["The Sprite takes the job"]["if"] == "needs.route.outputs.lane == 'sprite'"
    assert on_runner["The Sprite takes the job"]["run"] == "python3 tools/ci_sprite.py enter"


def test_the_sprite_is_taken_before_any_step_runs_there_and_released_whatever_happened() -> None:
    steps = _check()["steps"]
    names = [_named(step) for step in steps]
    shelled = [n for n, step in zip(names, steps, strict=True) if "run" in step and "shell" not in step]
    (checkout,) = [n for n in names if n.startswith("actions/checkout@")]
    assert names.index(checkout) < names.index("The Sprite takes the job") < names.index(shelled[0])
    assert names[-1] == "The Sprite is released"
    release = steps[-1]
    assert release["if"] == "${{ always() && needs.route.outputs.lane == 'sprite' }}"
    assert release["run"].strip() == "python3 tools/ci_sprite.py leave"


def test_no_lane_is_excused_a_check() -> None:
    """A check step is conditioned on the reuse verdict alone, so the Sprite lane runs each one."""
    for step in _check()["steps"]:
        run = str(step.get("run", ""))
        if run.split()[:1] in (["mypy"], ["pytest"]):
            assert step["if"] == "steps.reuse.outputs.verdict != 'reuse'", _named(step)
            assert "shell" not in step, _named(step)


def test_the_sprite_keeps_a_venv_and_its_own_greens() -> None:
    venv = next(step for step in _check()["steps"] if _named(step).startswith("Venv"))
    assert venv["if"] == "needs.route.outputs.lane == 'laptop' || needs.route.outputs.lane == 'sprite'"
    assert "CI_REUSE_STORE=$RUNNER_TOOL_CACHE/" in venv["run"]


def test_the_sprite_lane_is_a_lane_the_first_step_accepts() -> None:
    guard = _check()["steps"][0]
    assert "needs.route.outputs.lane != 'sprite'" in guard["if"]
    route = yaml.safe_load(_WORKFLOW.read_text())["jobs"]["route"]
    pick = next(step for step in route["steps"] if step.get("id") == "pick")
    assert pick["env"]["SPRITES_TOKEN"] == "${{ secrets.SPRITES_TOKEN }}"
    assert pick["env"]["CI_SPRITE"] == "${{ vars.CI_SPRITE }}"
