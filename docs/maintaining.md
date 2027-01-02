# Maintaining these docs

These docs are a specification, not a journal. They should be readable
end-to-end without external context: a fresh reader should be able to
understand the language as it currently is, not as it became.

A few rules for keeping the docs this way as the design evolves.

## Spec, not history

**Describe what the language is, not how it got there.** When a
design changes, edit the spec in place; don't append a "this used to
be X, now it's Y" note. The previous design isn't part of the current
spec.

**Don't presuppose knowledge of earlier drafts.** Phrases like
"the rewrite", "the original projection model", "now resolved", "was
a flag, now it's a sub-phase" all assume the reader knew the previous
version. Edit them out. Future readers shouldn't have to reconstruct
the history to understand the present.

**No status markers in section titles.** "State scoping — RESOLVED"
announces a historical event. The fact that state scoping is settled
is conveyed by the section being in [decisions.md](decisions.md) rather
than [open-questions/](open-questions/); no marker needed.

**Per-game "Notes on the rewrite" blocks are journal entries.**
Delete them when the game gets refactored. If a game's design embodies
a non-obvious decision, the decision belongs in [decisions.md](decisions.md)
or [open-questions/](open-questions/) (whichever applies); the game
block doesn't need to recapitulate it.

## When history earns its place

History stays in the docs only when omitting it would invite
re-litigation of a settled decision. Two patterns where this
applies:

- **An obvious-looking alternative was tried and didn't work.**
  If a future reader would naturally propose approach X without
  knowing X was already attempted and rejected, the docs should
  say so. Example: the knowledge/visibility model in
  [decisions.md](decisions.md) could plausibly be done with a binary
  hidden/public flag; documenting that this was the original approach
  and explaining why projections replaced it prevents the same
  conversation in six months. Keep the history paragraph short,
  focused on the *reason* for the change, not the chronology.

- **A constraint isn't visible from the current spec.** Some
  constraints are negative — "we chose A because B doesn't
  compose with C." A reader looking only at A and seeing B as a
  candidate alternative would need to rediscover the
  incompatibility. Documenting the constraint with a brief
  rationale is forward-facing spec, not journaling.

The test: does the historical note prevent re-litigation, or
does it just document the journey? If the latter, cut it. Where the
rejected alternative lost to an operator ruling, the note is one
sentence naming the ruling's record, and the reasoning lives there
(the next section).

## A ruling's record is its ADR

An operator ruling — a decision the operator made between stated
options, on an issue's `## Ruling` section or on a doctrine change the
operator ordered — has one record in the tree: an Architecture Decision
Record under `docs/adr/`, in the shape its README states. The spec
states the ruled rule in present tense, where the rule belongs, and
cites the record in one sentence (`ADR-NNNN`) where omitting the losing
alternative would invite re-litigation; the record holds the context,
the alternatives, the measurement that decided, and the issue and PR that
hold the act and the counsel. The two never duplicate: the spec never
carries the chronology, and the record never carries the live rule.

Three rules bind an edit that touches a ruled sentence:

- **Cite or supersede.** A change inside what the ruling decided cites
  the record that rules it; a change that reverses or narrows the ruling
  lands a new record and sets the old one's Status line to
  `Superseded by ADR-NNNN`. A ruled sentence edited with neither is the
  drift this rule exists to catch.
- **A record is never edited after it lands**, except its Status line.
  A record found wrong is superseded, not corrected.
