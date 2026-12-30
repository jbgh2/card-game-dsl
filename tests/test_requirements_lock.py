"""The merge gate installs one locked set of distributions, and a local check runs under no other.

Completeness ledger (decisions.md "Closed-domain completeness")
-----------------------------------------------------------------
property:   requirements.txt locks an exact version for every requirement
            `pyproject.toml` declares; the workflows install through
            tools/install-locked.sh and name every action by commit;
            tools/install-locked.sh installs the lock under
            `--require-hashes` and the checkout with no resolution;
            tools/lock_drift.py names every locked distribution an
            interpreter does not hold at the locked version, and
            tools/verify.sh runs no check when it names one; the
            interpreter running this suite holds the lock.
domain:     declared requirements: every entry of `[project].dependencies`,
            of every `[project.optional-dependencies]` extra and of
            `[build-system].requires`. Drift verdicts: one locked entry
            crossed with what the interpreter holds (the same version, the
            same version spelled another way, another version, a version
            that does not parse, nothing) and with whether the entry's
            marker holds. Lock lines: a requirement at any indentation, a
            comment, a hash continuation, and each shape `read_lock`
            refuses. Workflows: every step of every job of every `.yml` and
            `.yaml` file under .github/workflows, read as YAML: each `uses:`
            and each `run:`. The lock script's inputs: the cooldown and the
            build backend, each read from a file where another table or
            entry holds the same key.
registry:   `pyproject.toml`, read with `tomllib`; requirements.txt, read
            with `tools.lock_drift.read_lock`; the workflow files, by glob
            and `yaml.safe_load`; the installers a `run:` may not name,
            `_FETCHERS`.
held by:    pip is the Owner Guard of the hashes: under `--require-hashes`
            it refuses a distribution the lock does not name and a file
            whose hash the lock does not hold, and tools/install-locked.sh
            is the one install the workflows run. The rest is Born-Green
            Pins, each naming its mutation. A higher rung exists for the
            actions and is the operator's to take: the repository setting
            that refuses a workflow naming an action by tag.
does not prove:  that a locked file is benign, only that it is the file
            locked; that the lock is the newest resolution of
            `pyproject.toml`, only that it satisfies it; that an
            interpreter holds nothing the lock does not name (pip itself,
            which every lane's interpreter ships at its own version, is
            one); that a workflow fetches nothing: `_FETCHERS` is a designed
            list of the installers a step would plausibly name, and a
            command outside it is unseen; that Dependabot rewrites the
            hashes when it proposes a version; that the lock installs on a
            platform this suite does not run on (tools/lock-requirements.sh
            refuses a lock its platforms resolve differently, and no test
            here resolves one: that needs the network).
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

from tools import lock_drift as ld

REPO = Path(__file__).resolve().parent.parent
LOCK = REPO / "requirements.txt"
WORKFLOWS = sorted(p for p in (REPO / ".github/workflows").iterdir() if p.suffix in (".yml", ".yaml"))


def _declared() -> tuple[tuple[str, str], ...]:
    """Every requirement `pyproject.toml` declares, with the table that declares it."""
    spec = tomllib.loads((REPO / "pyproject.toml").read_text())
    tables: dict[str, list[str]] = {
        "[project].dependencies": spec["project"]["dependencies"],
        "[build-system].requires": spec["build-system"]["requires"],
    }
    for extra, requirements in spec["project"]["optional-dependencies"].items():
        tables[f"the `{extra}` extra"] = requirements
    return tuple((table, requirement) for table, requirements in tables.items() for requirement in requirements)


def _unlocked(declared: str, locked: tuple[ld.Locked, ...]) -> str | None:
    """Why the lock does not satisfy one declared requirement; None when it does."""
    requirement = Requirement(declared)
    versions = [e.version for e in locked if canonicalize_name(e.name) == canonicalize_name(requirement.name)]
    if not versions:
        return f"`{declared}` is locked at no version: run tools/lock-requirements.sh"
    outside = [str(v) for v in versions if not requirement.specifier.contains(v, prereleases=True)]
    if outside:
        return f"`{declared}` is locked at {', '.join(outside)}: run tools/lock-requirements.sh"
    return None


def _entry(version: str, applies: bool = True) -> tuple[ld.Locked, ...]:
    return (ld.Locked("zz-probe", Version(version), applies),)


# --- the lock against pyproject.toml ------------------------------------------


def test_pyproject_declares_requirements_in_every_table() -> None:
    tables = {table for table, _ in _declared()}
    assert {"[project].dependencies", "[build-system].requires", "the `dev` extra", "the `openspiel` extra"} <= tables


@pytest.mark.parametrize(("table", "declared"), _declared(), ids=[f"{t}:{r}" for t, r in _declared()])
def test_the_lock_satisfies_every_declared_requirement(table: str, declared: str) -> None:
    """Red under: a requirement added to `pyproject.toml` with no run of tools/lock-requirements.sh."""
    assert _unlocked(declared, ld.read_lock(LOCK.read_text())) is None, table


@pytest.mark.parametrize(
    ("declared", "said"),
    [("zz-probe>=1", "locked at no version"), ("packaging<1", "is locked at")],
    ids=["unnamed", "outside-the-range"],
)
def test_a_requirement_the_lock_does_not_satisfy_is_named(declared: str, said: str) -> None:
    why = _unlocked(declared, ld.read_lock(LOCK.read_text()))
    assert why is not None and said in why


def test_the_lock_reads_as_one_entry_per_locked_line() -> None:
    text = LOCK.read_text()
    lines = [line for line in text.splitlines() if "==" in line and not line.lstrip().startswith(("#", "--hash"))]
    locked = ld.read_lock(text)
    assert len(locked) == len(lines) > 0
    assert len({canonicalize_name(e.name) for e in locked}) == len(locked)


def test_this_interpreter_holds_the_lock() -> None:
    """The suite's own environment is the locked one, on the gate and on a desk.

    Red under: the gate's venv step installing anything but the lock, or a
    venv stamp that survives a change to requirements.txt.
    """
    assert ld.drift(ld.read_lock(LOCK.read_text()), ld.installed_version) == ()


# --- tools/lock_drift.py: the verdicts ----------------------------------------


@pytest.mark.parametrize(
    ("applies", "held", "expected"),
    [
        (True, "1.2.0", ()),
        (True, "1.2", ()),
        (True, "1.02.0", ()),
        (True, "1.3.0", ("zz-probe is 1.3.0; the lock gives 1.2.0",)),
        (True, "1.2.0.post1", ("zz-probe is 1.2.0.post1; the lock gives 1.2.0",)),
        (True, "not a version", ("zz-probe is not a version; the lock gives 1.2.0",)),
        (True, None, ("zz-probe is not installed; the lock gives 1.2.0",)),
        (False, "1.3.0", ()),
        (False, None, ()),
    ],
    ids=["same", "same-shorter", "same-padded", "other", "post-release", "unparsable", "absent", "marker-off-other", "marker-off-absent"],
)
def test_drift_names_exactly_the_locked_distributions_not_held(
    applies: bool, held: str | None, expected: tuple[str, ...]
) -> None:
    """Red under: `drift` comparing the two versions as strings, or skipping the marker test."""
    assert ld.drift(_entry("1.2.0", applies), lambda name: held) == expected


def test_drift_asks_for_each_distribution_by_its_locked_name() -> None:
    locked = ld.read_lock("first==1.0 \\\n    --hash=sha256:00\nsecond==2.0\n")
    held = {"first": "1.0", "second": "2.1"}
    assert ld.drift(locked, held.get) == ("second is 2.1; the lock gives 2.0",)


@pytest.mark.parametrize("indent", ["    ", "\t", " "], ids=["spaces", "tab", "one-space"])
def test_an_indented_requirement_is_read_as_pip_reads_it(indent: str) -> None:
    """Red under: `read_lock` skipping a line for its leading white space."""
    locked = ld.read_lock(f"one==1.0\n{indent}zz-probe==1.0\n")
    assert [e.name for e in locked] == ["one", "zz-probe"]
    assert ld.drift(locked, {"one": "1.0"}.get) == ("zz-probe is not installed; the lock gives 1.0",)


def test_read_lock_joins_continuations_and_drops_inline_comments() -> None:
    text = "one==1.0 \\\n  --hash=sha256:aa\\\n  --hash=sha256:bb  # the second file\ntwo==2.0  # via one\n"
    assert [(e.name, str(e.version)) for e in ld.read_lock(text)] == [("one", "1.0"), ("two", "2.0")]


def test_read_lock_skips_comments_and_hashes_and_reads_markers() -> None:
    text = (
        "# written by a tool\n"
        "one==1.0 \\\n"
        "    --hash=sha256:aa \\\n"
        "    --hash=sha256:bb\n"
        "    # via two\n"
        "two==2.0 ; python_version < '3'\n"
        "three==3.0 ; python_version >= '3'\n"
    )
    assert [(e.name, str(e.version), e.applies) for e in ld.read_lock(text)] == [
        ("one", "1.0", True), ("two", "2.0", False), ("three", "3.0", True),
    ]


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("one>=1.0\n", "does not lock one exact version"),
        ("one\n", "does not lock one exact version"),
        ("one==1.0,!=1.1\n", "does not lock one exact version"),
        ("one[extra]==1.0\n", "does not lock one exact version"),
        ("one @ https://example.invalid/one.whl\n", "does not lock one exact version"),
        ("one==1.*\n", "does not lock one exact version"),
        ("one===1.0\n", "does not lock one exact version"),
        ("-r other.txt\n", "is no requirement"),
        ("-e .\n", "is no requirement"),
        ("one==1.0\n    --hash=sha256:aa\n", "is no requirement"),
        ("one==1.0 two==2.0\n", "is no requirement"),
        ("", "names no distribution"),
        ("# only a comment\n", "names no distribution"),
    ],
    ids=[
        "floor", "bare", "two-clauses", "extra", "url", "wildcard", "arbitrary-equality", "include", "editable",
        "hash-on-its-own-line", "two-on-a-line", "empty", "comment-only",
    ],
)
def test_read_lock_refuses_a_line_that_locks_no_exact_version(text: str, said: str) -> None:
    with pytest.raises(ld.UnreadableLock, match=re.escape(said)):
        ld.read_lock(text)


@pytest.mark.parametrize("shape", ["absent", "directory", "not-utf-8", "wildcard"])
def test_a_lock_that_cannot_be_read_is_refused_in_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], shape: str
) -> None:
    """Red under: `main` catching only a missing file, so any other unreadable lock ends in a traceback."""
    lock = tmp_path / "requirements.txt"
    if shape == "directory":
        lock.mkdir()
    elif shape == "not-utf-8":
        lock.write_bytes(b"one==1.0\n\xff\xfe\n")
    elif shape == "wildcard":
        lock.write_text("one==1.*\n")
    assert ld.main([str(lock)]) == 1
    said = capsys.readouterr().err
    assert ("no lock at" if shape == "absent" else "cannot be read as the gate's lock") in said


# --- tools/verify.sh: no check runs on an interpreter that is not the gate's ----


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """A repository holding the three files a refusal involves, and an interpreter for it to find."""
    root = tmp_path / "checkout"
    (root / "tools").mkdir(parents=True)
    for name in ("verify.sh", "lock_drift.py"):
        shutil.copy(REPO / "tools" / name, root / "tools" / name)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    python = tmp_path / "ve/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/usr/bin/env bash\nexec {shlex.quote(sys.executable)} "$@"\n')
    python.chmod(0o755)
    return root


def _verify(checkout: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, VIRTUAL_ENV=str(checkout.parent / "ve"))
    return subprocess.run(
        ["bash", str(checkout / "tools/verify.sh"), *args], cwd=checkout, env=env, capture_output=True, text=True,
    )


def test_verify_runs_the_check_on_an_interpreter_that_holds_the_lock(checkout: Path) -> None:
    held = ld.installed_version("packaging")
    (checkout / "requirements.txt").write_text(f"packaging=={held}\n")
    done = _verify(checkout, "import", "os")
    assert (done.returncode, done.stdout.strip()) == (0, "import os: ok"), done.stderr


@pytest.mark.parametrize("tool", [("mypy", "--version"), ("pytest", "--version"), ("import", "os")], ids=lambda t: t[0])
def test_verify_runs_nothing_on_an_interpreter_that_differs_from_the_lock(
    checkout: Path, tool: tuple[str, ...]
) -> None:
    """Red under: the `exit 2` after tools/lock_drift.py removed from tools/verify.sh."""
    (checkout / "requirements.txt").write_text("packaging==0.0.1\nzz-probe==1.0\n")
    done = _verify(checkout, *tool)
    assert (done.returncode, done.stdout) == (2, "")
    for said in (
        "packaging is", "the lock gives 0.0.1", "zz-probe is not installed",
        "tools/install-locked.sh --lock-only", f"refused: {tool[0]} did not run",
    ):
        assert said in done.stderr


@pytest.mark.parametrize("tool", [("mypy", "--version"), ("pytest", "--version")], ids=lambda t: t[0])
def test_verify_checks_the_interpreter_under_the_environment_the_tool_runs_in(
    checkout: Path, tmp_path: Path, tool: tuple[str, ...]
) -> None:
    """Metadata on the caller's PYTHONPATH is not what the tool then imports.

    Red under: tools/verify.sh running tools/lock_drift.py under the caller's
    environment and the tool under another.
    """
    (checkout / "requirements.txt").write_text("packaging==0.0.1\n")
    metadata = tmp_path / "elsewhere/packaging-0.0.1.dist-info"
    metadata.mkdir(parents=True)
    (metadata / "METADATA").write_text("Metadata-Version: 2.1\nName: packaging\nVersion: 0.0.1\n")
    env = dict(os.environ, VIRTUAL_ENV=str(checkout.parent / "ve"), PYTHONPATH=str(metadata.parent))
    done = subprocess.run(
        ["bash", str(checkout / "tools/verify.sh"), *tool], cwd=checkout, env=env, capture_output=True, text=True,
    )
    assert (done.returncode, done.stdout) == (2, ""), done.stderr
    assert "the lock gives 0.0.1" in done.stderr


@pytest.mark.parametrize(
    ("lock", "said"),
    [(None, "no lock at"), ("packaging>=1\n", "cannot be read as the gate's lock")],
    ids=["absent", "unreadable"],
)
def test_verify_runs_nothing_without_a_lock_it_can_read(checkout: Path, lock: str | None, said: str) -> None:
    if lock is not None:
        (checkout / "requirements.txt").write_text(lock)
    done = _verify(checkout, "import", "os")
    assert (done.returncode, done.stdout) == (2, "") and said in done.stderr


# --- tools/install-locked.sh: the one install ---------------------------------


def _install(tmp_path: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run the script with an interpreter that records what it is asked, in a copy of its checkout."""
    root = tmp_path / "checkout"
    (root / "tools").mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / "tools/install-locked.sh", root / "tools/install-locked.sh")
    log = tmp_path / "calls"
    python = tmp_path / "python"
    python.write_text(f'#!/usr/bin/env bash\necho "$PWD|$*" >> {shlex.quote(str(log))}\n')
    python.chmod(0o755)
    done = subprocess.run(
        ["bash", str(root / "tools/install-locked.sh"), *(a.replace("PYTHON", str(python)) for a in args)],
        cwd=tmp_path, capture_output=True, text=True,
    )
    calls = log.read_text().splitlines() if log.exists() else []
    return done, [c.replace(f"{root.resolve()}|", "") for c in calls]


