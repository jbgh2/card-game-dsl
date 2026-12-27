"""The gate's `check` job goes to a free laptop, and otherwise where it finishes first.

`tools/ci-route.sh` picks the lane for the merge gate's `check` job: the
self-hosted pool (the operator's laptop), the Sprite, or a GitHub-hosted
runner (docs/harness.md, "The physical layer"; ADR-0022, ADR-0028). A wrong
pick has no error to show for itself. Sent to a sleeping laptop, a head
waits for a lid to open; sent to the Sprite past a free laptop, it spends
money for nothing; sent to a hosted runner past either, it takes the slow
lane. So the pick is a pure function of stated facts, and this module
crosses those facts.

Contract (decisions.md "Closed-domain completeness", write-time triage)
-----------------------------------------------------------------------
Assumes:      `ci-route.sh --decide` runs the same jq program the route job
              runs live, and `ci-route.sh --sprite` the same call to the
              Sprite; the live path only gathers the facts and sends the
              probe.
Establishes:  one of four answers for every fact set -- `laptop`, `sprite`,
              `hosted`, or `probe` (ask the laptop, then decide again) --
              with the reason beside it.
Now illegal:  a forced lane the script does not name passing as `auto`; a
              job status the script has not classified counting as nothing;
              a Sprite state the script does not name passing as absent.

Completeness ledger
-------------------
property:   the pick is `probe` exactly when nothing yet shows the laptop
            alive or silent; `laptop` when the laptop is known alive with
            no gate job of its own; and otherwise the lane, of those that
            can take the job, where the job finishes first, a tie going to
            the laptop and then the Sprite.
domain:     the forced lane {auto, laptop, sprite, hosted, anything else}
            x the probe {not sent, answered, silent} x the Sprite {absent,
            ready, anything else} x what each other run of the workflow
            contributes {nothing, a pool job running, a pool job waiting,
            a Sprite job running, a job on the hosted lane, an older run
            still routing}. The job-status axis is GitHub's own six
            values, enumerated in `_JOB_STATUSES`, crossed with the pool
            and with the Sprite. The Sprite's own state comes from one
            call, crossed over {no name, no token, it answers, it refuses
            the token, it is asked without an API version, nothing
            listens}.
registry:   `_JOB_STATUSES` is GitHub's documented job status set; the
            script classifies by exclusion (running, finished, everything
            else waits), so a seventh value lands as a waiting job, the
            direction that errs toward the hosted lane.
held by:    a Pin (this grid). The decision is one jq program with one
            caller; no type can hold a shell pipeline.
does not prove:  that the facts are true. The live gather reads GitHub's
            run and job lists, and a run whose route has just finished can
            show its `check` job for a moment with no labels, which counts
            as nothing. Nor that a laptop which answered the probe stays
            awake for the job it is then given. Nor that a lane's minutes
            are right: a pool job past its nominal minutes counts as no
            minutes left, and a Sprite job is told from any other job on a
            hosted Linux runner only by the `check` name. Nor that the
            Sprite which answered the route still answers the job; that
            failure is the driver's to report (tests/test_ci_sprite.py).
            Nor what the Sprite's API does with a request that names no
            version: `_SpriteApi` refuses one, where docs.fly.io/sprites/api
            says the older API answers it.
            The three workflow tests
            read ci.yml's clauses as text; that GitHub fails `check` behind
            a failed route is shown by a run, not by a parse.
red under:  `test_one_job_ahead_fits_and_two_do_not` fails if the load sum
            drops the waiting jobs; `test_a_silent_laptop_is_never_picked`
            fails if a silent probe falls through to the load comparison;
            `test_every_job_status_is_classified` fails if a status is
            dropped from the waiting side;
            `test_a_free_laptop_takes_the_job_whatever_the_minutes_say`
            fails if the free laptop is left to the comparison;
            `test_the_sprites_jobs_run_one_after_another` fails if a second
            Sprite job counts as no load;
            `test_an_older_run_still_routing_takes_its_lane_first` fails if
            an older run is charged to the laptop alone;
            `test_a_sprite_that_answers_is_ready` fails if the call drops
            its API version or its token;
            `test_a_failed_route_fails_the_gate_and_does_not_skip_it` fails
            if `check` loses its condition or its first step.
"""

from __future__ import annotations

import http.server
import json
import os
import pathlib
import subprocess
import threading
from collections.abc import Iterator
from typing import NamedTuple

import pytest

_REPO = pathlib.Path(__file__).resolve().parent.parent
_SCRIPT = _REPO / "tools" / "ci-route.sh"

