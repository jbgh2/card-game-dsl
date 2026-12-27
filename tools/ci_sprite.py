#!/usr/bin/env python3
"""tools/ci_sprite.py -- runs the merge gate's steps on a Sprite.

docs/harness.md ("The physical layer") owns the rule: the gate's `check` job
has a third lane, a Sprite (a Fly.io microVM that sleeps when idle), taken
when the laptop cannot start a job at once (ADR-0028). On that lane the job
itself sits on a hosted Linux runner and every `run:` step of the workflow
executes on the Sprite: this file is the job's shell there, so the steps are
the ones .github/workflows/ci.yml writes for every lane and no second list of
checks exists.

Two halves, one file. The DRIVER runs on the hosted runner and speaks to the
Sprite's HTTP API. The AGENT is this same file, copied to the Sprite by the
driver, and does the work there.

    ci_sprite.py enter         take the Sprite for this job, check out the
                               commit under test at its constant path
    ci_sprite.py step SCRIPT   run one step's script on the Sprite, print its
                               output, exit with its status
    ci_sprite.py leave         stop this job's processes, give the Sprite up
    ci_sprite.py agent VERB    the Sprite's side; the driver's only caller

Contract
--------
Assumes:      the route job sent this job here (tools/ci-route.sh), so the
              repository names a Sprite (`CI_SPRITE`) and holds its token
              (`SPRITES_TOKEN`); the commit is fetchable without credentials.
Establishes:  a step's exit status and output are those of its script run on
              the Sprite in the checked-out tree; what it writes to
              `GITHUB_OUTPUT` and `GITHUB_STEP_SUMMARY` reaches the runner;
              what it writes to `GITHUB_ENV` and `GITHUB_PATH` reaches the
              later steps on the Sprite. One job holds the Sprite at a time.
Now illegal:  a step passing when the Sprite could not be reached, when its
              process vanished, or after the job lost the Sprite to another;
              the token reaching the Sprite or the log; a `GITHUB_ENV` line
              in a form the agent does not read passing as no variable.

A Sprite stops a command at ten minutes and sleeps thirty seconds after its
last one, so a step is started detached and polled; each poll renews a short
keep-awake hold and the job's claim on the Sprite. A job whose driver stops
polling loses the claim after STALE_SECONDS and its processes are stopped by
the job that takes it.

Needs python3 at 3.9 or later (standard library only) on both machines, and
bash and git on the Sprite.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator, Mapping
from typing import Any, NoReturn

API = os.environ.get("CI_SPRITE_API", "https://api.sprites.dev/v1")
# The version every request names. The API answers a request that names none as
# its older version, whose answers have another shape.
API_VERSION = "2026-12-01"
ROOT = os.environ.get("CI_SPRITE_ROOT", "/home/sprite/gate")
POLL_SECONDS = float(os.environ.get("CI_SPRITE_POLL_SECONDS", "5"))
PATIENCE_SECONDS = float(os.environ.get("CI_SPRITE_PATIENCE_SECONDS", "180"))
STALE_SECONDS = float(os.environ.get("CI_SPRITE_STALE_SECONDS", "300"))
CHECKOUT_SECONDS = 240
KEEP_AWAKE = "3m"
LOG_CHUNK = 200_000

# Where a step's own files live differs per machine, so these never travel.
_RUNNER_ONLY = frozenset({
    "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH", "GITHUB_STEP_SUMMARY", "GITHUB_STATE",
    "GITHUB_WORKSPACE", "GITHUB_EVENT_PATH", "GITHUB_ACTION_PATH", "GITHUB_TOKEN",
})


def travels(name: str) -> bool:
    """Whether a variable of the runner's step environment reaches the Sprite.

    The run's identity (`GITHUB_*`) and the gate's own settings (`CI`,
    `CI_*`) travel; the driver's settings (`CI_SPRITE*`) and everything else
    stay. tests/test_ci_sprite.py holds every `env:` key of the check job to
    this rule.
    """
    if name in _RUNNER_ONLY or name.startswith("CI_SPRITE"):
        return False
    return name == "CI" or name.startswith(("CI_", "GITHUB_"))


class Lost(Exception):
    """The Sprite did not answer, or answered out of form."""

    def __init__(self, message: str, *, final: bool = False) -> None:
        super().__init__(message)
        self.final = final


class Refused(Exception):
    """The agent ran and said no."""


def _fail(message: str) -> NoReturn:
    print(f"::error title=check::{message}")
    sys.exit(1)


# --------------------------------------------------------------------------
# The driver: the hosted runner's side.


def _need(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        _fail(f"the gate was routed to the Sprite and `{name}` is not set, so it did not run")
    return value


def _job() -> str:
    job = f"{_need('GITHUB_RUN_ID')}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
    if not re.fullmatch(r"[0-9]+-[0-9]+", job):
        _fail(f"`{job}` is not a run and its attempt")
    return job


def _call(method: str, path: str, body: bytes, content_type: str, timeout: float) -> bytes:
    url = f"{API}/sprites/{urllib.parse.quote(_need('CI_SPRITE'), safe='')}{path}"
    request = urllib.request.Request(url, data=body, method=method, headers={
        "Authorization": f"Bearer {_need('SPRITES_TOKEN')}",
        "Sprites-Api-Version": API_VERSION,
        "Content-Type": content_type,
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            answer: bytes = response.read()
            return answer
    except urllib.error.HTTPError as error:
        detail = error.read(2000).decode("utf-8", "replace").strip()
        raise Lost(f"HTTP {error.code} from {method} {path}: {detail}",
                   final=error.code in (400, 401, 403, 404, 413)) from None
    except (urllib.error.URLError, OSError) as error:
        raise Lost(f"{method} {path}: {error}") from None


def _patiently(what: str, attempt: Any) -> Any:
    """`attempt()`, tried again while the Sprite is lost, for PATIENCE_SECONDS."""
    deadline = time.monotonic() + PATIENCE_SECONDS
    wait = min(POLL_SECONDS, 2.0)
    while True:
        try:
            return attempt()
        except Lost as lost:
            if lost.final or time.monotonic() >= deadline:
                raise Lost(f"{what}: {lost}", final=True) from None
            print(f"sprite: {what}: {lost}; trying again", flush=True)
            time.sleep(wait)
            wait = min(wait * 2, 15.0)


def _put(path: str, data: bytes) -> None:
    """Writes one file into a folder `_folder` made.

    The API writes as root and a command runs as the Sprite's user, so a
    folder the write made would be one the agent cannot write in or remove.
    """
    query = urllib.parse.urlencode({"path": path, "mkdirParents": "false"})
    _patiently(f"writing {path}", lambda: _call(
        "PUT", f"/fs/write?{query}", data, "application/octet-stream", 60))


def _exec(words: list[str], timeout: float) -> tuple[int, str, str]:
    body = json.dumps({
        "command": shlex.join(words),
        "timeout_ms": int(timeout * 1000),
        "stream": False,
        "max_output_bytes": 4 * 1024 * 1024,
    }).encode()
    raw = _call("POST", "/exec", body, "application/json", timeout + 30)
    done: dict[str, Any] | None = None
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            raise Lost(f"the exec stream held a line that is not JSON: {line[:200]}") from None
        if not isinstance(event, dict):
            continue
        if event.get("type") == "error" or ("error" in event and event.get("type") != "exec"):
            error = event.get("error")
            code = (error.get("code") if isinstance(error, dict) else None) or event.get("code")
            raise Lost(f"the exec ended in an error: {code or error}")
        if event.get("type") == "exec":
            done = event
    if done is None or not isinstance(done.get("exit_status"), int):
        raise Lost("the exec stream ended with no result")
    return done["exit_status"], str(done.get("stdout", "")), str(done.get("stderr", ""))


def _folder(path: str) -> None:
    """Makes a folder on the Sprite as the user the agent runs as."""

    def once() -> None:
        status, out, err = _exec(["mkdir", "-p", path], 30)
        if status != 0:
            raise Refused((err or out).strip() or f"`mkdir -p {path}` exited {status}")

    _patiently(f"making {path}", once)


def _agent(job: str, verb: str, *args: str, timeout: float = 60) -> dict[str, Any]:
    """One agent verb on the Sprite. Every verb may be sent twice."""
    words = ["python3", f"{ROOT}/jobs/{job}/ci_sprite.py", "agent", verb, *args]

    def once() -> dict[str, Any]:
        status, out, err = _exec(words, timeout)
        if status != 0:
            raise Refused((err or out).strip() or f"the agent's `{verb}` exited {status}")
        try:
            answer = json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise Lost(f"the agent's `{verb}` did not answer in JSON: {out[:200]!r}") from None
        if not isinstance(answer, dict):
            raise Lost(f"the agent's `{verb}` did not answer with an object")
        return answer

    result: dict[str, Any] = _patiently(f"asking the Sprite to {verb}", once)
    return result


def enter() -> int:
    job = _job()
    sha = _need("GITHUB_SHA")
    url = f"{_need('GITHUB_SERVER_URL')}/{_need('GITHUB_REPOSITORY')}"
    _folder(f"{ROOT}/jobs/{job}/steps")
    _put(f"{ROOT}/jobs/{job}/ci_sprite.py", pathlib.Path(__file__).read_bytes())
    behind = None
    while True:
        claim = _agent(job, "acquire")
        if claim["held"]:
            break
        if claim["owner"] != behind:
            behind = claim["owner"]
            print(f"sprite: waiting behind gate job {behind}", flush=True)
        time.sleep(POLL_SECONDS)
    _agent(job, "checkout", url, sha, timeout=CHECKOUT_SECONDS)
    print(f"sprite: {os.environ['CI_SPRITE']} holds {sha} for gate job {job}")
    return 0


def _next_step(job: str) -> int:
    counter = pathlib.Path(os.environ.get("RUNNER_TEMP") or "/tmp") / f"ci-sprite-{job}.step"
    number = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(number))
    return number


def _append(target: str | None, text: str) -> None:
    if target and text:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(text if text.endswith("\n") else text + "\n")


def step(script: str) -> int:
    job = _job()
    number = str(_next_step(job))
    base = f"{ROOT}/jobs/{job}/steps/{number}"
    _put(f"{base}.sh", pathlib.Path(script).read_bytes())
    sent = {name: value for name, value in os.environ.items() if travels(name)}
    _put(f"{base}.env", json.dumps(sent).encode())
    _agent(job, "start", number)
    offset, wait, warned = 0, min(POLL_SECONDS, 1.0), False
    while True:
        seen = _agent(job, "poll", number, str(offset))
        if seen["log"]:
            sys.stdout.write(seen["log"])
            sys.stdout.flush()
        offset = seen["offset"]
        if not seen["held"]:
            _fail(f"this job lost the Sprite to gate job {seen['owner']} while the step ran; "
                  "its result is not this job's")
        if seen["status"] is not None and not seen["more"]:
            break
        if seen["gone"]:
            _fail("the step's process on the Sprite is gone and left no result; "
                  "the Sprite stopped under it")
        if seen["awake"] is False and not warned:
            warned = True
            print("sprite: the keep-awake hold was refused; the polls alone keep it awake")
        if not seen["log"]:
            time.sleep(wait)
            wait = min(wait * 2, POLL_SECONDS)
    _append(os.environ.get("GITHUB_OUTPUT"), seen["output"])
    _append(os.environ.get("GITHUB_STEP_SUMMARY"), seen["summary"])
    status: int = seen["status"]
    return status


def leave() -> int:
    job = _job()
    try:
        _agent(job, "release")
    except (Lost, Refused) as error:
        print(f"::warning title=check::the Sprite was not released ({error}); "
              f"the next job takes it after {int(STALE_SECONDS)} s")
    return 0


# --------------------------------------------------------------------------
# The agent: the Sprite's side. It finds its root and job from where it sits,
# <root>/jobs/<job>/ci_sprite.py, so the driver passes neither.


def _here() -> tuple[pathlib.Path, str]:
    me = pathlib.Path(__file__).resolve()
    return me.parents[2], me.parent.name


@contextlib.contextmanager
def _locked(root: pathlib.Path) -> Iterator[None]:
    root.mkdir(parents=True, exist_ok=True)
    with open(root / "lease.lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _lease(root: pathlib.Path) -> dict[str, Any] | None:
    try:
        lease = json.loads((root / "lease.json").read_text())
    except (OSError, ValueError):
        return None
    return lease if isinstance(lease, dict) and "owner" in lease and "beat" in lease else None


def _write(path: pathlib.Path, text: str) -> None:
    scratch = path.with_name(path.name + ".part")
    scratch.write_text(text)
    scratch.replace(path)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _stop_job(root: pathlib.Path, job: str) -> None:
    groups = []
    for record in (root / "jobs" / job / "steps").glob("*.pid"):
        with contextlib.suppress(ValueError, OSError):
            groups.append(int(record.read_text()))
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for group in groups:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(group, sig)
        deadline = time.monotonic() + 5
        while any(_alive(group) for group in groups) and time.monotonic() < deadline:
            time.sleep(0.1)


def _beat(root: pathlib.Path, job: str) -> tuple[bool, str]:
    """Renew this job's claim. `(held, owner)`."""
    with _locked(root):
        lease = _lease(root)
        if lease is None or lease["owner"] != job:
            return False, str(lease["owner"]) if lease else "nobody"
        _write(root / "lease.json", json.dumps({"owner": job, "beat": time.time()}))
        return True, job