def test_install_locked_installs_the_lock_by_hash_then_the_checkout(tmp_path: Path) -> None:
    """Red under: `--require-hashes` or `--no-deps` dropped from tools/install-locked.sh."""
    done, calls = _install(tmp_path, "PYTHON")
    assert done.returncode == 0, done.stderr
    assert calls == [
        "-m pip install --quiet --require-hashes -r requirements.txt",
        "-m pip install --quiet --no-deps --no-build-isolation -e .",
    ]


def test_install_locked_can_leave_the_checkout_install_alone(tmp_path: Path) -> None:
    done, calls = _install(tmp_path, "--lock-only", "PYTHON")
    assert done.returncode == 0, done.stderr
    assert calls == ["-m pip install --quiet --require-hashes -r requirements.txt"]


def test_install_locked_takes_a_relative_interpreter_from_where_it_was_called(tmp_path: Path) -> None:
    """Red under: tools/install-locked.sh changing directory before it resolves PYTHON."""
    root = tmp_path / "checkout"
    (root / "tools").mkdir(parents=True)
    shutil.copy(REPO / "tools/install-locked.sh", root / "tools/install-locked.sh")
    for where in (root, tmp_path / "caller"):
        python = where / "bin/python"
        python.parent.mkdir(parents=True)
        python.write_text(f'#!/usr/bin/env bash\necho "$*" >> {shlex.quote(str(where / "calls"))}\n')
        python.chmod(0o755)
    done = subprocess.run(
        ["bash", str(root / "tools/install-locked.sh"), "--lock-only", "bin/python"],
        cwd=tmp_path / "caller", capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "caller/calls").exists() and not (root / "calls").exists()


