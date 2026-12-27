"""The gate's `check` job stands on a green its runner already recorded, and on nothing less.

`tools/ci-reuse.sh` lets a gate job on a runner that keeps its disk pass
without running the checks again when that runner has passed the same tree
under the same environment (docs/harness.md, "The physical layer";
ADR-0027). A wrong `reuse` has no error to show for itself: the job is green
and no check ran. So the verdict is a pure function of stated facts, the key
names everything the checks read, and this module crosses both.

Contract (decisions.md "Closed-domain completeness", write-time triage)
-----------------------------------------------------------------------
Assumes:      `ci-reuse.sh --decide` runs the same jq program `lookup` runs
              live; the live path only gathers the facts. The `check` job
              calls `lookup` once its environment is built and `record` as
              its last step.
Establishes:  one of two verdicts for every fact set, `reuse` or `run`, with
              the reason beside it; a key that moves when the tree, the
              interpreter, an installed distribution or the platform moves.
Now illegal:  a switch value the script does not name passing as `on`; a
              record the script cannot read standing for a green; a pass
              on a changed checkout recorded under HEAD's key; a check
              step of the workflow running under any verdict but `reuse`
              being skipped.

Completeness ledger
-------------------
property:   the verdict is `reuse` exactly when the switch is on, the runner
            keeps a store, the checkout is HEAD's tree, the job is a first
            attempt, and a record no older than the bound sits under the
            key; `run` otherwise; an unknown switch is refused.
domain:     the switch {unset, on, off, anything else} x the store {kept,
            none} x the checkout {clean, changed} x the attempt {first,
            re-run} x the record {none, fresh, at the bound, past it},
            crossed in full (`_CELLS`). The key's inputs are the four
            `_KEY_AXES`, each moved alone.
registry:   the fact axes are this module's own tuples; the key's inputs
            are the four lines `key()` hashes, named in `_KEY_AXES`.
held by:    a Pin (this grid). The verdict is one jq program with one
            caller; no type can hold a shell pipeline.
does not prove:  that the key names everything a check reads. A check that
            reads the clock, the network or a file outside the checkout can
            change its answer under one key, which is what the age bound
            and the re-run rule are for. Nor that `pip freeze` lists a
            distribution installed another way. Nor that GitHub runs the
            record step only behind a pass: the wiring tests read ci.yml's
            clauses as text, and a run shows the rest. The live tests stub
            `python` and `uname`, so they show the key reads them, not what
            the real ones print.
red under:  `test_the_verdict_over_every_fact_set` fails if any one of the
            five conditions is dropped from the program;
            `test_each_key_input_moves_the_key` fails if `key()` loses a
            line; `test_a_changed_checkout_is_never_reused` fails if
            `lookup` stops reading the checkout's state;
            `test_a_pass_on_a_changed_checkout_is_never_recorded_for_the_tree`
            fails if a changed checkout is handed HEAD's key;
            `test_a_record_that_cannot_be_read_runs_the_checks` fails if a
            malformed record reaches the decision as a record;
            `test_the_checks_run_unless_the_verdict_is_reuse` fails if a
            check step loses its condition or gains another.
"""

from __future__ import annotations

import itertools
import json
import os
import pathlib
import subprocess
import time
from typing import NamedTuple

import pytest

_REPO = pathlib.Path(__file__).resolve().parent.parent
_SCRIPT = _REPO / "tools" / "ci-reuse.sh"
_WORKFLOW = _REPO / ".github" / "workflows" / "ci.yml"

_NOW = 1_800_000_000
_DAY = 86_400
_MAX_AGE_DAYS = 7

_SWITCHES = ("", "on", "off", "maybe")
_STORES = (True, False)
_CLEAN = (True, False)
_ATTEMPTS = (1, 2)
_RECORD_AGES: tuple[float | None, ...] = (None, 0.5, float(_MAX_AGE_DAYS), _MAX_AGE_DAYS + 0.5)

_CELLS = list(itertools.product(_SWITCHES, _STORES, _CLEAN, _ATTEMPTS, _RECORD_AGES))


class _Verdict(NamedTuple):
    returncode: int
    verdict: str
    reason: str
    stderr: str


def _decide(switch: str, store: bool, clean: bool, attempt: int, age_days: float | None) -> _Verdict:
    record = None
    if age_days is not None:
        record = {"run": 4242, "url": "https://example.test/runs/4242", "at": _NOW - int(age_days * _DAY)}
    facts = {
        "switch": switch, "store": store, "clean": clean, "attempt": attempt,
        "record": record, "now": _NOW, "max_age_days": _MAX_AGE_DAYS,
    }
    done = subprocess.run(
        ["bash", str(_SCRIPT), "--decide"], input=json.dumps(facts), capture_output=True, text=True,
    )
    verdict, _, reason = done.stdout.strip().partition("\t")
    return _Verdict(done.returncode, verdict, reason, done.stderr)


