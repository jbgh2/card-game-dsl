# ADR-0028: A gate job the laptop cannot take at once runs its steps on a Sprite

- **Status:** Accepted
- **Date:** 2026-12-16
- **Ruled by:** the operator, on the harness desk's trial of the gate on a Sprite
- **Record:** issue #1177 (the trial, the two questions and the rulings); issue #1179 (the port the lane waited for); the PR that lands this record
- **Governs:** harness.md, "The physical layer" ("the lane where the job finishes first")

## Context

ADR-0022 gave the gate two lanes, the laptop and a hosted macOS runner, and
refused hosted Linux on two measurements: it skipped 34 tests the laptop
runs, and it was slower than hosted macOS. Between 2026-11-12 and
2026-12-16 the gate ran 85 `check` jobs. A green job took a median of 23
minutes on the laptop and 61 on the hosted lane, and 20 laptop jobs waited
over five minutes to start.

The operator asked whether Fly.io's Sprites could take gate jobs when the
laptop is busy. A Sprite is a Linux microVM with a persistent disk that
sleeps thirty seconds after its last command and bills only while awake.
Measured on 2026-12-16 on a Sprite with 16 cores, at main `91f6bd9d`: the
whole gate in about 21 minutes for about $0.20, with 79 tests skipped
against the laptop's 45. The 34 were `tests/test_war_room_progress.py`,
Darwin-only by its own mark.

## Decision

Two rulings, on 2026-12-16, each from the options the desk put.

On the 34 tests: "Port war-room.sh to Linux". The lane waited for the port
(issue #1179), so no lane skips a test for its platform.

On which machine goes first: "Laptop first". The laptop takes a job when it
is awake and has no gate job of its own; otherwise the job goes to the lane
where it finishes first, and the hosted macOS runner is the last of the
three.

## Alternatives

- **The Sprite first.** Lost: every gate job would cost money while a free
  laptop sat idle.
- **Run the 34 tests on a hosted macOS runner beside the Sprite's job.**
  Lost to the port: two jobs would make one verdict, and the slow lane
  would bound the fast one.
- **Accept the skip on this lane.** Lost: a head judged there would be
  judged on less, which is the reason ADR-0022 refused Linux.
- **A self-hosted runner on the Sprite.** Lost: a sleeping Sprite's runner
  takes no job, a Sprite held awake bills around the clock, and a runner
  registered on demand needs a repository-administration token on a
  machine that runs pull-request code.
- **A second list of the checks, run on the Sprite by one script.** Lost:
  two lists drift, and `tools/check_change.py` reads the workflow's. The
  workflow's own steps run on the Sprite through the job's shell instead.

## Consequences

- `tools/ci-route.sh` owns the pick across three lanes, and
  `tools/ci_sprite.py` is the `check` job's shell on the Sprite lane.
  `tests/test_ci_route.py` and `tests/test_ci_sprite.py` cross both.
- The lane exists only while the repository names a Sprite (`CI_SPRITE`)
  and holds its token (`SPRITES_TOKEN`). Without them every pick is the
  two-lane pick of ADR-0022. Both are the operator's, with the Sprite's
  spend limit.
- The token stays on the hosted runner: the driver sends it to the
  Sprite's API and never to the Sprite, and no other lane's job holds it.
- One gate job holds the Sprite at a time. A job whose driver stops asking
  loses its claim, and the job that takes the Sprite stops its processes.
- A Sprite that cannot be reached, or that stops under a step, fails the
  job with a message that it is no verdict on the change. A re-run routes
  again.
- The Sprite keeps its own venv and its own record of greens (ADR-0027),
  so a tree it has passed is not run there twice.
- The pick's minutes per lane are medians the script names; a pool job
  past its minutes counts as finished.
- Deliberately not decided: a second Sprite for bursts, and whether the
  hosted lane moves from macOS to Linux now that no test is platform-only.