@pytest.mark.parametrize(
    "args", [(), ("--lock-only",), ("PYTHON", "extra"), ("--upgrade", "PYTHON"), ("PYTHON", "--lock-only")],
    ids=["none", "flag-alone", "two", "unknown-flag", "flag-last"],
)
def test_install_locked_refuses_any_other_form_and_installs_nothing(tmp_path: Path, args: tuple[str, ...]) -> None:
    done, calls = _install(tmp_path, *args)
    assert (done.returncode, calls) == (2, []) and "usage:" in done.stderr


# --- tools/lock-requirements.sh: what it reads ---------------------------------


def _inputs(tmp_path: Path, dependabot: str, pyproject: str, *args: str) -> subprocess.CompletedProcess[str]:
    root = tmp_path / "checkout"
    (root / "tools").mkdir(parents=True)
    (root / ".github").mkdir()
    shutil.copy(REPO / "tools/lock-requirements.sh", root / "tools/lock-requirements.sh")
    (root / ".github/dependabot.yml").write_text(dependabot)
    (root / "pyproject.toml").write_text(pyproject)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return subprocess.run(
        ["bash", str(root / "tools/lock-requirements.sh"), *(args or ("--inputs",))],
        cwd=root, capture_output=True, text=True,
    )


_PIP = "  - package-ecosystem: pip\n    cooldown:\n      default-days: 7\n      semver-major-days: 30\n"
_ACTIONS = "  - package-ecosystem: github-actions\n    cooldown:\n      default-days: 3\n"
_BUILD = '[build-system]\nrequires = ["setuptools>=68"]\n'