def test_the_bound_in_the_script_is_the_one_this_grid_crosses() -> None:
    assert f"MAX_AGE_DAYS={_MAX_AGE_DAYS}\n" in _SCRIPT.read_text()


@pytest.mark.parametrize(
    ("switch", "store", "clean", "attempt", "age_days"),
    _CELLS,
    ids=[
        f"switch={s or 'unset'},store={st},clean={c},attempt={a},record={r}"
        for s, st, c, a, r in _CELLS
    ],
)
def test_the_verdict_over_every_fact_set(
    switch: str, store: bool, clean: bool, attempt: int, age_days: float | None,
) -> None:
    got = _decide(switch, store, clean, attempt, age_days)
    if switch == "maybe":
        assert got.returncode == 2
        assert "CI_REUSE must be on or off" in got.stderr
        assert got.verdict == ""
        return
    assert got.returncode == 0
    stands = (
        switch in ("", "on") and store and clean and attempt == 1
        and age_days is not None and age_days <= _MAX_AGE_DAYS
    )
    assert got.verdict == ("reuse" if stands else "run")
    assert got.reason


def test_a_reuse_names_the_run_that_passed() -> None:
    got = _decide("", True, True, 1, 0.5)
    assert "run 4242" in got.reason
    assert "https://example.test/runs/4242" in got.reason


@pytest.mark.parametrize(
    ("cell", "words"),
    [
        (("off", True, True, 1, 0.5), "CI_REUSE is off"),
        (("", False, True, 1, 0.5), "keeps no record"),
        (("", True, False, 1, 0.5), "changes the tree hash does not cover"),
        (("", True, True, 2, 0.5), "a re-run asks for a fresh verdict"),
        (("", True, True, 1, None), "has not passed this tree"),
        (("", True, True, 1, 7.5), "7 days old, past the 7"),
    ],
    ids=["off", "no-store", "changed-checkout", "re-run", "no-record", "old-record"],
)
def test_a_run_says_which_fact_decided_it(
    cell: tuple[str, bool, bool, int, float | None], words: str,
) -> None:
    got = _decide(*cell)
    assert got.verdict == "run"
    assert words in got.reason


# The live path, on a throwaway repository with `python` and `uname` stubbed
# so each of the key's inputs can be moved alone.

_KEY_AXES = ("tree", "interpreter", "distribution", "platform")

_STUB_PYTHON = """#!/bin/sh
case "$1" in
  -VV) echo "Python $STUB_VERSION" ;;
  -m) printf '%s\\n' "$STUB_FREEZE" | tr ' ' '\\n' ;;
  *) exit 64 ;;
esac
"""
_STUB_UNAME = '#!/bin/sh\necho "$STUB_PLATFORM"\n'


class _Gate:
    """One runner: a checkout, a store, and the environment the script reads."""

    def __init__(self, root: pathlib.Path) -> None:
        self.repo = root / "repo"
        self.store = root / "store"
        self.output = root / "output"
        stubs = root / "bin"
        self.repo.mkdir()
        stubs.mkdir()
        for name, text in (("python", _STUB_PYTHON), ("uname", _STUB_UNAME)):
            (stubs / name).write_text(text)
            (stubs / name).chmod(0o755)
        self.env = {
            "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
            "HOME": str(root),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "STUB_VERSION": "3.11.9 (main)",
            "STUB_FREEZE": "pytest==9.0.0 mypy==2.5.0",
            "STUB_PLATFORM": "Darwin 25.6.0 arm64",
            "CI_REUSE_STORE": str(self.store),
            "GITHUB_OUTPUT": str(self.output),
            "GITHUB_RUN_ID": "7001",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_REPOSITORY": "example/repo",
            "GITHUB_SHA": "0" * 40,
        }
        self.git("init", "-q")
        self.commit("first")

    def git(self, *args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
            cwd=self.repo, env=self.env, check=True, capture_output=True,
        )

    def commit(self, text: str) -> None:
        (self.repo / "file.txt").write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", text)

    def run(self, command: str, **env: str) -> subprocess.CompletedProcess[str]:
        self.output.write_text("")
        return subprocess.run(
            ["bash", str(_SCRIPT), command], cwd=self.repo, env={**self.env, **env},
            capture_output=True, text=True,
        )

    def lookup(self, **env: str) -> dict[str, str]:
        done = self.run("lookup", **env)
        assert done.returncode == 0, done.stderr
        outputs = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        outputs["said"] = done.stdout
        return outputs

    def record(self, key: str, **env: str) -> subprocess.CompletedProcess[str]:
        return self.run("record", CI_REUSE_KEY=key, **env)

    def key(self) -> str:
        done = self.run("key")
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def passed(self) -> str:
        """A first job on this tree: it runs the checks, they pass, the green is recorded."""
        first = self.lookup()
        assert first["verdict"] == "run"
        assert self.record(first["key"]).returncode == 0
        return first["key"]


