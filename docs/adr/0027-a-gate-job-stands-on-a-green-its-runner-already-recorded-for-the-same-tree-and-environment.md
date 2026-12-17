# ADR-0027: A gate job stands on a green its runner already recorded for the same tree and environment

- **Status:** Accepted
- **Date:** 2026-12-16
- **Ruled by:** the operator, on the harness desk's measurement of the gate's repeated runs
- **Record:** issue #1176 (the measurements and the options); the PR that lands this record
- **Governs:** harness.md, "The physical layer" ("passes without running the checks again")

## Context

The operator asked whether the gate could reuse work a branch had already
done, with Bazel as the example. Measured on 2026-12-16 over the last 150
first-parent merges to main (2026-09-06 to 2026-12-16): 80 have a tree
byte-identical to their second parent's, so the branch already held main
and its gate had tested exactly the merged tree. Main's run after such a
merge repeats that gate in full. Of the 90 completed gate runs since
2026-11-12, 31 were pushes to main, and a green `check` on the laptop took
a median of 23 minutes. 91 of the same 150 merges touch `cardlang/`, which
every corpus test depends on.

The same day main went red with no change to the code: a rebuilt
environment installed mypy 2.5.0, which rejects a line no recent change
touched (issue #1174).

## Decision

"yes, file it" (the operator, 2026-12-16, on the desk's recommendation of
the whole-gate form). A runner that keeps its disk records each green of
`check` under a key made of the tree's hash, the interpreter, the installed
distributions and the platform, and a later job on that runner that meets a
record under its own key passes without running the checks again.

## Alternatives

- **Bazel.** Lost: it caches per target, not per test case, needs every
  input declared for modules that read the corpus by glob, and needs a
  hermetic toolchain around the OpenSpiel wheel. Its ceiling is the
  per-module cache's.
- **A per-module cache.** Not taken: it can only help the 59 of 150 merges
  that leave `cardlang/` alone, and it needs a complete map from a test
  module to what it reads. `tools/check_change.py` holds such a map,
  matched by name, and a dependency it misses would be a green no check
  stands behind.
- **The tree's hash alone as the key.** Lost on the mypy 2.5.0 failure: the
  tree did not change and the verdict did.
- **GitHub's cache action as the store.** Lost: a cache saved by a pull
  request's run cannot be read by a run on main, which is the case the rule
  serves.
- **Reading the proof from the runs API** (the green run of a merge's
  second parent). Lost: it needs no store, but a past run does not say
  which distributions it ran under.

## Consequences

- `tools/ci-reuse.sh` owns the key and the verdict, and
  `tests/test_ci_reuse.py` crosses both. A check step of the workflow runs
  unless the verdict is `reuse`, so a job with no verdict runs every check.
- A hosted runner keeps nothing and always runs the checks.
- A re-run of a job always runs the checks, and a record stands for a
  bounded number of days: a check that reads the clock or the network can
  change its answer under one key, and these two bound how long that can
  hide.
- The repository variable `CI_REUSE` set to `off` runs the checks on every
  job, and setting it is the operator's.
- Deliberately not decided: a per-module cache, and a store for any runner
  beyond the pool (issue #1177).