_POOL = ["self-hosted", "cardlang"]
_HOSTED = ["macos-latest"]
# The Sprite lane's job sits on a hosted Linux runner and drives the Sprite.
_BOX = ["ubuntu-latest"]
_NOW = 1_800_000_000
_ME = 500

# GitHub's job `status` values (REST: "List jobs for a workflow run").
_JOB_STATUSES = ("queued", "in_progress", "completed", "waiting", "requested", "pending")

Job = dict[str, object]
Run = dict[str, object]


class _Pick(NamedTuple):
    returncode: int
    lane: str
    reason: str
    stderr: str


def _iso(minutes_ago: float) -> str:
    import datetime as dt

    when = dt.datetime.fromtimestamp(_NOW - int(minutes_ago * 60), tz=dt.timezone.utc)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _job(name: str, status: str, labels: list[str], minutes_ago: float | None = None) -> Job:
    return {
        "name": name,
        "status": status,
        "labels": labels,
        "started_at": None if minutes_ago is None else _iso(minutes_ago),
    }


def _decided(run_id: int, check: Job) -> Run:
    return {"id": run_id, "jobs": [_job("route", "completed", ["ubuntu-latest"], 30), check]}


def _running(run_id: int, minutes_in: float) -> Run:
    return _decided(run_id, _job("check", "in_progress", _POOL, minutes_in))


def _waiting(run_id: int, status: str = "queued") -> Run:
    return _decided(run_id, _job("check", status, _POOL))


def _routing(run_id: int, status: str = "in_progress") -> Run:
    return {
        "id": run_id,
        "jobs": [_job("route", status, ["ubuntu-latest"]), _job("check", "waiting", [])],
    }


def _on_sprite(run_id: int, minutes_in: float) -> Run:
    return _decided(run_id, _job("check", "in_progress", _BOX, minutes_in))


def _pick(
    runs: list[Run],
    probe: str | None = None,
    force: str = "auto",
    sprite: str | None = None,
    minutes: tuple[int, int] = (20, 22),
) -> _Pick:
    facts = {
        "force": force,
        "me": _ME,
        "now": _NOW,
        "laptop_minutes": minutes[0],
        "sprite_minutes": minutes[1],
        "hosted_minutes": 55,
        "stale_minutes": 45,
        "probe": probe,
        "runs": runs,
    }
    if sprite is not None:
        facts["sprite"] = sprite
    proc = subprocess.run(
        [str(_SCRIPT), "--decide"],
        input=json.dumps(facts),
        capture_output=True,
        text=True,
        check=False,
        cwd=str(_REPO),
    )
    lane, _, reason = proc.stdout.rstrip("\n").partition("\t")
    return _Pick(proc.returncode, lane, reason, proc.stderr)


def _lane(
    runs: list[Run],
    probe: str | None = None,
    force: str = "auto",
    sprite: str | None = None,
    minutes: tuple[int, int] = (20, 22),
) -> str:
    pick = _pick(runs, probe, force, sprite, minutes)
    assert pick.returncode == 0, pick.stderr
    assert pick.reason, "every pick states its reason"
    return pick.lane


def test_an_idle_pool_is_asked_before_it_is_trusted() -> None:
    assert _lane([]) == "probe"


def test_a_laptop_that_answers_takes_the_job() -> None:
    assert _lane([], probe="answered") == "laptop"


def test_a_silent_laptop_is_never_picked() -> None:
    assert _lane([], probe="silent") == "hosted"
    assert _lane([_waiting(400)], probe="silent") == "hosted"
    assert _lane([_running(400, minutes_in=50)], probe="silent") == "hosted"


def test_a_running_gate_job_shows_the_laptop_alive_without_a_probe() -> None:
    assert _lane([_running(400, minutes_in=2)]) == "laptop"


def test_one_job_ahead_fits_and_two_do_not() -> None:
    # 20 for the job itself, against 55 on the hosted lane.
    assert _lane([_running(400, minutes_in=2)]) == "laptop"  # 18 + 20
    assert _lane([_running(400, minutes_in=2), _waiting(401)]) == "hosted"  # 18 + 20 + 20
    assert _lane([_running(400, minutes_in=18), _waiting(401)]) == "laptop"  # 2 + 20 + 20
    assert _lane([_waiting(400)], probe="answered") == "laptop"  # 20 + 20
    assert _lane([_waiting(400), _waiting(401)], probe="answered") == "hosted"  # 40 + 20


