# ADR-0028: The gate installs one hashed lock of every distribution, and names each action by commit

- **Status:** Accepted
- **Date:** 2026-12-16
- **Ruled by:** the operator, on the harness desk's reading of what the gate installs
- **Record:** issue #1181 (the reading and the ruling); the PR that lands this record
- **Governs:** harness.md, "The physical layer" ("installs one locked set of distributions")

## Context

Main's gate went red on 2026-12-16 on a merge that changed only a document:
the laptop lane's environment had been rebuilt that day and held mypy 2.5.0,
which rejects a line no recent change touched (issue #1174). The desk's
environment held mypy 2.1.0 and passed the same tree, so the desk had
reported a branch type-clean that the gate then failed. Issue #811 was the
same mechanism under mypy 2.4.

The operator asked whether the desk and the gate should agree on a version,
and then whether anything else in the pipeline should be fixed, naming
supply-chain attacks. Read the same day:

- `pyproject.toml` gave floors or no version for every requirement but
  `ruff`, and named no transitive distribution.
- The laptop lane rebuilt its environment from empty on any change to
  `pyproject.toml`, taking the newest release of every distribution at that
  minute. The hosted lane and the canary did so on every run.
- Dependabot's seven-day cooldown bound only the pull requests it opened. A
  floor produced none.
- The two actions the workflow uses were named by tag.
- `pip freeze --exclude-editable` on the laptop lane's environment and on
  the desk's differed in 45 distributions, `anthropic` (2.22.0 against
  0.120.0) among them.

## Decision

"Lock everything" (the operator, 2026-12-16), and of the two open
Dependabot pull requests, 949 (the actions) and 950 (ruff): "fold them in as
well". The gate installs `requirements.txt` and resolves nothing: every
distribution `pyproject.toml` declares and everything those pull in, each at
one exact version with the hash of every file of that version. The workflows
name each action by its commit. A local check refuses to run on an
interpreter whose versions differ from the lock.

## Alternatives

- **One exact version of mypy in `pyproject.toml`.** The desk's first
  proposal. Lost to the operator's second question: it fixes one
  distribution of fifty and leaves every transitive one floating.
- **A `uv.lock`, installed by `uv` on the gate.** Not taken: the gate would
  fetch a binary before it could check anything, and `pip` installs a hashed
  requirements file with what the interpreter already ships. `uv` writes the
  lock and never runs on the gate.
- **One universal lock, resolved for every Python and platform at once.**
  Lost on the measurement: it locks two versions each of `numpy`, `scipy`
  and `contourpy`, split by Python version, and entries for platforms the
  gate never runs on. Resolved for Python 3.11 alone, the lock for macOS on
  Apple silicon and the lock for Linux on x86-64 are the same bytes, and the
  script refuses a lock for which they are not.
- **Locking the newest release of everything.** Lost: it installs releases
  younger than the cooldown the lock exists to enforce. The cost is that
  mypy is locked at 2.4.1, not the 2.5.0 the laptop lane held that day; the
  tree type-checks under both.
- **Fixing the runner images and Python's patch version.** Not taken: they
  buy a steadier gate and no safety, at the price of upkeep.

## Consequences

- `tools/lock-requirements.sh` writes the lock and `tools/install-locked.sh`
  is the one install the workflows run. A requirement added to
  `pyproject.toml` is locked in the same change;
  `tests/test_requirements_lock.py` holds the lock to every declared
  requirement.
- `tools/verify.sh` runs no check on an interpreter that differs from the
  lock. An environment several checkouts share holds one checkout's lock at
  a time, so a branch whose lock is older merges main forward.
- A distribution an environment holds and the lock does not name is not
  checked. pip is one on every lane: it installs the lock, at the version
  the lane's interpreter ships.
- The first Dependabot pull request against the lock is the witness that it
  rewrites the hashes with the versions. That is not proven here.
- The operator's, and not taken here: the repository setting that refuses a
  workflow naming an action by tag, and a row for `requirements.txt` in the
  Merge Lanes table, where it is unmapped and so Merge Lane B.