- **Not a record:** a plan (it lives on its issue, issue #908); a
  direction-review verdict (its own dated file under
  `docs/superpowers/direction-reviews/`); a lesson (doctrine, or the
  thread's memory); state (the tracker). Every Merge Lane A ruling has
  one.

`tests/test_adr_records.py` holds the shape and resolves every
`ADR-NNNN` written anywhere to a record that exists; whether a record
states its ruling truly is the operator's read at the merge
(`docs/adr/**` is Merge Lane B).

## Names come from the glossary

[glossary.md](glossary.md) is the naming authority: one entry per
concept, one spelling per concept. Prose in these docs — and comments,
docstrings, diagnostics, and issues — uses the glossary's term, in full
and in Title Case (the usage rules in its preamble). A word in its
reserved-words table never appears unqualified. When a change needs a
word the glossary lacks, mint the entry in the same change; when a
change renames or retires a spelling, the glossary entry updates in the
same change. Where current code diverges from the glossary,
[design-notes/glossary-findings.md](design-notes/glossary-findings.md)
records it with evidence — renames are tracker work (epic #204),
when-touched unless an issue rules otherwise; the docs never wait for
code to catch up.

## Open questions vs settled design

**One decision, one file.** The settled spec is the files under
[decisions/](decisions/), one `##` section each with the `###` sub-sections
and bold-lead rulings that bound it, and [decisions.md](decisions.md) is
their generated index. A new decision is a new file `decisions/<slug>.md`
that opens with its `## ` heading and a first sentence stating the decision,
which the index quotes; its slug goes into `decisions/_order.txt` at its
place in reading order. A refinement edits the file that holds the section.
Either way, `python -m tools.decisions_index --write` regenerates the index,
and `tests/test_decisions_index.py` fails on a stale one. A citation keeps
naming the index by quoted title (`decisions.md, "Surface totality"`), and
the title resolves in the file that holds it.

When an open question gets resolved, **move its content from
[open-questions/](open-questions/) to a decision file under
[decisions/](decisions/)**, retitling as needed. The open-question file's title is a useful
starting point for the decisions section heading, though the spec
form often warrants a longer, more descriptive title. Don't leave a
"RESOLVED" stub behind — that's a journal entry. The decisions entry
should read as spec; the question framing from the open-questions
file gets rewritten into the spec voice. Delete the open-questions
file once its content has landed in its decision file, and update
[open-questions/_index.md](open-questions/_index.md) to remove the
entry.

When a settled design is *reopened* (genuinely uncertain again,
not just being refined), move it back to [open-questions/](open-questions/)
with a clear question framing. This should be rare. Most design
refinement is editing the decision's file in place.

## Cross-references

Use relative markdown links between files. Refer to sections by their
heading title rather than position.

**Open-question references use the file slug.** Refer to open questions
as `open-questions/<slug>.md` (e.g.
[open-questions/knowledge-events.md](open-questions/knowledge-events.md))
rather than by tier or ordering. Open questions get added, resolved,
reordered between tiers, and removed; numbering them invites a
renumbering sweep on every change. The slug is stable until the
question is renamed.

When an open question resolves and moves to [decisions.md](decisions.md),
sweep references throughout the docs and point them at the new
decisions section. This conversion is the one cross-reference sweep
that resolving an open question still requires.

## When the corpus changes

Adding a game (a new file in [games/](games/)) often touches the
standard library ([library.md](library.md)) and may surface new open
questions or refine existing design decisions. The game file itself
is forward-facing description of what the game IS in the language. The
*findings* from implementing the game — what it surfaced, what was
hard, what's now blocking — belong in [decisions.md](decisions.md)
(if they led to a decision) or as a new open-questions file (if they
raised a new question), not in the game file.

The game file's job is to be a usable reference for the game.
Findings have their own homes.

### The rulebook twin

A game is two files. `<game>.cardlang` is the game — the corpus is those
files, the adapter registry and every corpus sweep derive from them, and
each one carries the header that makes it readable cold (CLAUDE.md, "A note
on the games"). `<game>.md` is its rulebook: the human exposition beside it,
opening with the variant, the player count, the deck, a link to the
`.cardlang` as the executable spec, and the rules source, and then carrying
what the game file has no room for — the departures from that source, the
scoring tables, the worked examples.

The rules source is one line in the rulebook's opening, spelled
`**Rules source:** <URL>`, where the URL is any document holding a written
copy of the rules: a Pagat page, a publisher's rulebook, an encyclopaedia's
account, a paper. It names the version of the game the `.cardlang` is held
to, so a divergence is a defect against that document ("this file does not
play these rules") rather than against the game's name. The line is a
pointer and claims nothing more: the link between a file and its source
cannot be proven, and whether a game has been read against its source is
recorded on the tracker, not on the line (ADR-0024). Prose qualifying the
source, such as which account on the page or which house variants are
excluded, follows the closing bracket.

The rulebook LINKS to its `.cardlang` rather than repeating the DSL. An
embedded fenced copy is a second copy of the game and drifts from the first
exactly as "Cross-references" above says two copies of any fact do, with the
difference that here both copies compile and neither says which one is the
game. A linking rulebook carries no fenced block, so it joins
`PROSE_ONLY_TWINS` below, and the `cardlang` command refuses it: that command
reads a rulebook only where the rulebook embeds a block, and a game's own
file is what it takes.

### The pins a new game joins

The adapter registry derives from `docs/games/*.cardlang`
(`cardlang/openspiel/registry.py`), so a new file joins every glob-driven
sweep on arrival. What it does not join on arrival are the hand-authored
tables that CLASSIFY a game rather than enumerate one. Each is keyed by the
file's stem or basename, each states a claim about the game that no glob can
derive, and each fails loudly when a game it should classify is absent — so
a new game reddens them rather than going quietly uncovered. The same tables,
and any test that names the game, fire when an existing game's RULES change,
since what each classifies is the game's behavior.

- **The proof module — always.** `tests/openspiel_ready/test_<stem>.py`,
  the stem's hyphens folded to underscores, holding a
  `TestReadiness(ReadinessProofs)` carrying the game's `GameSpec`. Pinned in
  both directions by `test_every_registered_game_has_a_proof_module` and
  `test_no_proof_module_without_a_registered_game`
  (`tests/openspiel_ready/test_coverage.py`), and imported at MODULE SCOPE
  by `test_conformance_bounds.py` and `test_provenance_openings.py` — so an
  absent module is a collection error across both of those grids before any
  named assertion runs, and the red does not name the file to write. Copy
  the smallest sibling, `tests/openspiel_ready/test_spades.py`, and replace
  the short name, the filename, the
  [Outside Judge](glossary/outside-judge.md), and the measured bounds. The
  Outside Judge is a field with no default, so the type checker refuses a
  module that does not choose one, and
  `tests/openspiel_ready/test_outside_judges.py` refuses a game OpenSpiel
  also plays that says no native game does. This whole package
  is skipped without the `openspiel` extra, so its reds are CI's and a core
  install stays green on a game with no proof module.
- **The rules source — always.** The rulebook's `**Rules source:** <URL>`
  line ("The rulebook twin", above), pinned over the `.cardlang` glob by
  `test_every_rulebook_names_its_rules_source`
  (`tests/test_rules_source.py`). A new game's cell is red until its
  rulebook names its source, and a line in any other spelling is refused
  with the spelling to write. It proves a source is named and nothing more.
- **`PROSE_ONLY_TWINS`** (`tests/test_typecheck_corpus.py`) — the rulebook
  twins carrying no fenced block, which the type-check gate therefore cannot
  cover. A linking rulebook joins; a twin that gains a block leaves. The
  check is a bare set comparison, so its red names a stem difference and
  nothing else.
- **`_PRE_MIGRATION`** (`tests/test_ranking_conventions.py`) — for a game
  declaring a `ranking:` CONVENTION: the convention, the deck, and the rank
  order that convention must still expand to.
- **`_DELIBERATE_PARTIAL_OMISSIONS`** (`tests/test_ranking_guard.py`) — for
  a game whose ENUMERATED `ranking:` leaves out ranks its deck holds: the
  omitted set exactly, which is what separates a designed omission from a
  typo.
- **`CHANCE_FREE_CORPUS`** (`tests/test_chance_free.py`) — for a game that
  draws no randomness at all: the claim that it is one, which further proofs
  then take against it.
- **`POSTS_BEFORE_THE_ROUND`** (`tests/test_poker_betting_offers.py`) — for
  a game that `uses poker_betting`: whether its street opens with a forced
  post. Such a game also joins the recorded gap held by
  `test_the_library_procedure_games_are_pinned_as_uncovered`
  (`tests/metamorphic/test_inline.py`), because the library brings
  `betting_street` with it and a source-text splice cannot reach an imported
  body.
- **`_POLICIES`** (`tests/metamorphic/test_inline.py`) — for a game
  declaring a `procedure` of its own: the deterministic chooser policies
  that reach its body. A missing entry raises at module scope.
- **`EPISODES`** (`tests/test_window_state_freshness.py`) — for a game
  running a flag-gated window: its entry vocabulary, its window-scoped
  variables with their idle values, and the complementary persistent set.
  Its membership check is a bare set comparison too.
- **`REFUSALS`** (`tests/openspiel_ready/test_ismcts.py`) — for a game
  OpenSpiel's determinizing solvers cannot yet search: the refusal its
  [Constructed World](glossary/constructed-world.md) raises and the issue
  that removes it. Every other game must resample in that module's corpus
  sweep, so a new game either searches under IS-MCTS on arrival or is
  pinned here by decision; an unpinned refusal fails naming the game, and
  an entry whose game resamples fails naming the entry to drop.
- **`ROUNDS`, `NO_DECISION_OUTSIDE`, `NO_BOOKKEEPING`**
  (`tests/test_offering_round_state_freshness.py`) — for a game running an
  ring (a `turns` ring or a `repeat until` whose turn is one
  `offer`): its windows, each with the sites' vocabularies and the
  round-scoped variables with their idle values, and the complementary
  persistent set — or its membership in one of the two executed boundaries.
  A game in none of the three reddens the same bare set comparison.

## Doc snippet tagging

Every fenced code block in the settled-spec docs — [decisions.md](decisions.md),
[library.md](library.md), [model.md](model.md) — carries an info-string tag on
its opening fence, so `tests/test_doc_snippets.py` can tell DSL from prose and
keep the DSL in lockstep with the language:

- ` ```cardlang ` — a complete game: pipeline-checked verbatim
  (`cardlang.pipeline.check_dsl`).
- ` ```cardlang-fragment <label> ` — a snippet (a rule, a phase, statements, a
  `zones {}` block) that isn't a whole game. The fence carries a **recipe
  label** as its second word; the block is checked by embedding it in a minimal
  game via the wrapper registered under that label
  (`tests/test_doc_snippets.py`, `WRAPPER_RECIPES`). The label rides with the
  block, so moving it or editing prose around it never touches the registry —
  only adding, removing, or renaming a checked fragment does. Every
  `cardlang-fragment` block needs a unique label with a registered recipe.
- ` ```cardlang-bad ` — a complete game the prose shows as a counterexample:
  proven to be *rejected*, verbatim, by the pipeline. Use this only when the
  counterexample is already whole-game shaped, exactly like `cardlang` — a
  fragment checked raw here would "reject" merely for lacking an enclosing
  `game {}`, proving nothing about the mistake it's meant to demonstrate.
- ` ```cardlang-bad-fragment <label> ` — a snippet-shaped counterexample: the
  `cardlang-fragment` treatment for `cardlang-bad`. Wrapped through the recipe
  registered under its label (`WRAPPER_RECIPES`, the same label space as
  `cardlang-fragment`), then proven *rejected*. Because a rejection
  through a broken wrapper — or through a fragment that merely isn't a whole
  game — would prove nothing about the snippet's own content, every
  `cardlang-bad-fragment` block also has a benign filler of the same shape
  in `BAD_FRAGMENT_SMOKE`, proven to *pass* through the identical wrapper
  before the block's own (bad) text is checked against it.
- ` ```text ` (or another accurate non-DSL tag, e.g. ` ```ebnf `) — not DSL;
  the test skips it. Use this for grammar sketches with `<placeholder>`
  tokens, diagrams, and any snippet that describes a proposed or
  not-yet-implemented surface rather than the current one.

A bare fence (no tag) or an unrecognized tag fails the test loudly, naming
the doc file and line — that Owner Guard is what keeps a future edit from adding
an unclassified block by accident. `cardlang.extract.extract_blocks` itself
ignores the info string (it always did — Markdown parsing stays the only
thing that module knows about), so tagging every block does not change how
`docs/games/` or any other consumer of `extract_blocks` behaves.

## The corpus state catalogue (appendix.md)

The state catalogue in [appendix.md](appendix.md) is a stable
reference table, not a living document. It's drawn from the first
five games at the time the state-scoping question was settled. Don't
update it incrementally as games are added; instead, replace it
wholesale when the language changes enough that the catalogue's
design implications need re-examining.
