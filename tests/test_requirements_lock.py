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
            marker holds. Lock lines: a requirement, a comment, a hash
            continuation, and each shape `read_lock` refuses. Workflows:
            every non-comment line of every file under .github/workflows.
registry:   `pyproject.toml`, read with `tomllib`; requirements.txt, read
            with `tools.lock_drift.read_lock`; the workflow files, by glob.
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
            interpreter holds nothing the lock does not name; that
            Dependabot rewrites the hashes when it proposes a version; that
            the lock installs on a platform this suite does not run on
            (tools/lock-requirements.sh refuses a lock its platforms
            resolve differently, and no test here runs it).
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
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

from tools import lock_drift as ld

REPO = Path(__file__).resolve().parent.parent
LOCK = REPO / "requirements.txt"
WORKFLOWS = sorted((REPO / ".github/workflows").glob("*.yml"))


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
    lines = [line for line in text.splitlines() if re.match(r"[A-Za-z0-9]", line)]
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
        ("-r other.txt\n", "is no requirement"),
        ("-e .\n", "is no requirement"),
        ("", "names no distribution"),
        ("# only a comment\n", "names no distribution"),
    ],
    ids=["floor", "bare", "two-clauses", "extra", "url", "include", "editable", "empty", "comment-only"],
)
def test_read_lock_refuses_a_line_that_locks_no_exact_version(text: str, said: str) -> None:
    with pytest.raises(ld.UnreadableLock, match=re.escape(said)):
        ld.read_lock(text)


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


@pytest.mark.parametrize(
    "args", [(), ("--lock-only",), ("PYTHON", "extra"), ("--upgrade", "PYTHON"), ("PYTHON", "--lock-only")],
    ids=["none", "flag-alone", "two", "unknown-flag", "flag-last"],
)
def test_install_locked_refuses_any_other_form_and_installs_nothing(tmp_path: Path, args: tuple[str, ...]) -> None:
    done, calls = _install(tmp_path, *args)
    assert (done.returncode, calls) == (2, []) and "usage:" in done.stderr


# --- the workflows ------------------------------------------------------------


def _workflow_lines() -> list[tuple[str, str]]:
    return [
        (f"{path.name}:{number}", line.strip())
        for path in WORKFLOWS
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        if line.strip() and not line.strip().startswith("#")
    ]


def test_the_workflows_install_only_through_the_locked_install() -> None:
    """Red under: a `run: python -m pip install ...` step added to a workflow."""
    lines = _workflow_lines()
    assert [where for where, line in lines if re.search(r"\bpip3?\b.*\binstall\b", line)] == []
    assert sum("tools/install-locked.sh" in line for _, line in lines) >= 1


def test_every_action_is_named_by_a_commit() -> None:
    """Red under: a `uses:` naming a tag or a branch (`actions/checkout@v7`)."""
    uses = [(where, line) for where, line in _workflow_lines() if re.match(r"(- )?uses:", line)]
    assert uses
    by_tag = [where for where, line in uses if not re.search(r"@[0-9a-f]{40}( |$)", line)]
    assert by_tag == []
