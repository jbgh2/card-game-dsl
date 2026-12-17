#!/usr/bin/env bash
# tools/lock-requirements.sh — writes requirements.txt, the one set of
# distributions the merge gate installs (docs/harness.md, "The physical
# layer"; ADR-0028).
#
# The lock holds every distribution `pyproject.toml` declares — the runtime
# dependencies, the `dev` and `openspiel` extras, and the build backend —
# with everything they pull in, each at one exact version with the hash of
# every file of that version. tools/install-locked.sh installs it.
#
# Three rules the file is held to:
#   1. One file for every platform the gate runs on. The lock is resolved for
#      each of PLATFORMS and the results must be the same bytes; a difference
#      is refused, naming it.
#   2. A release waits out the cooldown before it can be locked. The wait is
#      the `default-days` .github/dependabot.yml gives its `pip` entry, read
#      from there. Dependabot's longer wait for a major version binds only
#      the bumps it proposes.
#   3. A version already locked stays unless it no longer satisfies
#      `pyproject.toml`: a run after a new requirement adds what is needed
#      and moves nothing else. `--upgrade` moves every version to the newest
#      the cooldown allows.
#
# Usage: lock-requirements.sh [--upgrade]
#        lock-requirements.sh --inputs    prints the cooldown and the build
#                                         backend it read, and writes nothing;
#                                         the seam tests/test_requirements_lock.py
#                                         drives.
# Needs uv, except for --inputs.
set -euo pipefail

PYTHON_VERSION=3.11
PLATFORMS=(aarch64-apple-darwin x86_64-unknown-linux-gnu)
LOCK=requirements.txt

usage="usage: lock-requirements.sh [--upgrade | --inputs]"
mode=lock
upgrade=()
[ $# -le 1 ] || { echo "$usage" >&2; exit 2; }
if [ $# -eq 1 ]; then
  case "$1" in
    --upgrade) upgrade=(--upgrade) ;;
    --inputs) mode=inputs ;;
    *) echo "$usage" >&2; exit 2 ;;
  esac
fi

cd "$(git rev-parse --show-toplevel)"

# The cooldown is the pip entry's own: an entry runs from its
# `package-ecosystem` line to the next, and exactly one pip entry gives one.
days=$(awk '
  /package-ecosystem:/ { pip = ($0 ~ /package-ecosystem:[ "\047]*pip[ "\047]*$/) }
  pip && /^[ ]*default-days:/ { print $2 }
' .github/dependabot.yml)
[[ "$days" =~ ^[0-9]+$ ]] || {
  echo "lock-requirements.sh: .github/dependabot.yml gives its pip entry no one cooldown \`default-days\`" >&2
  exit 1
}

# The build backend is installed from the lock like any other distribution,
# so the checkout's own install fetches nothing. It is read from the
# [build-system] table and no other.
build=$(awk '
  /^\[/ { table = $0 }
  table == "[build-system]" && /^requires = \[.*\]$/ { sub(/^requires = \[/, ""); sub(/\]$/, ""); print }
' pyproject.toml | tr -d '" ' | tr ',' '\n' | sed '/^$/d')
[ -n "$build" ] || {
  echo "lock-requirements.sh: pyproject.toml's [build-system] names no \`requires\` on one line" >&2
  exit 1
}

if [ "$mode" = inputs ]; then
  echo "cooldown: $days days"
  printf '%s\n' "$build" | sed 's/^/build: /'
  exit 0
fi

command -v uv >/dev/null 2>&1 || { echo "lock-requirements.sh: needs uv on PATH" >&2; exit 2; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

compile() {
  # $1: the platform. $2: the file to write, whose versions are kept.
  # Any further argument goes to uv.
  local platform=$1 out=$2
  shift 2
  printf '%s\n' "$build" | uv pip compile pyproject.toml - \
    --extra dev --extra openspiel \
    --generate-hashes \
    --python-version "$PYTHON_VERSION" --python-platform "$platform" \
    --exclude-newer "$days days" \
    --custom-compile-command "tools/lock-requirements.sh" \
    --quiet --output-file "$out" "$@"
}

first="$work/${PLATFORMS[0]}.txt"
if [ -f "$LOCK" ]; then cp "$LOCK" "$first"; fi
compile "${PLATFORMS[0]}" "$first" ${upgrade[@]+"${upgrade[@]}"}
for platform in "${PLATFORMS[@]:1}"; do
  # The first platform's versions are this one's starting point, so the two
  # differ only where this platform cannot take them.
  other="$work/$platform.txt"
  cp "$first" "$other"
  compile "$platform" "$other"
  if ! diff -q "$first" "$other" >/dev/null; then
    echo "lock-requirements.sh: ${PLATFORMS[0]} and $platform resolve differently, and the gate installs one file on both:" >&2
    diff "$first" "$other" | grep -v -- '--hash' >&2 || true
    exit 1
  fi
done

cp "$first" "$LOCK"
echo "lock-requirements.sh: wrote $LOCK ($(grep -c '==' "$LOCK") distributions, releases at least $days days old)"