def test_the_lock_script_reads_the_repo_s_own_inputs() -> None:
    done = subprocess.run(
        ["bash", str(REPO / "tools/lock-requirements.sh"), "--inputs"], cwd=REPO, capture_output=True, text=True,
    )
    spec = tomllib.loads((REPO / "pyproject.toml").read_text())
    pip = next(
        u for u in yaml.safe_load((REPO / ".github/dependabot.yml").read_text())["updates"]
        if u["package-ecosystem"] == "pip"
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        f"cooldown: {pip['cooldown']['default-days']} days", *(f"build: {r}" for r in spec["build-system"]["requires"]),
    ]


@pytest.mark.parametrize(
    ("dependabot", "pyproject", "printed"),
    [
        (f"updates:\n{_ACTIONS}{_PIP}", _BUILD, ["cooldown: 7 days", "build: setuptools>=68"]),
        (f"updates:\n{_PIP}{_ACTIONS}", _BUILD, ["cooldown: 7 days", "build: setuptools>=68"]),
        (
            f"updates:\n{_PIP}", f'[project]\nrequires-python = ">=3.11"\n{_BUILD}[tool.zz]\nrequires = ["zz-probe==1"]\n',
            ["cooldown: 7 days", "build: setuptools>=68"],
        ),
        (f"updates:\n{_PIP}", '[build-system]\nrequires = ["setuptools>=68", "wheel"]\n', ["cooldown: 7 days", "build: setuptools>=68", "build: wheel"]),
    ],
    ids=["pip-last", "pip-first", "another-table-requires", "two-build-requirements"],
)
def test_the_lock_script_reads_each_input_from_its_own_entry(
    tmp_path: Path, dependabot: str, pyproject: str, printed: list[str]
) -> None:
    done = _inputs(tmp_path, dependabot, pyproject)
    assert (done.returncode, done.stdout.splitlines()) == (0, printed), done.stderr