def _acquire(root: pathlib.Path, job: str) -> dict[str, Any]:
    with _locked(root):
        lease = _lease(root)
        if lease is not None and lease["owner"] != job:
            if time.time() - float(lease["beat"]) <= STALE_SECONDS:
                return {"held": False, "owner": lease["owner"]}
            _stop_job(root, str(lease["owner"]))
            shutil.rmtree(root / "jobs" / str(lease["owner"]), ignore_errors=True)
        _write(root / "lease.json", json.dumps({"owner": job, "beat": time.time()}))
        return {"held": True, "owner": job}


def _git(src: pathlib.Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(src), *args], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise Refused(f"`git {' '.join(args)}` failed on the Sprite: {done.stderr.strip()}")
    return done.stdout.strip()


def _checkout(root: pathlib.Path, job: str, url: str, sha: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Refused(f"`{sha}` is not a commit id")
    held, owner = _beat(root, job)
    if not held:
        raise Refused(f"gate job {owner} holds the Sprite, not this job")
    src = root / "src"
    if not (src / ".git").exists():
        src.mkdir(parents=True, exist_ok=True)
        _git(src, "init", "-q")
    _git(src, "fetch", "-q", "--no-tags", "--depth", "1", url, sha)
    _git(src, "checkout", "-q", "--force", "--detach", "FETCH_HEAD")
    _git(src, "clean", "-ffdxq")
    head = _git(src, "rev-parse", "HEAD")
    if head != sha:
        raise Refused(f"the Sprite checked out {head}, not {sha}")
    return {"head": head}


def _start(jobdir: pathlib.Path, number: str) -> dict[str, Any]:
    record = jobdir / "steps" / f"{number}.pid"
    if not record.exists():
        child = subprocess.Popen(
            [sys.executable, __file__, "agent", "supervise", number],
            start_new_session=True, close_fds=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        _write(record, str(child.pid))
    return {"started": True}


def _read_json(path: pathlib.Path, empty: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return empty


def _settle_files(jobdir: pathlib.Path, base: pathlib.Path) -> str | None:
    """Fold a finished step's `GITHUB_ENV` and `GITHUB_PATH` into the job. An error, or None."""
    env: dict[str, str] = _read_json(jobdir / "env.json", {})
    lines = (base.with_suffix(".envfile").read_text() if base.with_suffix(".envfile").exists() else "")
    for line in lines.splitlines():
        if not line.strip():
            continue
        name, equals, value = line.partition("=")
        if not equals or "<<" in name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            return (f"the step wrote `{line}` to GITHUB_ENV; on the Sprite a variable is one "
                    "`NAME=value` line, and the multi-line form is not read")
        env[name] = value
    _write(jobdir / "env.json", json.dumps(env))
    path: list[str] = _read_json(jobdir / "path.json", [])
    added = (base.with_suffix(".pathfile").read_text() if base.with_suffix(".pathfile").exists() else "")
    for entry in added.splitlines():
        if entry.strip():
            path.insert(0, entry.strip())
    _write(jobdir / "path.json", json.dumps(path))
    return None


def _supervise(root: pathlib.Path, jobdir: pathlib.Path, number: str) -> None:
    base = jobdir / "steps" / number
    src = root / "src"
    env = dict(os.environ)
    env.update(_read_json(jobdir / "env.json", {}))
    env.update(_read_json(base.with_suffix(".env"), {}))
    env.update({
        "GITHUB_OUTPUT": str(base.with_suffix(".output")),
        "GITHUB_STEP_SUMMARY": str(base.with_suffix(".summary")),
        "GITHUB_ENV": str(base.with_suffix(".envfile")),
        "GITHUB_PATH": str(base.with_suffix(".pathfile")),
        "GITHUB_WORKSPACE": str(src),
        "RUNNER_TOOL_CACHE": str(root / "cache"),
    })
    env["PATH"] = os.pathsep.join([*_read_json(jobdir / "path.json", []), env.get("PATH", "")])
    for name in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY", "GITHUB_ENV", "GITHUB_PATH"):
        pathlib.Path(env[name]).touch()
    (root / "cache").mkdir(exist_ok=True)
    with open(base.with_suffix(".log"), "ab") as log:
        try:
            status = subprocess.call(
                ["bash", "-e", str(base.with_suffix(".sh"))], cwd=src, env=env,
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            )
        except OSError as error:
            log.write(f"ci_sprite.py: the step could not start on the Sprite: {error}\n".encode())
            status = 127
        refused = _settle_files(jobdir, base)
        if refused is not None:
            log.write(f"ci_sprite.py: {refused}\n".encode())
            status = status or 1
    _write(base.with_suffix(".status"), str(status if status >= 0 else 128 - status))


def _whole(data: bytes) -> bytes:
    """`data` without a UTF-8 character cut short at its end."""
    for back in range(1, min(4, len(data)) + 1):
        byte = data[-back]
        if byte & 0xC0 == 0x80:
            continue
        need = 2 if byte & 0xE0 == 0xC0 else 3 if byte & 0xF0 == 0xE0 else 4 if byte & 0xF8 == 0xF0 else 1
        return data[:-back] if need > back else data
    return data


def _keep_awake() -> bool | None:
    """Hold the Sprite awake a little longer. None where there is no Sprite to hold."""
    tool = shutil.which("sprite-env")
    if tool is None:
        return None
    done = subprocess.run([tool, "keep-awake", "--for", KEEP_AWAKE], capture_output=True, check=False)
    return done.returncode == 0


def _poll(root: pathlib.Path, job: str, jobdir: pathlib.Path, number: str, offset: int) -> dict[str, Any]:
    held, owner = _beat(root, job)
    base = jobdir / "steps" / number
    status: int | None = None
    with contextlib.suppress(OSError, ValueError):
        status = int(base.with_suffix(".status").read_text())
    data, size = b"", 0
    with contextlib.suppress(OSError):
        with open(base.with_suffix(".log"), "rb") as log:
            size = log.seek(0, os.SEEK_END)
            log.seek(offset)
            data = log.read(LOG_CHUNK)
    if status is None or offset + len(data) < size:
        data = _whole(data)
    offset += len(data)
    gone = False
    if status is None:
        with contextlib.suppress(OSError, ValueError):
            gone = not _alive(int(base.with_suffix(".pid").read_text()))
        if gone and base.with_suffix(".status").exists():
            gone = False
    more = offset < size
    answer: dict[str, Any] = {
        "held": held, "owner": owner, "status": status, "gone": gone, "more": more,
        "log": data.decode("utf-8", "replace"), "offset": offset, "awake": _keep_awake(),
        "output": "", "summary": "",
    }
    if status is not None and not more:
        for key in ("output", "summary"):
            with contextlib.suppress(OSError):
                answer[key] = base.with_suffix(f".{key}").read_text()
    return answer


def _release(root: pathlib.Path, job: str) -> dict[str, Any]:
    with _locked(root):
        _stop_job(root, job)
        lease = _lease(root)
        if lease is not None and lease["owner"] == job:
            (root / "lease.json").unlink(missing_ok=True)
    shutil.rmtree(root / "jobs" / job, ignore_errors=True)
    return {"released": True}


def agent(argv: list[str]) -> int:
    root, job = _here()
    jobdir = root / "jobs" / job
    verb, args = (argv[0] if argv else ""), argv[1:]
    try:
        if verb == "acquire" and not args:
            answer = _acquire(root, job)
        elif verb == "checkout" and len(args) == 2:
            answer = _checkout(root, job, args[0], args[1])
        elif verb == "start" and len(args) == 1:
            answer = _start(jobdir, args[0])
        elif verb == "supervise" and len(args) == 1:
            _supervise(root, jobdir, args[0])
            return 0
        elif verb == "poll" and len(args) == 2:
            answer = _poll(root, job, jobdir, args[0], int(args[1]))
        elif verb == "release" and not args:
            answer = _release(root, job)
        else:
            print(f"ci_sprite.py: unknown agent verb: {argv}", file=sys.stderr)
            return 2
    except Refused as refused:
        print(f"ci_sprite.py: {refused}", file=sys.stderr)
        return 1
    print(json.dumps(answer))
    return 0


def main(argv: list[str]) -> int:
    try:
        if argv == ["enter"]:
            return enter()
        if len(argv) == 2 and argv[0] == "step":
            return step(argv[1])
        if argv == ["leave"]:
            return leave()
        if argv[:1] == ["agent"]:
            return agent(argv[1:])
    except Lost as lost:
        _fail(f"the Sprite could not be used, so this is no verdict on the change: {lost}")
    except Refused as refused:
        _fail(f"the Sprite refused: {refused}")
    print("usage: ci_sprite.py enter | step SCRIPT | leave | agent VERB ...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