def test_the_boundary_goes_to_the_laptop() -> None:
    assert _lane([_running(400, minutes_in=5), _waiting(401)]) == "laptop"  # 15 + 20 + 20 == 55
    assert _lane([_running(400, minutes_in=4), _waiting(401)]) == "hosted"  # 16 + 20 + 20 == 56


def test_a_job_running_past_the_stale_bound_proves_nothing() -> None:
    assert _lane([_running(400, minutes_in=50)]) == "probe"
    # An answer while that record still says running means the record is dead.
    assert _lane([_running(400, minutes_in=50)], probe="answered") == "laptop"


def test_an_older_run_still_routing_counts_as_a_job_ahead() -> None:
    assert _lane([_routing(400)], probe="answered") == "laptop"
    assert _lane([_routing(400), _routing(401, status="queued")], probe="answered") == "hosted"
    assert _lane([_routing(400), _running(401, minutes_in=2)]) == "hosted"


def test_an_older_run_with_no_jobs_yet_counts_as_a_job_ahead() -> None:
    bare: list[Run] = [{"id": 400, "jobs": []}, {"id": 401, "jobs": []}]
    assert _lane(bare, probe="answered") == "hosted"


def test_a_younger_run_still_routing_yields_to_this_one() -> None:
    assert _lane([_routing(600), _routing(601)], probe="answered") == "laptop"


def test_this_run_does_not_count_itself() -> None:
    assert _lane([_routing(_ME), _waiting(_ME)], probe="answered") == "laptop"


def test_jobs_on_the_hosted_lane_are_not_laptop_load() -> None:
    hosted = _decided(400, _job("check", "in_progress", _HOSTED, 2))
    assert _lane([hosted]) == "probe"
    assert _lane([hosted, hosted | {"id": 401}], probe="answered") == "laptop"


def test_a_run_that_skipped_the_gate_is_not_laptop_load() -> None:
    canary: Run = {
        "id": 400,
        "jobs": [
            _job("route", "completed", []),
            _job("check", "completed", []),
            _job("canary", "in_progress", ["ubuntu-latest"], 40),
        ],
    }
    assert _lane([canary, canary | {"id": 401}], probe="answered") == "laptop"


@pytest.mark.parametrize("status", _JOB_STATUSES)
def test_every_job_status_is_classified(status: str) -> None:
    pair = [
        _decided(400, _job("check", status, _POOL, 2)),
        _decided(401, _job("check", status, _POOL, 2)),
    ]
    expected = {
        # Two running jobs cannot be on one runner; the sum still holds: 18 + 18 + 20.
        "in_progress": "hosted",
        "completed": "laptop",
    }.get(status, "hosted")
    assert _lane(pair, probe="answered") == expected


def test_the_laptop_is_asked_first_with_a_sprite_ready() -> None:
    assert _lane([], sprite="ready") == "probe"
    assert _lane([_on_sprite(400, 2)], sprite="ready") == "probe"


@pytest.mark.parametrize("minutes", [(20, 22), (30, 10), (54, 1)])
def test_a_free_laptop_takes_the_job_whatever_the_minutes_say(minutes: tuple[int, int]) -> None:
    assert _lane([], probe="answered", sprite="ready", minutes=minutes) == "laptop"
    assert _lane([_on_sprite(400, 2)], probe="answered", sprite="ready", minutes=minutes) == "laptop"


def test_a_busy_laptop_sends_the_job_to_the_sprite() -> None:
    assert _lane([_running(400, minutes_in=2)], sprite="ready") == "sprite"  # 22 against 18 + 20
    assert _lane([_waiting(400)], probe="answered", sprite="ready") == "sprite"  # 22 against 20 + 20
    assert _lane([_running(400, minutes_in=2)], sprite="absent") == "laptop"


def test_a_laptop_about_to_finish_keeps_the_job() -> None:
    assert _lane([_running(400, minutes_in=19)], sprite="ready") == "laptop"  # 1 + 20 against 22
    assert _lane([_running(400, minutes_in=18)], sprite="ready") == "laptop"  # the tie
    assert _lane([_running(400, minutes_in=17)], sprite="ready") == "sprite"  # 23 against 22


def test_a_silent_laptop_sends_the_job_to_the_sprite() -> None:
    assert _lane([], probe="silent", sprite="ready") == "sprite"
    assert _lane([_running(400, minutes_in=50)], probe="silent", sprite="ready") == "sprite"
    assert _lane([], probe="silent", sprite="absent") == "hosted"


