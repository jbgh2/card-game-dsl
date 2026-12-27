#!/usr/bin/env bash
# tools/ci-route.sh — picks the runner for the merge gate's `check` job.
#
# docs/harness.md ("The physical layer") owns the rule: the gate runs on the
# self-hosted pool when the pool is awake and free, and otherwise on the lane
# that finishes it first: the pool, the Sprite (tools/ci_sprite.py), or a
# GitHub-hosted runner (ADR-0022, ADR-0028). The `route` job in
# .github/workflows/ci.yml runs this file and hands its pick to `check`.
#
# The pick, in order:
#   1. A forced lane wins. The repository variable CI_ROUTE is `auto` (or
#      unset), `laptop`, `sprite` or `hosted`; any other value is refused by
#      name.
#   2. The pool is ALIVE when one of its `check` jobs has been running for at
#      most STALE_MINUTES, or when it answered the probe.
#   3. Nothing shows it alive and no probe has been sent: send the probe, a
#      one-step job on the pool (.github/workflows/runner-probe.yml), and
#      decide again on whether it started within PROBE_WAIT_SECONDS. A pool
#      that is asleep or busy does not start it.
#   4. Each lane that can take the job has a load. The pool's, when alive:
#      the minutes left on its running `check` jobs, plus LAPTOP_MINUTES for
#      each not yet started. The Sprite's, when the repository names one
#      (CI_SPRITE), holds its token (SPRITES_TOKEN) and it answers: its
#      `check` jobs run one at a time, so SPRITE_MINUTES for each, less the
#      minutes the oldest has run. A hosted runner has none.
#   5. A job goes to the pool when the pool is alive with no `check` job of
#      its own. Otherwise it goes where it finishes first, its lane's load
#      plus that lane's minutes; a tie goes to the pool, then the Sprite.
#   6. Each older run of the workflow still routing is placed by rule 5
#      first, and its job is load on the lane it takes.
# A gather or probe that fails picks hosted and says why: the hosted lane
# needs nothing from this script to be right. A Sprite that does not answer
# is left out, with a warning.
#
# The three durations are medians of green `check` jobs per lane, re-derived
# by `gh run list --workflow ci.yml --json databaseId` and each run's `check`
# job times; the stale bound sits above the longest green pool job.
#
# Usage: ci-route.sh            live, inside the `route` job; writes `lane`
#                               (`laptop`, `sprite` or `hosted`) to
#                               $GITHUB_OUTPUT.
#        ci-route.sh --decide   reads a facts object on stdin and prints
#                               `<laptop|sprite|hosted|probe><TAB><reason>`;
#                               the seam tests/test_ci_route.py drives.
#        ci-route.sh --sprite   asks the Sprite and prints `ready` or `absent`;
#                               the same seam, for the one call rule 4 makes.
# Needs gh (GH_TOKEN with actions: write), jq and curl.
set -euo pipefail