@pytest.fixture
def gate(tmp_path: pathlib.Path) -> _Gate:
    return _Gate(tmp_path)


def test_a_passed_tree_is_reused_and_names_its_run(gate: _Gate) -> None:
    key = gate.passed()
    again = gate.lookup(GITHUB_RUN_ID="7002")
    assert again["verdict"] == "reuse"
    assert again["key"] == key
    assert "run 7001" in again["said"]
    assert "example/repo/actions/runs/7001" in again["said"]
    assert "::notice title=check::" in again["said"]


def _move(gate: _Gate, axis: str) -> dict[str, str]:
    if axis == "tree":
        gate.commit("second")
        return {}
    return {
        "interpreter": {"STUB_VERSION": "3.11.10 (main)"},
        "distribution": {"STUB_FREEZE": "pytest==9.0.0 mypy==2.5.1"},
        "platform": {"STUB_PLATFORM": "Linux 6.1.189 x86_64"},
    }[axis]


@pytest.mark.parametrize("axis", _KEY_AXES)
def test_each_key_input_moves_the_key(gate: _Gate, axis: str) -> None:
    before = gate.key()
    assert gate.key() == before
    gate.env.update(_move(gate, axis))
    assert gate.key() != before


@pytest.mark.parametrize("axis", _KEY_AXES)
def test_a_green_does_not_stand_once_a_key_input_moves(gate: _Gate, axis: str) -> None:
    gate.passed()
    gate.env.update(_move(gate, axis))
    assert gate.lookup()["verdict"] == "run"


def test_the_order_distributions_are_listed_in_does_not_move_the_key(gate: _Gate) -> None:
    before = gate.key()
    gate.env["STUB_FREEZE"] = "mypy==2.5.0 pytest==9.0.0"
    assert gate.key() == before


def test_the_same_tree_reached_by_another_commit_is_reused(gate: _Gate) -> None:
    """A merge commit whose tree is the branch head's is the case the rule exists for."""
    gate.passed()
    gate.git("commit", "-q", "--allow-empty", "-m", "the same tree again")
    assert gate.lookup()["verdict"] == "reuse"


@pytest.mark.parametrize("how", ["untracked", "modified"])
def test_a_changed_checkout_is_never_reused(gate: _Gate, how: str) -> None:
    gate.passed()
    target = gate.repo / ("new.txt" if how == "untracked" else "file.txt")
    target.write_text("not what HEAD holds")
    got = gate.lookup()
    assert got["verdict"] == "run"
    assert "changes the tree hash does not cover" in got["said"]


@pytest.mark.parametrize("how", ["untracked", "modified"])
def test_a_pass_on_a_changed_checkout_is_never_recorded_for_the_tree(gate: _Gate, how: str) -> None:
    """Red under: `lookup` handing the record step HEAD's key for a checkout that is not HEAD's tree."""
    target = gate.repo / ("new.txt" if how == "untracked" else "file.txt")
    before = target.read_text() if target.exists() else None
    target.write_text("not what HEAD holds")
    changed = gate.lookup()
    assert changed["verdict"] == "run"
    assert changed["key"] == ""
    assert gate.record(changed["key"]).returncode == 0
    if before is None:
        target.unlink()
    else:
        target.write_text(before)
    assert gate.lookup()["verdict"] == "run"


def test_a_re_run_runs_the_checks(gate: _Gate) -> None:
    gate.passed()
    assert gate.lookup(GITHUB_RUN_ATTEMPT="2")["verdict"] == "run"


def test_the_switch_off_runs_the_checks(gate: _Gate) -> None:
    gate.passed()
    assert gate.lookup(CI_REUSE="off")["verdict"] == "run"
    assert gate.lookup(CI_REUSE="on")["verdict"] == "reuse"


def test_an_unknown_switch_is_refused_by_name(gate: _Gate) -> None:
    done = gate.run("lookup", CI_REUSE="sometimes")
    assert done.returncode == 2
    assert "CI_REUSE must be on or off" in done.stderr
    assert gate.output.read_text() == ""


def test_a_runner_with_no_store_runs_the_checks_and_records_nothing(gate: _Gate) -> None:
    got = gate.lookup(CI_REUSE_STORE="")
    assert got["verdict"] == "run"
    assert "keeps no record" in got["said"]
    done = gate.record("anykey", CI_REUSE_STORE="")
    assert done.returncode == 0
    assert not gate.store.exists()