def test_the_sprites_jobs_run_one_after_another() -> None:
    one, two = _on_sprite(400, 2), _on_sprite(401, 1)
    assert _lane([one], probe="silent", sprite="ready") == "sprite"  # 22 - 2 + 22
    assert _lane([one, two], probe="silent", sprite="ready") == "hosted"  # 44 - 2 + 22
    # The oldest job's minutes come off the whole queue: 44 - 11 + 22 == 55, the tie.
    assert _lane([_on_sprite(400, 11), two], probe="silent", sprite="ready") == "sprite"
    assert _lane([_on_sprite(400, 10), two], probe="silent", sprite="ready") == "hosted"
    # A queue on both: the laptop at 18 + 20 beats the Sprite at 20 + 22.
    assert _lane([_running(402, minutes_in=2), one], sprite="ready") == "laptop"


def test_a_sprite_job_past_its_minutes_is_no_load() -> None:
    assert _lane([_on_sprite(400, 80)], probe="silent", sprite="ready") == "sprite"


def test_an_older_run_still_routing_takes_its_lane_first() -> None:
    # The older run takes the free laptop, so this one finishes first on the Sprite.
    assert _lane([_routing(400)], probe="answered", sprite="ready") == "sprite"
    # Two older runs take the laptop and the Sprite: 20 + 20 against 22 + 22.
    assert _lane([_routing(400), _routing(401)], probe="answered", sprite="ready") == "laptop"
    # A younger run yields.
    assert _lane([_routing(600)], probe="answered", sprite="ready") == "laptop"


def test_jobs_on_the_other_lanes_are_not_sprite_load() -> None:
    hosted = _decided(400, _job("check", "in_progress", _HOSTED, 2))
    pool = _running(401, minutes_in=2)
    canary: Run = {
        "id": 402,
        "jobs": [
            _job("route", "completed", []),
            _job("check", "completed", []),
            _job("canary", "in_progress", _BOX, 40),
        ],
    }
    # With the Sprite free it finishes first; were any of these its load, the laptop would.
    assert _lane([hosted, pool, canary], sprite="ready") == "sprite"
    assert _lane([hosted, pool, canary, _on_sprite(403, 1)], sprite="ready") == "laptop"


@pytest.mark.parametrize("status", _JOB_STATUSES)
def test_every_job_status_is_classified_on_the_sprite(status: str) -> None:
    pair = [
        _decided(400, _job("check", status, _BOX, 2)),
        _decided(401, _job("check", status, _BOX, 2)),
    ]
    # Two unfinished jobs are 44 minutes of queue, past the hosted lane with this one added.
    expected = "sprite" if status == "completed" else "hosted"
    assert _lane(pair, probe="silent", sprite="ready") == expected


@pytest.mark.parametrize("state", ["Ready", "unreachable", ""])
def test_an_unknown_sprite_state_is_refused(state: str) -> None:
    pick = _pick([], probe="silent", sprite=state)
    assert pick.returncode != 0
    assert "Sprite" in pick.stderr


@pytest.mark.parametrize(
    ("force", "probe", "expected"),
    [
        ("hosted", "answered", "hosted"),
        ("hosted", None, "hosted"),
        ("laptop", "silent", "laptop"),
        ("laptop", None, "laptop"),
        ("sprite", "answered", "sprite"),
        ("sprite", None, "sprite"),
        ("", None, "probe"),
    ],
)
def test_a_forced_lane_wins(force: str, probe: str | None, expected: str) -> None:
    assert _lane([], probe=probe, force=force) == expected


def test_a_forced_lane_wins_past_a_ready_sprite_and_a_forced_sprite_past_an_absent_one() -> None:
    assert _lane([], probe="silent", force="hosted", sprite="ready") == "hosted"
    assert _lane([], probe="answered", force="sprite", sprite="absent") == "sprite"


@pytest.mark.parametrize("force", ["Hosted", "github", "off", "auto ", "Sprite"])
def test_an_unknown_forced_lane_is_refused_by_name(force: str) -> None:
    pick = _pick([], force=force)
    assert pick.returncode == 2
    assert "CI_ROUTE" in pick.stderr
    for valid in ("auto", "laptop", "sprite", "hosted"):
        assert valid in pick.stderr


# The one call that says whether the Sprite can take a job.

_SPRITE = "gate-box"
_TOKEN = "fm2_the-token-under-test"
# The API version the stand-in is written from (tests/test_ci_sprite.py pins
# the script's and the driver's to it).
_VERSION = "2026-12-01"