LAPTOP_MINUTES=20
SPRITE_MINUTES=23
HOSTED_MINUTES=55
STALE_MINUTES=45
PROBE_WAIT_SECONDS=60
PROBE_WORKFLOW=runner-probe.yml
PROBE_REF=ci-probe-anchor
SPRITES_API=${CI_SPRITE_API:-https://api.sprites.dev/v1}
# The version every request names (tools/ci_sprite.py names the same one). The
# API answers a request that names none as its older version.
SPRITES_API_VERSION=2026-12-01

DECIDE='
def pool: (.labels // []) | index("self-hosted") != null;
# The Sprite lane'"'"'s job sits on a hosted Linux runner (tools/ci_sprite.py).
def box: (.labels // []) | index("ubuntu-latest") != null;
def gate: [.jobs[] | select(.name == "check")] | first;
def routing: (.jobs | length) == 0 or any(.jobs[]; .name == "route" and .status != "completed");
def unfinished: .status != "completed";
def elapsed($f): ($f.now - (.started_at | fromdateiso8601)) / 60;

# One job placed on the loads {l, n, s}: l and s are the minutes of work
# ahead on the pool and the Sprite (null when the lane cannot take a job),
# n the pool'"'"'s job count.
def place($f):
  . as $at
  | [ (if $at.l != null then {lane: "laptop", done: ($at.l + $f.laptop_minutes), rank: 0} else empty end),
      (if $at.s != null then {lane: "sprite", done: ($at.s + $f.sprite_minutes), rank: 1} else empty end),
      {lane: "hosted", done: $f.hosted_minutes, rank: 2} ] as $lanes
  | (if $at.l != null and $at.n == 0 then $lanes[0] + {free: true}
     else $lanes | sort_by(.done, .rank) | first end) as $pick
  | $at + {pick: $pick, lanes: $lanes}
  | if $pick.lane == "laptop" then .l += $f.laptop_minutes | .n += 1
    elif $pick.lane == "sprite" then .s += $f.sprite_minutes
    else . end;

. as $f
| ($f.force // "") as $force
| if $force == "hosted" then {lane: "hosted", reason: "CI_ROUTE forces the hosted lane"}
  elif $force == "laptop" then {lane: "laptop", reason: "CI_ROUTE forces the laptop"}
  elif $force == "sprite" then {lane: "sprite", reason: "CI_ROUTE forces the Sprite"}
  elif $force != "" and $force != "auto" then error("unknown lane")
  elif ($f.sprite // "absent") != "ready" and ($f.sprite // "absent") != "absent" then error("unknown Sprite state")
  else
    [$f.runs[] | select(.id != $f.me)] as $others
    | [$others[] | select(routing | not) | gate | select(. != null)] as $gates
    | [$gates[] | select(pool)] as $jobs
    | [$jobs[] | select(.status == "in_progress") | elapsed($f)] as $elapsed
    | [$elapsed[] | select(. <= $f.stale_minutes)] as $fresh
    | ([$jobs[] | select(.status != "in_progress" and unfinished)] | length) as $waiting
    | ([$others[] | select(.id < $f.me and routing)] | length) as $ahead
    | (($fresh | length) > 0 or $f.probe == "answered") as $alive
    | (($f.sprite // "absent") == "ready") as $sprite
    | if ($alive | not) and $f.probe == null then
        {lane: "probe", reason: "nothing shows the laptop awake"}
      else
        [$gates[] | select(box and unfinished)] as $boxed
        | ([$boxed[] | select(.status == "in_progress") | elapsed($f)] | max // 0) as $oldest
        | { l: (if $alive then
                  ([$elapsed[] | [$f.laptop_minutes - ., 0] | max] | add // 0)
                  + $f.laptop_minutes * $waiting
                else null end),
            n: (($elapsed | length) + $waiting),
            s: (if $sprite then
                  [($boxed | length) * ($f.sprite_minutes // 0) - $oldest, 0] | max
                else null end) }
        | reduce range($ahead) as $older (.; place($f))
        | place($f)
        | .pick as $pick
        | ([.lanes[] | select(.lane != $pick.lane) | "\(.lane) about \(.done | round)"] | join(", ")) as $rest
        | if $pick.free then
            {lane: "laptop", reason: "the laptop is awake with no gate job, done in about \($pick.done | round) min"}
          elif ($alive | not) and ($sprite | not) then
            {lane: "hosted", reason: "the laptop did not answer the probe"}
          else
            {lane: $pick.lane,
             reason: "\($pick.lane) finishes first, in about \($pick.done | round) min (\($rest)), with \($ahead) older run(s) placed first"}
          end
      end
  end
| "\(.lane)\t\(.reason)"
'

decide() {
  # stdin: the facts object. stdout: lane, tab, reason.
  local out
  if ! out=$(jq -r "$DECIDE" 2>&1); then
    case "$out" in
      *"unknown lane"*)
        echo "ci-route.sh: CI_ROUTE must be auto, laptop, sprite or hosted" >&2
        return 2
        ;;
    esac
    echo "ci-route.sh: the facts did not parse: $out" >&2
    return 1
  fi
  printf '%s\n' "$out"
}

sprite() {
  # Prints `ready` or `absent`.
  if [ -z "${CI_SPRITE:-}" ] || [ -z "${SPRITES_TOKEN:-}" ]; then
    echo absent
  elif curl -fsS -m 15 -o /dev/null -H "Authorization: Bearer $SPRITES_TOKEN" \
      -H "Sprites-Api-Version: $SPRITES_API_VERSION" \
      "$SPRITES_API/sprites/$CI_SPRITE" 2>/dev/null; then
    echo ready
  else
    echo "::warning title=ci-route::the Sprite $CI_SPRITE did not answer; the pick goes without it" >&2
    echo absent
  fi
}

if [ "${1:-}" = "--decide" ]; then
  decide
  exit $?
fi
if [ "${1:-}" = "--sprite" ]; then
  sprite
  exit $?
fi
[ $# -eq 0 ] || { echo "usage: ci-route.sh | ci-route.sh --decide < facts.json | ci-route.sh --sprite" >&2; exit 2; }

REPO=${GITHUB_REPOSITORY:?ci-route.sh runs inside GitHub Actions}
ME=${GITHUB_RUN_ID:?}
WORKFLOW=ci.yml

settle() {
  # $1 lane, $2 reason.
  echo "lane=$1" >> "$GITHUB_OUTPUT"
  echo "route: $1 -- $2" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
  exit 0
}

fall_back() {
  echo "::warning title=ci-route::$1; the gate takes the hosted lane"
  settle hosted "$1"
}

gather() {
  # The unfinished runs of this workflow, each with its jobs.
  local runs id
  runs=$(gh api "repos/$REPO/actions/workflows/$WORKFLOW/runs?per_page=100" \
    --jq '[.workflow_runs[] | select(.status != "completed") | .id]') || return 1
  for id in $(jq -r '.[]' <<<"$runs"); do
    gh api "repos/$REPO/actions/runs/$id/jobs?per_page=100" \
      --jq "{id: $id, jobs: [.jobs[] | {name, status, labels, started_at}]}" || return 1
  done | jq -s .
}

facts() {
  # $1 the gathered runs, $2 the probe result as JSON (null or a string).
  jq -n --argjson runs "$1" --argjson probe "$2" --arg force "${CI_ROUTE:-auto}" \
    --arg sprite "$SPRITE" --argjson me "$ME" --argjson laptop "$LAPTOP_MINUTES" \
    --argjson box "$SPRITE_MINUTES" \
    --argjson hosted "$HOSTED_MINUTES" --argjson stale "$STALE_MINUTES" \
    '{force: $force, me: $me, now: now, laptop_minutes: $laptop, sprite_minutes: $box,
      hosted_minutes: $hosted, stale_minutes: $stale, probe: $probe, sprite: $sprite, runs: $runs}'
}

probe() {
  # Prints `answered` or `silent`. A probe left unanswered is cancelled, so
  # it never runs later against a laptop that has work to do.
  local nonce="$ME.${GITHUB_RUN_ATTEMPT:-1}" deadline found id state
  gh workflow run "$PROBE_WORKFLOW" --repo "$REPO" --ref "$PROBE_REF" -f nonce="$nonce" >&2 || return 1
  deadline=$(( $(date +%s) + PROBE_WAIT_SECONDS ))
  id=""
  while [ "$(date +%s)" -lt "$deadline" ]; do
    sleep 3
    found=$(gh api "repos/$REPO/actions/workflows/$PROBE_WORKFLOW/runs?event=workflow_dispatch&per_page=30" \
      --jq "[.workflow_runs[] | select(.display_title == \"probe $nonce\")] | first // empty | \"\(.id) \(.status) \(.conclusion)\"") || continue
    [ -n "$found" ] || continue
    read -r id state verdict <<<"$found"
    if [ "$state" = in_progress ] || [ "$verdict" = success ]; then
      echo answered
      return 0
    fi
    [ "$state" != completed ] || break
  done
  [ -z "$id" ] || gh api -X POST "repos/$REPO/actions/runs/$id/cancel" >/dev/null 2>&1 || true
  echo silent
}

SPRITE=absent
pick=$(facts '[]' null | decide) || exit $?
lane=${pick%%$'\t'*}
[ "$lane" = probe ] || settle "$lane" "${pick#*$'\t'}"

SPRITE=$(sprite)
runs=$(gather) || fall_back "the workflow's runs could not be read"
pick=$(facts "$runs" null | decide) || fall_back "the gathered facts could not be decided"
lane=${pick%%$'\t'*}
[ "$lane" = probe ] || settle "$lane" "${pick#*$'\t'}"

answer=$(probe) || fall_back "the probe could not be sent"
pick=$(facts "$runs" "\"$answer\"" | decide) || fall_back "the probed facts could not be decided"
settle "${pick%%$'\t'*}" "${pick#*$'\t'}"