@pytest.mark.parametrize(
    "text",
    ["", "not json", '{"run": "7001", "url": "u", "at": 1}', '{"run": 7001, "url": "u"}', "[]"],
    ids=["empty", "not-json", "run-not-a-number", "no-time", "not-an-object"],
)
def test_a_record_that_cannot_be_read_runs_the_checks(gate: _Gate, text: str) -> None:
    key = gate.passed()
    (gate.store / f"{key}.json").write_text(text)
    got = gate.lookup()
    assert got["verdict"] == "run"
    assert "::warning title=ci-reuse::" in got["said"]


def test_a_record_past_the_bound_runs_the_checks(gate: _Gate) -> None:
    key = gate.passed()
    path = gate.store / f"{key}.json"
    record = json.loads(path.read_text())
    record["at"] = int(time.time()) - (_MAX_AGE_DAYS + 1) * _DAY
    path.write_text(json.dumps(record))
    got = gate.lookup()
    assert got["verdict"] == "run"
    assert "days old" in got["said"]


def test_recording_drops_the_records_past_the_bound(gate: _Gate) -> None:
    gate.passed()
    old = gate.store / "an-old-key.json"
    old.write_text("{}")
    long_ago = time.time() - (_MAX_AGE_DAYS + 3) * _DAY
    os.utime(old, (long_ago, long_ago))
    gate.commit("second")
    key = gate.passed()
    assert not old.exists()
    assert (gate.store / f"{key}.json").exists()


def test_no_key_at_the_record_step_records_nothing(gate: _Gate) -> None:
    done = gate.record("")
    assert done.returncode == 0
    assert "this green is not recorded" in done.stdout
    assert not gate.store.exists() or not list(gate.store.iterdir())


def test_a_key_that_cannot_be_computed_runs_the_checks(gate: _Gate, tmp_path: pathlib.Path) -> None:
    """Red under: a failed `pip freeze` hashing as an empty environment."""
    broken = tmp_path / "bin" / "python"
    broken.write_text("#!/bin/sh\nexit 1\n")
    got = gate.lookup()
    assert got["verdict"] == "run"
    assert got["key"] == ""
    assert "the key could not be computed" in got["said"]


# The workflow's wiring around the verdict. A parse cannot show GitHub
# evaluating it; it can show the clauses are the ones written.

_REUSE_IF = "steps.reuse.outputs.verdict != 'reuse'"
_CHECK_RUNS = ("mypy", "pytest -q -n", "pytest experiments/llm_eval/tests -q")


def _check_steps() -> list[dict[str, object]]:
    import yaml

    steps = yaml.safe_load(_WORKFLOW.read_text())["jobs"]["check"]["steps"]
    assert isinstance(steps, list)
    return steps


def _index(steps: list[dict[str, object]], run_prefix: str) -> int:
    hits = [i for i, s in enumerate(steps) if str(s.get("run", "")).strip().startswith(run_prefix)]
    assert len(hits) == 1, (run_prefix, hits)
    return hits[0]


def test_the_checks_run_unless_the_verdict_is_reuse() -> None:
    steps = _check_steps()
    conditioned = [i for i, s in enumerate(steps) if s.get("if") == _REUSE_IF]
    assert conditioned == [_index(steps, run) for run in _CHECK_RUNS]


def test_the_lookup_sits_between_the_environment_and_the_checks() -> None:
    steps = _check_steps()
    lookup = _index(steps, "tools/ci-reuse.sh lookup")
    assert steps[lookup]["id"] == "reuse"
    assert "if" not in steps[lookup]
    assert _index(steps, 'python -c "import pyspiel"') < lookup < _index(steps, "mypy")


def test_the_record_follows_every_check_and_only_a_run_that_passed() -> None:
    steps = _check_steps()
    record = _index(steps, "tools/ci-reuse.sh record")
    assert record > max(_index(steps, run) for run in _CHECK_RUNS)
    # Nothing follows it but the Sprite's release, which runs whatever happened.
    assert [str(s["run"]) for s in steps[record + 1:]] == ["python3 tools/ci_sprite.py leave"]
    assert steps[record]["if"] == "steps.reuse.outputs.verdict == 'run'"
    env = steps[record]["env"]
    assert isinstance(env, dict)
    assert env["CI_REUSE_KEY"] == "${{ steps.reuse.outputs.key }}"


def test_only_the_lanes_that_keep_a_disk_name_a_store() -> None:
    steps = _check_steps()
    naming = [s for s in steps if "CI_REUSE_STORE" in json.dumps(s)]
    assert len(naming) == 1
    assert naming[0]["if"] == "needs.route.outputs.lane == 'laptop' || needs.route.outputs.lane == 'sprite'"
    assert "$RUNNER_TOOL_CACHE/cardlang-gate-greens" in str(naming[0]["run"])