class _SpriteApi:
    """A stand-in that knows one Sprite, one token and one API version."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                outer.asked.append(self.path)
                if self.headers.get("Authorization") != f"Bearer {_TOKEN}":
                    code = 401
                elif self.headers.get("Sprites-Api-Version") != _VERSION:
                    code = 400
                elif self.path != f"/v1/sprites/{_SPRITE}":
                    code = 404
                else:
                    code = 200
                self.send_response(code)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/v1"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def sprite_api() -> Iterator[_SpriteApi]:
    api = _SpriteApi()
    yield api
    api.close()


def _asked(api: str, **settings: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ["PATH"], "CI_SPRITE_API": api, **settings}
    return subprocess.run(
        [str(_SCRIPT), "--sprite"], env=env, capture_output=True, text=True, check=False, cwd=str(_REPO),
    )


def test_a_sprite_that_answers_is_ready(sprite_api: _SpriteApi) -> None:
    asked = _asked(sprite_api.url, CI_SPRITE=_SPRITE, SPRITES_TOKEN=_TOKEN)
    assert (asked.returncode, asked.stdout, asked.stderr) == (0, "ready\n", "")
    assert sprite_api.asked == [f"/v1/sprites/{_SPRITE}"]


@pytest.mark.parametrize(
    "settings",
    [
        {"CI_SPRITE": _SPRITE, "SPRITES_TOKEN": "fm2_wrong"},
        {"CI_SPRITE": "another-box", "SPRITES_TOKEN": _TOKEN},
    ],
)
def test_a_sprite_that_refuses_is_absent_and_says_so(sprite_api: _SpriteApi, settings: dict[str, str]) -> None:
    asked = _asked(sprite_api.url, **settings)
    assert (asked.returncode, asked.stdout) == (0, "absent\n")
    assert "::warning" in asked.stderr and "did not answer" in asked.stderr
    assert len(sprite_api.asked) == 1


def test_a_sprite_nothing_listens_for_is_absent_and_says_so(sprite_api: _SpriteApi) -> None:
    url = sprite_api.url
    sprite_api.close()
    asked = _asked(url, CI_SPRITE=_SPRITE, SPRITES_TOKEN=_TOKEN)
    assert (asked.returncode, asked.stdout) == (0, "absent\n")
    assert "::warning" in asked.stderr


@pytest.mark.parametrize("settings", [{}, {"CI_SPRITE": _SPRITE}, {"SPRITES_TOKEN": _TOKEN}])
def test_a_repository_without_both_settings_never_asks(sprite_api: _SpriteApi, settings: dict[str, str]) -> None:
    asked = _asked(sprite_api.url, **settings)
    assert (asked.returncode, asked.stdout, asked.stderr) == (0, "absent\n", "")
    assert sprite_api.asked == []


def test_the_token_is_not_in_what_the_call_prints(sprite_api: _SpriteApi) -> None:
    for settings in ({"SPRITES_TOKEN": _TOKEN}, {"SPRITES_TOKEN": "fm2_wrong"}):
        asked = _asked(sprite_api.url, CI_SPRITE=_SPRITE, **settings)
        assert settings["SPRITES_TOKEN"] not in asked.stdout + asked.stderr


# The workflow's wiring around the pick. A parse cannot show GitHub
# evaluating it; it can show the clauses that make a failed route fail the
# gate are the ones written.

_WORKFLOW = _REPO / ".github" / "workflows" / "ci.yml"


def _workflow_job(name: str) -> dict[str, object]:
    import yaml

    jobs = yaml.safe_load(_WORKFLOW.read_text())["jobs"]
    job = jobs[name]
    assert isinstance(job, dict)
    return job


def test_a_failed_route_fails_the_gate_and_does_not_skip_it() -> None:
    check = _workflow_job("check")
    assert check["needs"] == "route"
    condition = str(check["if"])
    assert "needs.route.result != 'skipped'" in condition
    assert "!cancelled()" in condition
    steps = check["steps"]
    assert isinstance(steps, list)
    guard = steps[0]
    assert "needs.route.result != 'success'" in str(guard["if"])
    assert "exit 1" in str(guard["run"])


def test_only_the_laptop_lane_reaches_the_self_hosted_pool() -> None:
    runs_on = str(_workflow_job("check")["runs-on"])
    assert runs_on.count("self-hosted") == 1
    assert runs_on.startswith("${{ needs.route.outputs.lane == 'laptop' && fromJSON(")


def test_a_fork_or_a_draft_never_starts_the_route() -> None:
    condition = str(_workflow_job("route")["if"])
    assert "github.event.pull_request.head.repo.full_name == github.repository" in condition
    assert "github.event.pull_request.draft == false" in condition
