#!/usr/bin/env bash
# tools/ci-reuse.sh — lets the merge gate's `check` job stand on a green its
# runner already recorded.
#
# docs/harness.md ("The physical layer") owns the rule (ADR-0027): a gate job
# on a runner that keeps its disk passes without running the checks again when
# that runner has passed the same tree under the same environment. The `check`
# job in .github/workflows/ci.yml asks this file before its checks and tells
# it after they pass.
#
# The key names everything the checks read: the tree's hash, the interpreter,
# every installed distribution but the project's own editable install, and the
# platform. A record is one file named by its key under $CI_REUSE_STORE, which
# the workflow sets only on a runner that keeps its disk.
#
# The verdict, in order:
#   1. The repository variable CI_REUSE is `on` (or unset) or `off`; any other
#      value is refused by name. `off` runs the checks.
#   2. A runner with no store runs the checks.
#   3. A checkout holding changes the tree hash does not cover runs the
#      checks, and their pass is not recorded: it gets no key.
#   4. A re-run of a job runs the checks: whoever asked wants a fresh verdict.
#   5. No record under the key, or one older than MAX_AGE_DAYS, runs the checks.
#   6. Otherwise the record stands, and the verdict names the run that made it.
# A key or a record that cannot be read runs the checks and says why: running
# them needs nothing from this script to be right.
#
# Usage: ci-reuse.sh lookup     in the `check` job, once the environment is
#                               built; writes `verdict` (`reuse` or `run`) and
#                               `key` to $GITHUB_OUTPUT.
#        ci-reuse.sh record     the job's last step, after every check passed;
#                               writes the record for $CI_REUSE_KEY.
#        ci-reuse.sh key        prints the key of the checkout and environment.
#        ci-reuse.sh --decide   reads a facts object on stdin and prints
#                               `<reuse|run><TAB><reason>`; the seam
#                               tests/test_ci_reuse.py drives.
# Needs git, python (the gate's own), jq and shasum.
set -euo pipefail

MAX_AGE_DAYS=7

DECIDE='
. as $f
| ($f.switch // "") as $switch
| if $switch != "" and $switch != "on" and $switch != "off" then error("unknown switch")
  elif $switch == "off" then {verdict: "run", reason: "CI_REUSE is off"}
  elif ($f.store | not) then {verdict: "run", reason: "this runner keeps no record of its greens"}
  elif ($f.clean | not) then
    {verdict: "run", reason: "the checkout holds changes the tree hash does not cover"}
  elif $f.attempt > 1 then {verdict: "run", reason: "a re-run asks for a fresh verdict"}
  elif $f.record == null then
    {verdict: "run", reason: "this runner has not passed this tree under this environment"}
  else
    (($f.now - $f.record.at) / 86400) as $age
    | if $age > $f.max_age_days then
        {verdict: "run",
         reason: "the record is \($age | floor) days old, past the \($f.max_age_days) it stands for"}
      else
        {verdict: "reuse",
         reason: "run \($f.record.run) passed this tree under this environment on \($f.record.at | todate) (\($f.record.url))"}
      end
  end
| "\(.verdict)\t\(.reason)"
'

decide() {
  # stdin: the facts object. stdout: verdict, tab, reason.
  local out
  if ! out=$(jq -r "$DECIDE" 2>&1); then
    case "$out" in
      *"unknown switch"*)
        echo "ci-reuse.sh: CI_REUSE must be on or off" >&2
        return 2
        ;;
    esac
    echo "ci-reuse.sh: the facts did not parse: $out" >&2
    return 1
  fi
  printf '%s\n' "$out"
}

key() {
  # Each input is read on its own line so a read that fails fails the key:
  # inside a pipeline a failed read would hash as an empty input.
  local tree version dists platform
  tree=$(git rev-parse 'HEAD^{tree}') || return 1
  version=$(python -VV) || return 1
  dists=$(python -m pip freeze --all --exclude-editable) || return 1
  platform=$(uname -srm) || return 1
  dists=$(LC_ALL=C sort <<<"$dists") || return 1
  printf '%s\n' "$tree" "$version" "$dists" "$platform" | shasum -a 256 | awk '{print $1}'
}