@pytest.mark.parametrize(
    ("dependabot", "pyproject", "said"),
    [
        (f"updates:\n  - package-ecosystem: pip\n{_ACTIONS}", _BUILD, "gives its pip entry no one cooldown"),
        (f"updates:\n{_ACTIONS}", _BUILD, "gives its pip entry no one cooldown"),
        (f"updates:\n{_PIP}{_PIP.replace('7', '1')}", _BUILD, "gives its pip entry no one cooldown"),
        (f"updates:\n{_PIP}", '[tool.zz]\nrequires = ["zz-probe==1"]\n', "names no `requires` on one line"),
        (f"updates:\n{_PIP}", '[build-system]\nrequires = [\n  "setuptools>=68",\n]\n', "names no `requires` on one line"),
    ],
    ids=["pip-without-a-cooldown", "no-pip-entry", "two-pip-entries", "requires-in-another-table", "requires-over-lines"],
)
def test_the_lock_script_refuses_an_input_it_cannot_read(
    tmp_path: Path, dependabot: str, pyproject: str, said: str
) -> None:
    """Red under: the cooldown read from the first `default-days` after the pip line, whatever entry holds it."""
    done = _inputs(tmp_path, dependabot, pyproject)
    assert (done.returncode, done.stdout) == (1, "") and said in done.stderr


