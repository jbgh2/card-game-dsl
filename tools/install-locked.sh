#!/usr/bin/env bash
# tools/install-locked.sh — installs the gate's environment into one
# interpreter: every distribution requirements.txt locks, then this checkout
# itself (docs/harness.md, "The physical layer"; ADR-0028).
#
# The one install the merge gate runs, on either lane and in the canary, and
# the one that brings a desk's environment back to the gate's. pip installs
# the lock under `--require-hashes`, so a distribution the lock does not
# name, a version it does not give, or a file whose hash it does not hold is
# refused by pip. The checkout is then installed editable with no dependency
# resolution and no build isolation: its build backend is a locked
# distribution, so this step fetches nothing.
#
# `--lock-only` leaves the checkout's own install as it stands. It is the
# form for an environment several checkouts share: the editable install
# names one checkout's path, and a linked worktree must not take it.
#
# A distribution the environment already holds and the lock does not name
# stays: pip adds and replaces, and never removes.
#
# Usage: install-locked.sh [--lock-only] PYTHON
#        PYTHON is the interpreter to install into.
set -euo pipefail

usage="usage: install-locked.sh [--lock-only] PYTHON"
checkout=yes
if [ "${1:-}" = "--lock-only" ]; then
  checkout=no
  shift
fi
[ $# -eq 1 ] && [ "${1#-}" = "$1" ] || { echo "$usage" >&2; exit 2; }
py=$1
# A path is the caller's, so it is fixed before the directory changes; a bare
# command name is found on PATH from anywhere.
case "$py" in
  /*) ;;
  */*) py="$PWD/$py" ;;
esac
cd "$(dirname "$0")/.."

# pip's own newer-release lookup is a fetch the lock does not cover.
export PIP_DISABLE_PIP_VERSION_CHECK=1
"$py" -m pip install --quiet --require-hashes -r requirements.txt
if [ "$checkout" = yes ]; then
  "$py" -m pip install --quiet --no-deps --no-build-isolation -e .
fi