clean() {
  # Prints `true` when the checkout is exactly HEAD's tree, `false` otherwise.
  local changes
  changes=$(git status --porcelain --untracked-files=all) || return 1
  [ -z "$changes" ] && echo true || echo false
}

case "${1:-}" in
  --decide)
    decide
    exit $?
    ;;
  key)
    key
    exit $?
    ;;
  lookup | record) ;;
  *)
    echo "usage: ci-reuse.sh lookup | record | key | --decide < facts.json" >&2
    exit 2
    ;;
esac

settle() {
  # $1 verdict, $2 reason, $3 key (may be empty).
  {
    echo "verdict=$1"
    echo "key=$3"
  } >> "$GITHUB_OUTPUT"
  echo "reuse: $1 -- $2" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
  [ "$1" != reuse ] || echo "::notice title=check::the checks did not run again: $2"
  exit 0
}

fall_back() {
  echo "::warning title=ci-reuse::$1; the gate runs its checks"
  settle run "$1" ""
}

STORE=${CI_REUSE_STORE:-}

if [ "$1" = record ]; then
  [ -n "$STORE" ] || { echo "reuse: no record -- this runner keeps no record of its greens"; exit 0; }
  KEY=${CI_REUSE_KEY:-}
  if [ -z "$KEY" ]; then
    echo "::warning title=ci-reuse::no key reached the record step; this green is not recorded"
    exit 0
  fi
  run=${GITHUB_RUN_ID:?ci-reuse.sh record runs inside GitHub Actions}
  url="${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:?}/actions/runs/$run"
  if mkdir -p "$STORE" \
    && jq -n --argjson run "$run" --arg url "$url" --arg sha "${GITHUB_SHA:-}" \
         '{run: $run, url: $url, sha: $sha, at: now | floor}' > "$STORE/$KEY.json.tmp" \
    && mv "$STORE/$KEY.json.tmp" "$STORE/$KEY.json"; then
    find "$STORE" -name '*.json' -mtime "+$MAX_AGE_DAYS" -delete 2>/dev/null || true
    echo "reuse: recorded -- run $run stands for this tree under this environment for $MAX_AGE_DAYS days"
  else
    echo "::warning title=ci-reuse::the record could not be written; this green is not recorded"
  fi
  exit 0
fi

: "${GITHUB_OUTPUT:?ci-reuse.sh lookup runs inside GitHub Actions}"
ATTEMPT=${GITHUB_RUN_ATTEMPT:-1}

facts() {
  # $1 whether the runner keeps a store, $2 whether the checkout is clean,
  # $3 the record as JSON (null when there is none).
  jq -n --arg switch "${CI_REUSE:-}" --argjson store "$1" --argjson clean "$2" \
    --argjson attempt "$ATTEMPT" --argjson record "$3" --argjson max "$MAX_AGE_DAYS" \
    '{switch: $switch, store: $store, clean: $clean, attempt: $attempt, record: $record,
      now: now, max_age_days: $max}'
}

# An unknown switch is refused before anything else is read.
rc=0
facts false true null | decide > /dev/null || rc=$?
[ "$rc" -ne 2 ] || exit 2

has_store=false is_clean=true KEY="" record=null
if [ -n "$STORE" ]; then
  has_store=true
  is_clean=$(clean) || fall_back "the checkout's state could not be read"
  # A changed checkout gets no key: the checks then run on contents the
  # tree hash does not name, and their pass must not be recorded under it.
  if [ "$is_clean" = true ]; then
    KEY=$(key) || fall_back "the key could not be computed"
    [ -n "$KEY" ] || fall_back "the key could not be computed"
  fi
  if [ -n "$KEY" ] && [ -f "$STORE/$KEY.json" ]; then
    record=$(jq -c 'select((.run | type) == "number" and (.at | type) == "number" and (.url | type) == "string")' \
      "$STORE/$KEY.json" 2>/dev/null) || record=""
    [ -n "$record" ] || fall_back "the record under this key could not be read"
  fi
fi

pick=$(facts "$has_store" "$is_clean" "$record" | decide) || fall_back "the facts could not be decided"
settle "${pick%%$'\t'*}" "${pick#*$'\t'}" "$KEY"