@pytest.mark.parametrize(
    "args", [("--upgrade", "mypy"), ("", "--upgrade"), ("--inputs", "--upgrade"), ("--nope",)],
    ids=["upgrade-one", "empty-then-upgrade", "two-flags", "unknown"],
)
def test_the_lock_script_refuses_any_argument_it_does_not_act_on(tmp_path: Path, args: tuple[str, ...]) -> None:
    done = _inputs(tmp_path, f"updates:\n{_PIP}", _BUILD, *args)
    assert (done.returncode, done.stdout) == (2, "") and "usage:" in done.stderr


# --- the workflows ------------------------------------------------------------

# The installers and fetchers a workflow step would plausibly name. A designed
# list: see the ledger's `does not prove:`.
_FETCHERS = (
    "pip", "pip3", "pipx", "pip-sync", "uv", "uvx", "poetry", "pdm", "conda", "mamba", "easy_install",
    "npm", "npx", "yarn", "pnpm", "brew", "apt", "apt-get", "curl", "wget",
)


def _steps(workflow: str) -> list[tuple[str, dict[str, object]]]:
    """Every step of every job, and every job that calls a reusable workflow, as (where, mapping)."""
    found: list[tuple[str, dict[str, object]]] = []
    for name, job in yaml.safe_load(workflow)["jobs"].items():
        if "uses" in job:
            found.append((name, {"uses": job["uses"]}))
        found += [(f"{name}[{number}]", step) for number, step in enumerate(job.get("steps", ()))]
    return found


def _fetches(steps: list[tuple[str, dict[str, object]]]) -> list[str]:
    """Where a `run:` names an installer or a fetcher."""
    named = re.compile(r"(?<![\w./-])(" + "|".join(re.escape(f) for f in _FETCHERS) + r")(?![\w.-])")
    return [
        where for where, step in steps
        if isinstance(step.get("run"), str) and named.search(str(step["run"]).replace("\\\n", " "))
    ]


def _by_tag(steps: list[tuple[str, dict[str, object]]]) -> list[str]:
    """Where a `uses:` names anything but a path in this repository or a 40-digit commit."""
    return [
        where for where, step in steps
        if "uses" in step and not re.fullmatch(r"\./.*|[^@\s]+@[0-9a-f]{40}", str(step["uses"]))
    ]


def _all_steps() -> list[tuple[str, dict[str, object]]]:
    return [(f"{path.name}:{where}", step) for path in WORKFLOWS for where, step in _steps(path.read_text())]


def test_the_workflows_fetch_only_through_the_locked_install() -> None:
    """Red under: a `run: python -m pip install ...` step added to a workflow."""
    assert WORKFLOWS and _fetches(_all_steps()) == []


def test_every_job_that_runs_a_check_installs_the_lock() -> None:
    """Red under: the `Install` step of the canary job removed from ci.yml."""
    checked = 0
    for path in WORKFLOWS:
        for name, job in yaml.safe_load(path.read_text())["jobs"].items():
            runs = [str(step.get("run", "")) for step in job.get("steps", ())]
            if any(re.match(r"(mypy|pytest)\b", run) for run in runs):
                checked += 1
                assert any("tools/install-locked.sh" in run for run in runs), f"{path.name}:{name}"
    assert checked >= 2


def test_every_action_is_named_by_a_commit() -> None:
    """Red under: a `uses:` naming a tag or a branch (`actions/checkout@v7`)."""
    steps = _all_steps()
    assert any("uses" in step for _, step in steps)
    assert _by_tag(steps) == []


_PROBE = """
jobs:
  one:
    steps:
      - uses: actions/checkout@v4 # was @3d3c42e5aac5ba805825da76410c181273ba90b1
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: docker://alpine:3
      - uses: ./.github/actions/local
      - run: python -m pip install -e .
      - run: |
          python -m pip \\
            install anything
      - run: uv pip sync requirements.txt
      - run: pipx install zz-probe
      - run: tools/install-locked.sh python
      - run: echo "pipeline done" && tools/ci-reuse.sh lookup
  two:
    uses: owner/repo/.github/workflows/reusable.yml@main
"""


def test_the_workflow_readers_name_a_fetch_and_a_tag_and_pass_the_rest() -> None:
    steps = _steps(_PROBE)
    assert _by_tag(steps) == ["one[0]", "one[2]", "two"]
    assert _fetches(steps) == ["one[4]", "one[5]", "one[6]", "one[7]"]
