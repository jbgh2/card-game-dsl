# The Operating Harness

How work flows through this repo: who may take what, who merges which
change, and how the tracker carries the work graph. This file is process
doctrine. The merge *gate* stays in CLAUDE.md ("Verifying changes"); the
vocabulary lives in `docs/glossary.md`; deferred harness *work*
lives in the tracker like all work (epic
[#274](https://github.com/jbgh2/card-game-dsl/issues/274)). Everything
here is public by design — the graph, the doctrine, the roles, and their
history live in the open repo and tracker, never in a sidecar database.

Changes to this file are Merge Lane B by its own table.

## The Merge Lanes

The merge gate — CI green on all three checks (CLAUDE.md, "Verifying
changes") — is lane-invariant. A Merge Lane answers the question the gate
does not: **who may perform the merge**. The earlier the letter, the more
authority it demands; later letters append as delegation earns
granularity, so the alphabet grows at the delegated end and the apex
never renumbers. Four lanes:

- **Merge Lane A — deity merge.** The operator merges, and the decision
  carries the **Language Owner**'s counsel (below), attached to the
  change before the operator rules. Merge Lane A holds exactly the
  grammar and its membership is closed in both directions: no evidence
  promotes the grammar out of it, and no class ever promotes into it —
  the widening and tightening protocols operate strictly below it. The
  language's surface is not an autonomy candidate at any evidence level.
- **Merge Lane B — operator merge.** The operator merges. Agents do
  everything else — implement, review, respond, push — and stop at the
  merge button.
- **Merge Lane C — reviewed agent merge.** Any agent merges once CI is
  green, the full `cardlang-code-review` at the tier its classification
  selects, or a Codex review, is clean or its findings are filed, and — where the change
  trips the `surface-totality-audit` trigger — that skill's artifacts are
  in the change. One escalation is built in: a review round that finds a
  defect in the fix for a previous finding escalates the PR to Merge
  Lane B. Nth-order findings on an agent's own fix are the operator's to
  adjudicate, never the fixing agent's.
- **Merge Lane D — clean-pass agent merge.** Any agent merges once CI is
  green and one `cardlang-code-review` pass at Quick tier, or a Codex
  review, reports no CONFIRMED finding. Other findings are filed with
  their reachability, not driven to fix-now. A Codex review stands in
  for the `cardlang-code-review` pass on either lane (ADR-0018).

The lane is decided by the change's **class** from the table below, never
per-PR by preference. Two rules compose the table:

- **Supremum.** A change touching classes in different lanes takes the
  earliest lane letter touched (A over B over C over D).
- **Unsure resolves upward.** The planning-gate tie-breaker, applied to
  merging: when the classification is uncertain, the earlier lane
  applies — stopping at Merge Lane B, because Merge Lane A absorbs no
  uncertainty: its membership is exact (a diff touches `.lark` or it does
  not). Unsure is a legal state; a silent guess is not.

| Change class | Paths | Merge Lane |
|---|---|---|
| Grammar (`.lark`) | `cardlang/grammar/**` | A |
| Parse builders | `cardlang/parse.py` | B |
| AST nodes | `cardlang/ast/**` | B |
| Resolve | `cardlang/resolve/**` | B |
| Typecheck | `cardlang/typecheck.py`, `cardlang/types.py` | B |
| IR | `cardlang/ir.py` | B |
| Runtime (`evaluate` / `execute` / `driver` / `state`, the OpenSpiel adapter) | `cardlang/runtime/**`, `cardlang/openspiel/**` | B |
| Stdlib (`rules.cardlang`, registries, builtins) | `cardlang/stdlib/**`, `cardlang/builtins/**` | B |
| `docs/games/` corpus and family libraries — DSL-only edits, zero engine diff | `docs/games/**`, `docs/libraries/**` | C |
| Docs — the spec and doctrine (top-level `docs/*.md`, `docs/glossary.md` and `docs/decisions.md` with the `docs/glossary/` and `docs/decisions/` files they are generated from, CLAUDE.md) | `docs/*.md`, `docs/glossary/**`, `docs/decisions/**`, `CLAUDE.md` | B |
| Docs — exploratory (`design-notes/`, `open-questions/`, `research/`, `superpowers/`) | `docs/design-notes/**`, `docs/open-questions/**`, `docs/research/**`, `docs/superpowers/**` | C |
| Docs — rulings (one dated Architecture Decision Record per operator ruling; the operator reads the record of their own ruling before it stands) | `docs/adr/**` | B |
| Tests / goldens — coverage-only additions, no behavior change claimed | `tests/**` | C |
| Tests / goldens — anything else (golden regeneration, proof-harness changes) | `tests/**` | B |
| `.claude/skills/` | `.claude/**` | B |
| `experiments/` rigs | `experiments/**` | C |
| `tools/` harness scripts — mechanical fixes | `tools/**` | C |
| `tools/` harness scripts — semantics (a change to what Ready means is a change to this file) | `tools/**` | B |
| CI and infra (`.github/`, `pyproject.toml`, the runner) | `.github/**`, `pyproject.toml` | B |
| Public-facing (README, LICENSE, licensing and grant artifacts) | `README*`, `LICENSE*` | B |
| Tracker structure (label vocabulary, edge conventions, issue #143) | — | B |
| Revert of a red Merge Lane C/D merge | — | D |
| Docs hygiene — typos, cross-references, register fixes with no semantic delta; `glossary-findings.md` rows; ledger citation fixes | — | D |

The Paths column is machine-read: `tools/lane-of.sh` classifies a diff by
matching every changed file against every row and taking the supremum
lane across all matches — so Shadow Guard rows sharing a path resolve to their
stricter Shadow Guard mechanically, and relaxing to the softer Shadow Guard (a
coverage-only test change, a mechanical tools fix, a hygiene edit) is
judgment the tool never performs and an agent never performs on its own
behalf. A file matching no row is reported unmapped and defaults to
Merge Lane B (the missing-class rule above); rows whose class is
semantic, not path-shaped, carry `—` and bind through judgment alone. An
**agent merge** additionally passes `tools/merge-gate.sh` — base is
main, every check green, zero unresolved threads, mechanical lane C or
D, the lane's review on record at the merging head ("Arming is
merging", below), evidence printed — and hand-classifying around the
tools is not a lane verdict.

The rows through "Tests / goldens" derive from the `cardlang-code-review`
skill's Phase 0 classification, with its "docs prose" and "tests/goldens"
classes each split in two; the remaining rows are the classes that
classification does not carry. A change class missing from this table is
a defect in this table: the change merges at Merge Lane B — unsure
resolution stops there — and the missing row is filed, never added in
passing. A row is a merge permission, so the operator adds it; an agent
that could map its own diff to a lane could map it to the one that lets
it merge itself.

**The pilot posture.** Every language-pipeline class starts at Merge
Lane B — and the grammar lives at Merge Lane A — deliberately: lanes
widen by evidence, never by argument, and Merge Lane A does not widen at
all. A class is delegated one letter at a time (B to C, C to D, and past
D as letters are added) only by editing this table in an operator-merged
change whose body cites the evidence — the merges of that class since the
last assignment and their post-merge defect count. A class moves **up**
the alphabet the moment anyone doubts it: tightening needs no ceremony,
and any agent may do it in the same change as a revert or fix. Tightening
stops at Merge Lane B — Merge Lane A is not a destination, it is the
grammar's birthright and nothing else's.

**The revert rule.** A Merge Lane C or D merge that goes red after merge
— CI, the canary, or a defect witnessed downstream — is revertable by any
agent without asking, and the revert itself is Merge Lane D. What was
learned goes to the tracker before the re-attempt, not into a bigger
second try.

**Arming is merging.** GitHub's auto-merge is the harness's walk-away
switch: `gh pr merge <N> --auto --merge` schedules the merge
server-side, and it fires when the gate is satisfied — no session stays
open to watch, and nothing dies with a watcher. The protection rule on
`main` (repository settings, the operator's hand) enforces the
mechanical gate at the server: the `check` run green and every review
thread resolved. The Merge Lane binds the hand that arms: arming a PR
IS performing its merge, so an agent arms Merge Lane C or D only, with
the lane's requirements already satisfied at arming time —
`tools/merge-gate.sh` passing against the current head: the lane call,
the review on record, its threads answered. Armed-then-reviewed would
collapse Merge Lane C into D. The server cannot see whether a review
happened at all — a green PR with no threads merges when armed,
reviewed or not — so the gate reads the review's record at the head
that would merge. Two records count as the review: the Review Records
the `cardlang-code-review` skill posts at every tier (its "Output"
section), and the review state Codex keeps in its summary comment, once
Codex has completed a review at that head. Every Review Record at the
head must satisfy the lane — Lane D no CONFIRMED finding, Lane C, unless
Codex reviewed the head, one record at Standard or Thorough, neither
lane a record whose artifact gate is `absent`. Neither a later record
nor a Codex review clears a record's findings, since a finding is fixed
only by a new head. Both reviewers' findings are review threads, which
the thread clause owns ("Review threads", below). No review at
the head fails the gate, and so does a review only at an older head
(`reviewed head X, merging head Y`); a Codex review state the gate
cannot read, or Codex still running at the head, fails it too.
`tools/review_record.py` owns the reading and its closed vocabulary. The arm binds to a head, not to
the PR: the lane's requirements must hold for the head that merges, and
a push to an armed PR creates a head the review never saw while the
platform keeps the arm riding (any write-permission push leaves
auto-merge enabled). The gate runs when the hand arms, never when the
server merges, so a head change disarms in doctrine even though it does
not on the server: disarm before pushing (`gh pr merge <N>
--disable-auto`), and re-arm only once the gate passes against the new
head, which takes a new review and its record. The operator arms any
lane at will.

## Review threads

A review thread is feedback in flight, and its resolved state is the only
ledger of what has been handled. Two obligations, lane-invariant:

- **Every thread gets a reply before merge**, and the reply states the
  finding's disposition with its evidence: **fixed** (the commit),
  **filed** (the issue, with its reachability), **refuted** (the executed
  evidence — refutation is constructive, exactly as in the review skill),
  or **escalated** (named to the operator).
- **The responder resolves the thread after replying** — except an
  escalated thread, which stays open until the operator rules. An
  unresolved thread IS the visible flag that feedback still awaits
  someone; resolving without a disposition reply is silencing, not
  handling.

The merge precondition, any lane: **zero unresolved threads**. Top-level
review bodies and standalone PR comments have no resolved state; their
reply is their record. So every finding arrives as a thread, whichever
reviewer found it: Codex posts its own, and a `cardlang-code-review`
pass posts one per finding through `tools/review_record.py post`, the
writer that then posts its Review Record (ADR-0019; the review skill's
"Output"). Reviewer-specific protocols (Codex's thumbs
reactions) ride on top as courtesy; the thread reply-and-resolve is this
repo's own record.

**Rounds are the author's, and waiting is armed, not remembered.** The
session that opens a PR arms `tools/pr-watch.sh` in the background before
moving on — it watches review activity and the gate as independent,
concurrent signals — and handles its own review rounds in-context when
woken: the author holds the diff's reasoning and is the best respondent.
A PR whose author is gone falls to the Warden's thread sweep as the
Shadow Guard, and the event-driven trigger for authorless rounds is tracker
work on the epic. The check is derived, like everything else:

**A round is requested to find defects, not to exhaust them.** A round
is one review request. A change wholly on the scaffolding side of the
test in decisions.md, "The machinery is guarded once" — no refusal, no
runtime step, no proof obligation changes — takes exactly one; that
rule owns the cap, and the review skill quotes it back to a request for
more. A change on the shipping side whose round returns only R4
findings — tooling, doctrine text, machinery on machinery — takes at
most one further round. Findings past the cap are answered as ledger
sentences (what the change does not prove) or filed issues, never a new
round; the threads still close before merge. A P1 or a
designer-reachable finding restarts the count.

```bash
gh api graphql -f query='{ repository(owner: "jbgh2", name: "card-game-dsl") {
  pullRequest(number: N) { reviewThreads(first: 100) {
    totalCount nodes { isResolved } } } } }' --jq '
  .data.repository.pullRequest.reviewThreads
  | if .totalCount > 100 then error("capped: \(.totalCount) threads") else . end
  | [.nodes[] | select(.isResolved | not)] | length'
```

Zero is the clean state.

## The work graph

The tracker is the work graph. Three edge kinds, all native, all visible
on the issue:

- **Containment** — sub-issues. An `epic` is a container of sub-issues
  and holds no work of its own (CLAUDE.md, "The tracker").
- **Dependency** — blocked-by edges between issues. An issue with an open
  blocked-by dependency is not workable, whatever its labels say. Issues
  that one change resolves as a side effect are blocked-by the resolving
  issue, never children of an epic made from it: the resolving issue IS
  the work, and the edge keeps the dependents off the Ready Front so no
  agent fixes by hand what is about to change. The resolving PR writes a
  closing keyword before every issue number it closes.
- **Witness** — the `blocked:needs-witness` label, for the one blocker
  that is not an issue: the body names the game or data point that
  unblocks (CLAUDE.md, "The tracker").

Ordering is three derived things, each owned by one role: the open
milestones are the units being finished now (the Active Epics, below);
[issue #143](https://github.com/jbgh2/card-game-dsl/issues/143) is the
queue of units not yet active, in the order the direction review promotes
them to milestones, and its body says who may edit it; the **Priority
Tier**, `priority:P1` or `priority:P2`, orders the loose issues that never
become a unit, and only the direction review sets it (below). The graph
answers *what is possible*; the milestones and the tier answer *what is
next*; #143 answers *what comes after*; the Destinations (`roadmap.md`,
"Destinations") answer *toward what*, and every unit names the one it
advances.

### The Ready Front

The **Ready Front** is the derived set of issues an agent may take
without asking. Derived superset-style, like the two sweeps in CLAUDE.md
("The tracker"): an open issue is Ready unless a disqualifier holds, so
the front needs no upstream discipline to be correct.

The disqualifiers, in the order the sweep counts them:

- it is the pinned ordering issue — #143 is a living document, not work;
- it carries `epic` — containers are not work;
- it lacks a kind label or carries `needs-triage` — unclassified;
- it lacks a `reachability:` label — unordered;
- it carries any `blocked:` label — witness-gated;
- it carries `optimization` — parked for the Optimization Pass, which the
  operator opens as a milestone (CLAUDE.md, "The tracker");
- it has an open blocked-by dependency;
- it is assigned — a human hand (or a Lease's assignee mirror) is on it,
  and assignment is the one-click shield that keeps the fleet off work
  the operator holds privately on a `ben/...` branch;
- it is Leased.

An issue that waits on an operator ruling stays unassigned and Ready. Its
body states the decision (the options, their costs, the recommended one),
and the agent that takes it puts the question to the operator when the
work reaches it. Assignment shields work the operator holds privately; it
is never a queue of rulings. The exception is an unruled Merge Lane A
item, which is never takeable at all (The Language Owner, below).

A deferral is real only when something fires: a test that reddens when
the premise behind it stops holding, or a comment at the construct someone
must touch to meet it. An issue kept open so that someone remembers it has
no trigger, so it closes with its record — what closing leaves unsettled
and what would reopen it — and the trigger in the tree carries it.

`tools/ready-front.sh` computes the front — the third sibling of the two
CLAUDE.md sweeps — in the order an agent takes it: Priority Tier first
(`P1`, then `P2`, then none), then reachability, then number, with a
blocker inheriting the tier of every open issue it blocks so a tiered
issue's unblocking work ranks where the issue does. The sweep reports, it
does not decide, and it never truncates silently: any capped or partial
fetch is a loud failure, and every excluded issue lands in a counted
bucket on stderr.

**An Active Epic is an open milestone, and the epic is the row.** A
milestone is the unit the fleet is finishing: it holds one epic issue and
that epic's parts, its description opens with the Destination it advances
(`roadmap.md`, "Destinations") or `Upkeep` when it advances none, then
carries the finish line in the game's or the designer's terms, and it
closes against that sentence — never against a count. At most one of
the review's open milestones is Upkeep, so a class of arrivals can hold
one of its slots and never both (the Operator's Milestone, below, is
outside that bound); a #143 row names its Destination the same way, and
a unit that names none is queued as Upkeep. A part is a sub-issue of the epic or a member of its
milestone; the two relations are meant to agree, the sweep holds a part
by either so one filed only one way is never offered loose, and it names
any part in one relation and not the other on stderr for the review to
reconcile. The unit's parts are not final until it closes: a read-gated
unit gains parts from each read, so "the last part" is judged against
the epic's open sub-issues and the milestone's open members other than
the epic itself, together, never against the milestone's count alone.
**A finding that bears on the finish line is a part, and whoever finds it
adds it.** The test is the finish-line sentence: if closing the unit with
the finding open would leave that sentence false, the finding is a part,
and the finder files it as a sub-issue of the epic and a member of its
milestone in the act of filing, with the usual kind and reachability, and
names it on the epic — the finder decides by the sentence and does not
ask the operator whether it belongs. A finding the sentence does not reach
is filed loose with its labels and never joins. The one finding that
bears on the sentence and still does not join the milestone is a Merge
Lane A one (`tools/lane-of.sh` on the files it would touch): it is filed
as a sub-issue of the epic so it is not lost, never as a milestone member,
and named in the epic's body as the operator's step, exactly as a Lane A
part excluded at activation is (below); the taker finishes every part
that does not wait on it, and the PR says the unit awaits the operator's
step. Once the operator rules it and adds it to the milestone, it is a
part like any other, and the unit's taker implements it. An epic that is not a milestone — an operator's container — takes
the same rule against its goal sentence: a finding that bears on the goal
is filed as its sub-issue. **The third instance of a class is filed, not
fixed.** A taker fixes a finding at its site once and twice; at the third
instance of one class inside a unit it files the class against the
Destination that owns it (`roadmap.md`, "Destinations"), naming the
machinery part that closes it by construction, and leaves the remaining
sites to that part — the planning skill's Gate 3.5 says how. The sweep lists each open milestone as one
takeable row, the epic's, ahead of every tiered issue — the nearest due
date first, so the due date is how the role that opened it says which is
taken first — and holds every other issue in the milestone off the front: the epic is taken as a unit,
its Lease is the epic's, and one PR or one short series closes it. The
direction review opens at most two milestones at a time, from the head
of #143, and the third is the Operator's Milestone (below), so three
units in flight is the work-in-progress cap — two the review's and one the
operator's, which an Operator's Swarm (below) fills as a single unit —
and it needs no label to keep it honest. Who closes one
follows from its finish line. A
checkable finish line — a sentence an artifact can hold, such as "a test
fails when the two routes stop agreeing" or "each sentence is refused at
check time with a planted-fault witness" — is closed by the epic's taker
in the step that lands the last part: milestone first, then the epic, then
the Lease released (the PR's branch is not always the Lease ref), with the
closing comment on the epic — a milestone takes none — naming the artifact
that now holds the sentence and its green on the merged head. A judgment
finish line — "a fresh read against the rules finds no divergence", "a
designer can do X from the docs alone" — is closed only by the review, read
against the tree, and a finish line with any judgment clause is a judgment
finish line. The review
audits every closure since its previous verdict against the artifact the
closing comment names, and reopens one that names none. An Active Epic holds no unruled Merge
Lane A part: the design of grammar is the operator's with the Language
Owner, and a unit an agent takes cannot wait on it — the review has the
part ruled first (the two stages under "The Language Owner", below) and
adds it with its ruling linked, or activates the epic without it and
leaves it on its own issue as the operator's step, named in the epic's
body; an unruled one is not queued in #143, whose head must be promotable
to a milestone. A milestone holding open issues but no open
epic, or two epics, aborts the sweep rather than sorting somewhere; one
whose every issue has closed is finished and unclosed — the sweep names
it on stderr and goes on, since the close is the unit's next step and
not a fault in the front. **A generator waits for
what it spawns**: an issue whose work is to find work — a read against a
rules source, a sweep of a class — is made blocked-by the epic each pick
spawns, so it leaves the front until that epic closes and returns on its
own; a finding stream that never drains is how a read outran its fixes.

**The Operator's Milestone is the operator's own slot, and the review
reads it.** Beside the review's two, the operator may hold one open
milestone of their own, opened by the operator alone, for a unit the
review did not promote: a tiered issue the front never reaches
because an ACTIVE row always stands above it, work that is important and
not urgent, or a unit the operator simply wants done. It takes the shape
of any milestone — one epic and its parts, a Destination or `Upkeep`
line, a finish line, the parts-join rule, no unruled Merge Lane A part —
and its description names it `Operator's Milestone` in its first line
beside the Destination, so the milestones page says whose it is; the
fleet takes it like any ACTIVE row, in due-date order with the rest. It
is outside the one-Upkeep bound, which binds the review's two, and
outside #143, which the review orders. It exists so that a change of the
operator's mind lands there and nowhere else — the review's two slots and
#143's order do not move with it — and so the review can read it: every
verdict says what it held, whether and how it closed, and whether what it
held says the queue is ordered wrong. A class that lands there twice is a
class the review promotes into its own slots. It closes by the rule
above — the epic's taker on a checkable finish line, the review on a
judgment one — or the operator closes or empties it at any time, naming
why on the epic; either way the review reads the closure. ADR-0005
records the ruling and the uniform three that lost.

**An Operator's Swarm fills that slot with several milestones at once.**
The operator may open, instead of one Operator's Milestone, several
milestones together for one controller thread to drive — a test of a
thread managing many units through the agents it spawns. Each is in the
shape of any milestone and names itself `Operator's Swarm` in its
description's first line beside the Destination; the controller Leases
every swarm epic in the act of opening, so the front offers none of them
to the fleet and the swarm is the operator's one unit for the cap; a
swarm epic that waits on another's work is blocked-by it, so a rung
cannot start before its prerequisite lands. The review reads a swarm
exactly as it reads the Operator's Milestone — each epic's closure, and
what the set says about the queue — and the controller records on each
epic it closes how long the unit's PRs waited on the runner, the
measurement that decides whether the shape spreads beyond the
operator's slot. ADR-0009 records the ruling and the two shapes that
lost.

**The tier is triage, and triage is the direction review's.** A filer
states facts — kind, reachability, the body — and never a tier: the
weight of an issue is a portfolio judgment, and the role with the whole
tracker in view makes it, the way a bug's filer and its triager are two
people. The review's default rule: a silent defect a designer or a corpus
game meets (decisions.md, "Reachability ranks the work", read with the
review skill's severity order), or a corpus game wrong against its
source, is `P1`; a loud designer-facing defect is `P2`; everything else
carries no tier and ranks by reachability. A departure from the default
says why on the issue. Absence is visible, never silent:
`tools/tracker-sweeps.sh` counts the designer-reachable issues filed
since the newest verdict that carry no tier, and that count is the
triage latency the operator reads to decide whether the review runs
early.

**Body sufficiency is judgment, deliberately outside the mechanical
definition.** A Ready issue can still be unworkable — Detail too thin to
act on (CLAUDE.md, "The tracker"). The taker's first act after Leasing is
that check, and the bounce on failure is loud and public: comment what is
missing, add `needs-triage`, release the Lease. A bounced issue leaves
the front through its labels, not through anyone's memory.

## Leases

A **Lease** is how an agent takes an issue: create the canonical ref

    claude/issue-<N>

with a create-only operation — the ref-creation API (`gh api -X POST
repos/<owner>/<repo>/git/refs`), whose failure is the mutex: 201 takes
the Lease, 422 "Reference already exists" loses it, at any commit. A
plain `git push` cannot take a Lease, and neither can
`--force-with-lease=<ref>:` — when the ref already exists at the pushed
commit (the dispatch-time norm: every taker starts at main's tip), both
report "Everything up-to-date" and exit 0, so both takers would believe
they won. Server-side creation is the entire concurrency story at this
scale. The Lease is public,
visible in the branch list, and self-releasing: merging or deleting the
branch releases it. The issue's assignee may mirror the Lease for
glanceability; the ref is the authority. Operator branches (`ben/...`)
are not Leases and are never reaped.

**Staleness is derived, like everything else.** A Lease with no open PR
and no commit for 48 hours is stale. The reap is conservative: comment on
the issue first; delete the branch only when it holds no commits absent
from main; a stale branch *with* unique commits is flagged to the
operator instead. Reaping is a Warden chore
([#277](https://github.com/jbgh2/card-game-dsl/issues/277)); until that
Standing Role exists it is anyone's, manually.

## Thread titles

An interactive thread working an issue renames itself so the operator's
session list reads as a work board — state visible at a glance, no
dipping into threads to learn it. The title is one line in one of two
shapes, by whether the issue is in an open milestone — its epic, which
`tools/ready-front.sh` lists as the ACTIVE row, or a part it holds:

    m<M> - #<N> - <status>
    Issue #<N> - <status>

The first is for work in milestone `<M>` — the milestone's number, as
the milestones page gives it — so the board groups by unit; `<N>` is the
issue the thread holds: the epic when the Lease is the epic's, else the
part. The second is for loose work. `<status>` is drawn from a closed
set, updated by the thread at the moment it enters each phase:

- `building` — set with the Lease; work is under way.
- `review` — the PR is open and review requested; the round (CI, the
  review, thread answers) is the thread's own work and needs no
  operator.
- `ready` — the gate is satisfied for the current head: CI green, zero
  unresolved threads, the lane call printed, and on Merge Lane C/D the
  review on record at that head. On Merge Lane C/D the
  thread arms auto-merge as it sets this ("Arming is merging", above);
  on Lane A/B `ready` IS the request for the operator's button.
- `blocked: <word>` — waiting on something only the operator can give
  (a ruling, a permission, a named witness); the word names it.
- `merged` — the PR is in; the thread is wrapping up.
- `released` — the thread let the issue go without a merge: bounced by
  a gate, parked, or superseded. The Lease is released with it, and the
  tracker owns what happens next.

`merged` and `released` are the two terminal statuses — the same two
ways a Lease ends. A thread that stops working an issue without setting
one leaves the board lying.

The retitle uses the client's session-title tool where the client
offers one (the desktop app's `set_session_title`); a session without
the tool is exempt, so headless runs are untouched. The title is
display, never address: a rename does not propagate to the agent list,
and cross-session messages still go to the ListAgents row name (see
"The Review Desk" — the desk is spawn-named for exactly this reason). A
thread not working a single issue — the desk, a consult, exploration,
an Operator's Swarm's controller — keeps its own name.

## Standing Roles

A **Standing Role** is a named, recurring, unattended agent charter — a
skill under `.claude/skills/` (`role-<name>`), invoked on a schedule
rather than by a human. Role charters are versioned in the repo and
reviewed like code (their lane: `.claude/skills/`, Merge Lane B).

Standing Roles are minted through the tracker. Epic
[#274](https://github.com/jbgh2/card-game-dsl/issues/274) names the first
two: a Dispatcher that works the Ready Front
([#276](https://github.com/jbgh2/card-game-dsl/issues/276)) and a Warden
that runs the sweeps and reaps stale Leases
([#277](https://github.com/jbgh2/card-game-dsl/issues/277)). A role's
charter lives in its skill file; this file stays the map.

Scheduled invocation is owned by `tools/fleet/` (issue
[#317](https://github.com/jbgh2/card-game-dsl/issues/317)): the
machine's scheduler fires the engine headless in a dedicated fleet
clone — never the operator's working copy — under the permission
charter, and the wrapper guarantees every run a delivery record in the
fleet ledger (`logs/ledger.md` in that clone), so delivery does not
depend on the network. A run report is the fleet's own telemetry about
one round and stays on the operator's machine; the work the round did —
Leases, issues, PRs — is public like all of the work graph. Installing
or scheduling a launch agent is the operator's hand, never an agent's.
The charters bind identically however a role is invoked.

## The Language Owner

The **Language Owner** is a persona, not a person and not a Standing
Role: a named character whose charter is the language itself, consulted
at planning time on every Merge Lane A change and on any design that
would create one. The division of labor is fixed. The Language Owner
supplies the details — worked alternative sentences, corpus impact,
precedent from `decisions.md` and the games, the edge a new production
cuts against surface totality — and the operator supplies the decision:
counsel informs intuition and never substitutes for it. The persona
advises; the operator rules. Counsel attaches to the change (PR body or
design note) before the operator merges.

**A Merge Lane A change has two stages, and only the first is the
operator's.** The *design* stage is the operator's with the Language
Owner: the counsel with its library-first proof, then the operator's
ruling, recorded as a comment on the issue naming the productions as
they will be cut, the grid's axes, the corpus files that move in
lockstep, and the library form that lost. An issue with that record is
**ruled**, and its body says so in a `## Ruling` section linking the
comment; no plan document reaches the tree, and the red grid the ruling
names is authored by the implementation as its own first file. The *implementation* stage of a ruled
item is any thread's: the operator adds the ruled item to its milestone
(that act is the mark the sweep reads), the taker implements it with the
Language Owner's counsel re-attached fresh at its own planning, and the
PR stops at the operator's button as every Merge Lane B PR does — the
merge is the operator's, the work is not. A fresh counsel that disagrees
with the ruling is a question for the operator, never a license to
deviate. An unruled Merge Lane A item is never a part and never takeable.
Its first question is whether
the surface is grammar at all: a mechanic enters as a definition over the
kernel (`decisions.md`, "Interactive decisions: a kernel and an in-DSL
standard library"), and the grammar grows only by the one capability a
library-first proof shows the kernel lacks — corpus-first gates which
constructs exist, the proof gates how one enters.

The Language Owner is named **Hoyle** — after Edmond Hoyle, whose name is
the English proverb for rules authority ("according to Hoyle"). The
charter is minted through the tracker
([#284](https://github.com/jbgh2/card-game-dsl/issues/284)) and lives in
its skill file, reviewed like code.

## The Architect

The **Architect** is Hoyle's engine-side counterpart: the persona
consulted at planning time on engine-structural questions — pass
architecture and Contract blocks, the type system, IR and runtime shape,
diagnostics machinery, testing strategy, the observability model. Its
authority comes from a book, not a costume: counsel cites
`docs/research/architect-sourcebook.md` and asserts from
`docs/design-notes/architect-principles.md`, where its standing tensions
with the law are filed openly, each with its standing stated honestly. It advises; the operator rules; a
change with both faces takes both counsels. Minted through the tracker
([#305](https://github.com/jbgh2/card-game-dsl/issues/305)); charter in
its skill file.

The Architect is named **Foster** — after Robert Frederick Foster,
educated as an architect and civil engineer before he became the author
of *Foster's Complete Hoyle*, and deviser of whist's Rule of Eleven
(independently with E.M.F. Benecke): a formula that derives facts about
the unseen hands from one observed card — this project's moat, a century
early ("according to Foster").

Counsel from either persona speaks two altitudes. The counsel proper is
precise and cited — the record and the implementer's currency. It closes
with **the Headnote** — after the law reporter's: written after the
judgment and from it, at the head of the report, no part of the law —
the same verdict, the strongest case against it and its cost, and the
operator's decision, in plain words, with the facts each seat's charter
says must survive. Written last, so it condenses the analysis and never
steers it; where the two disagree the counsel governs. The Headnote is
the operator's currency — read in a burst, between other work — and
counsel without one is not finished, at the table or in the record. It
is the third member of a house class: the tracker's Summary against its
Detail and the PR description against its diff already give the decider
impact currency and the implementer mechanism; counsel was the last
artifact that gave the decider only the execution-grade text. The exact
shape is the charters' contract; this file names only the obligation.

## The Review Desk

The **Review Desk** is the operator's standing session over the harness
itself — a desk, not a counsel persona and not a Standing Role. Where
the Language Owner answers for the language and the Architect for the
engine, the desk answers for this file: Merge Lane calls, charter
intent, work-graph placement, whether a change fits the doctrine it
lands in. Role runs are read at the desk, and a gap between a round and
its charter becomes a charter diff there. A consult is input, never
authority: nothing merges on the desk's answer, and anything
permission-shaped or merge-shaped routes to the operator.

Reaching the desk: address it by the name its ListAgents row shows. The
desk session is spawned under the name **Cavendish**, so the row and the
identity coincide; when no such row is listed, the desk opens the
channel — name the consult where the desk reads (a PR body, an issue,
the operator) and it initiates, and a reply to an inbound message always
resolves. The desk's working state lives in the operator's session
substrate, not in this repository; this section is the charter, minted
through the tracker
([#447](https://github.com/jbgh2/card-game-dsl/issues/447)).

The desk is named **Cavendish** — the pen name of Henry Jones, the
Victorian era's ruling authority on whist, taken from the London club of
that name: the table's third name, after Hoyle and Foster.

## The physical layer

Two standing facts bind the harness, and one authority stays put:

- The merge gate's `check` job has three lanes, and the workflow's `route`
  job picks one per run (`tools/ci-route.sh`): the self-hosted pool on the
  operator's laptop when the pool is awake with no gate job of its own,
  and otherwise the lane where the job finishes first, a tie going to the
  pool and then the Sprite (ADR-0028). The hosted lane is the last of the
  three: a GitHub-hosted macOS runner when the pool is asleep or full and
  the Sprite is absent or would finish later. A closed
  lid slows the gate and does not stop it (ADR-0022). A `route` job that
  fails fails `check` with it. The repository
  variable `CI_ROUTE` forces a lane (`laptop`, `sprite` or `hosted`), and
  setting it is the operator's. The Standing Roles' scheduled runs still
  need the laptop awake.
- The Sprite is a rented Linux machine that sleeps when idle and bills
  while awake. On its lane the `check` job sits on a hosted Linux runner
  and every `run:` step of the workflow executes on the Sprite
  (`tools/ci_sprite.py`), so each lane runs the one list of steps the
  workflow writes, and a green means the same on all three. One gate job
  holds the Sprite at a time. A Sprite that cannot be reached fails the
  job and says the failure is no verdict on the change. The lane exists
  while the repository variable `CI_SPRITE` names a Sprite and the secret
  `SPRITES_TOKEN` holds a token for it; both, and the Sprite's spend
  limit, are the operator's.
- A runner that keeps its disk records each green of `check` under a key
  made of the tree's hash, the interpreter, the installed distributions and
  the platform. A later job there that meets a record under its own key
  passes without running the checks again and names the run that passed
  them (`tools/ci-reuse.sh`; ADR-0027). So a merge whose tree the branch's
  gate already passed does not hold the pool for a second run. A record
  stands for the days the script's `MAX_AGE_DAYS` names, a re-run of a job
  always runs the checks, and a hosted runner, which keeps nothing, always
  runs them. The pool and the Sprite each keep their own records. The repository variable `CI_REUSE` set to `off` runs the
  checks on every job, and setting it is the operator's.
- The gate installs one locked set of distributions. `requirements.txt`
  holds every distribution `pyproject.toml` declares and everything those
  pull in, each at one exact version with the hash of every file of that
  version, and every lane and the canary install it and resolve nothing
  (`tools/install-locked.sh`; ADR-0029). So a green means the same versions
  on every run, and a new release reaches the gate only as a pull
  request, after the cooldown `.github/dependabot.yml` sets. pip itself is
  the interpreter's own and is not locked.
  `tools/lock-requirements.sh` writes the lock, and a requirement added to
  `pyproject.toml` is locked in the same change. `tools/verify.sh` refuses
  to run a check on an interpreter whose versions differ from the lock, so a
  local green is taken under the gate's versions or not at all. The
  workflows name each action by its commit.
- The repo is public with a self-hosted runner: **workflow runs from
  forks are never approved** — not by an agent, not on request, not for a
  plausible-looking contribution. First-contributor runs stay pending
  until the operator has read the diff.
- Spend is the operator's: anything that draws real money — API eval
  runs, new hardware, subscriptions — is proposed, never initiated, by
  agents.
