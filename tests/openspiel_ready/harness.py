"""The OpenSpiel-readiness proof machinery (SP1 spec, "The proof").

Every fully-kernel game gets the same proofs, one test module per game
(`test_<game>.py` in this package, kept total against the adapter's registry
by `test_coverage.py`):

1. pyspiel API conformance (random_sim_test, or a bounded random API walk for
   games whose full sim is prohibitively long — see
   `GameSpec.conformance_steps`).
2. INDISTINGUISHABILITY: two worlds differing only in cards hidden from P
   yield byte-identical information states for P — and offer P identical
   legal actions, rendering to identical text (legal-action agreement).
   Every recorded pick before the pause whose decider has seen neither
   swapped card is held to the same agreement: the same seat asked, the
   same legal actions offered (`replay_pair`). Run over the `SWAP_SEEDS`
   manifest, several replaying pairs per seed.
3. Soundness converse: perturbing what P CAN see changes P's state — the
   replay-level own-hand probe plus the per-visible-fact matrix enumerated
   from the zone declarations (partition.check_visible_facts).
4. Perfect recall: each player's observation log is append-only along a game.
5. Seed/undrawn-randomness non-observability: reseeding the generator and
   permuting all-hidden stocks leaves every information state byte-identical
   (a structural pin — it bites only if rendering ever couples to the
   generator or to hidden-stock order).
6. Adapter agreement: the registered pyspiel game renders the same partition
   the DSL-level proofs certify — current player, legal actions, their
   rendered text, and every information state; a game whose spec sets
   `adapter_terminal_steps` walks its greedy line to the end and asserts the
   terminal returns agree too.

Passing runs record their coverage (partition.RECORDS; see conftest.py);
failing checks report their witness — the perturbed fact and the
information-state fragment that wrongly agrees or differs.

A game module declares its harness configuration as a `GameSpec` on a
`TestReadiness(ReadinessProofs)` subclass. Per-game rationale — depths,
hidden zones, driving-policy quirks — lives in that module, next to the
game's dedicated observational tests.
"""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Callable
from dataclasses import dataclass, fields, is_dataclass
from functools import cache
from pathlib import Path
from typing import Any, ClassVar, Literal

import pytest

pyspiel = pytest.importorskip("pyspiel")

from cardlang.runtime.observe import ObservationEvent, WasEvent
import cardlang.openspiel.game as ogame  # registers on import
from cardlang.openspiel.infostate import (
    SeatView,
    derive,
    information_state,
    render_information_state,
)
from cardlang.openspiel.replay import (
    DecisionNode,
    HistoryMismatch,
    RecordedPick,
    TerminalNode,
    chance_free,
    load,
    returns_for,
    run,
)
from cardlang.play.view import render_view
from cardlang.runtime.values import Card
from cardlang.runtime.chooser import sequential_decisions
from cardlang.runtime.driver import EndedBy, play_game

from .partition import (
    all_hidden,
    check_visible_facts,
    first_divergence,
    format_failures,
    record,
    zone_instances,
)

GAMES_DIR = Path(__file__).resolve().parent.parent.parent / "docs" / "games"


def _instance_key(rs: Any, family: str, raw: str) -> Any:
    """The live instance key matching a rendered label part (`captured[2]` ->
    the seat 2, whatever type the family is keyed by)."""
    for key in rs.zones.families[family]:
        if str(key) == raw:
            return key
    raise AssertionError(f"no instance {raw!r} of family {family!r}")


def _instance_labels(rs: Any, zones: tuple[str, ...]) -> list[str]:
    """Each declared provenance zone as concrete instance labels: a single
    zone is itself, a family becomes one label per live instance."""
    out: list[str] = []
    for name in zones:
        if rs.zones.is_family(name):
            out.extend(f"{name}[{key}]" for key in sorted(rs.zones.families[name]))
        else:
            out.append(name)
    return out


@cache
def _checked_game_nodes(path: str) -> tuple[object, ...]:
    """Every node of a corpus game's CHECKED AST — post-resolve, so a
    `NameRef`'s `ref_kind` is the classification the resolver stamped rather
    than something this walk re-derives. Cached: the specs ask repeatedly and
    checking a game is pure."""
    from cardlang.pipeline import check_dsl
    from cardlang.resolve import _walk

    game = check_dsl(Path(path).read_text(), Path(path).name)
    return tuple(_walk(game))

# (short_name, filename), deterministic order — the registry the per-game
# modules must cover (test_coverage.py).
REGISTERED_GAMES = sorted(ogame.GAMES.items())


# The swap proof's COVERAGE MANIFEST: the seeds every game's indistinguishability
# check runs at. Five rather than one because a single seed fixes one deal, one
# greedy line and one pause player, and none of those is the property — a leak
# that only opens when a particular seat holds a particular shape would sit
# under a one-seed proof indefinitely.
#
# Uniform across the corpus, and that is a measured claim, not an assumption:
# the swap geometry has hard preconditions (a 2-player game needs its depth
# pause to coincide with the first decider; every game needs a swappable pair
# that replays legally), and most seeds fail one of them for some game. These
# five are the first that clear EVERY game running this proof, and seeds 3 and 5
# additionally clear Cheat's constructive certificate, which uses the same
# manifest. A per-game override was the alternative and was rejected: it would
# let one game quietly degrade to a single seed while the coverage record still
# read "five".
SWAP_SEEDS: tuple[int, ...] = (3, 5, 14, 15, 18)

# How many legally-replaying swap pairs to check per (game, seed), taken in
# `spread_pairs` order. Bounded rather than exhaustive because the cost is one
# full replay per pair; the number checked and the number available both go
# into the coverage record, so the cap is visible rather than implied. The cap
# is load-bearing for a hidden read that only some pairs flip (a rule or a
# branch testing one opponent card's rank): such a read is caught only when a
# flipping pair is among the pairs tried.
SWAP_PAIRS_PER_SEED = 3

# What a DECLARED one-seed proof runs (`test_coverage.ONE_SEED_SWAP_PROOFS`):
# the manifest's head. A prefix rather than a separate number, so an exemption
# cannot drift onto a seed the manifest no longer contains — and the proof still
# takes `seed` as a parameter, so the exemption is visible in the signature and
# in the test id instead of being an argument silently missing.
ONE_SEED = SWAP_SEEDS[:1]


def manifest(seeds: tuple[int, ...] = SWAP_SEEDS) -> list[Any]:
    """The manifest as parametrization, with everything past the head marked
    `slow` — the fast development pass, without a second definition of what the
    manifest is.

    The default stays the COMPLETE run. `pytest -q` selects every seed, which is
    what CI runs and what CLAUDE.md's verification rule names; the short pass is
    `pytest -q -m "not slow"` and covers one seed per proof, which is exactly the
    coverage that existed before the manifest. Inverting that — fast by default,
    complete behind a flag — is the arrangement to avoid: the rule "run the full
    `pytest -q`" would quietly stop being true, and a partial green is the kind
    of evidence this package exists to refuse.
    """
    return [seeds[0], *(pytest.param(s, marks=pytest.mark.slow) for s in seeds[1:])]


def action_strings(space: Any, actions: list[int]) -> list[str]:
    """The rendered action text for `actions` — the bytes a prompt shows.

    SHADOW-GUARD HELPER. Its guard is `test_action_strings.py`, which pins that
    `CardlangState._action_to_string` reads nothing of the world: given that,
    equal ids give equal strings, so the world-pair assertions calling this
    cannot fail on their own — measured, under that module's named mutation.
    They state the composition at the point where the partition claim is made,
    so a reader of the swap proof can see that the ids agreeing is not the
    whole claim about what an observer is shown.

    The one CALLER that is not a Shadow Guard is the adapter-agreement proof, which
    compares this against `state.action_to_string` — two implementations, so it
    discriminates.
    """
    return [space.to_string(a) for a in actions]


@dataclass(frozen=True)
class Compared:
    """OpenSpiel's `native` plays this game, and `module`, a path from the repo
    root, walks the two side by side."""

    native: str
    module: str


@dataclass(frozen=True)
class Uncompared:
    """OpenSpiel's `native` plays this game or a variant of it, and nothing
    compares them: `difference` is what a comparison has to bridge, `issue` the
    `issue #N` that owns it."""

    native: str
    difference: str
    issue: str


@dataclass(frozen=True)
class NoNative:
    """OpenSpiel has no native game that plays this one, and `reason` says what
    was ruled out."""

    reason: str


# The Outside Judge of a game (docs/glossary/outside-judge.md). A closed union,
# so a consumer dispatches it with `assert_never`; what each arm's strings must
# name is `test_outside_judges.py`'s.
OutsideJudge = Compared | Uncompared | NoNative


@dataclass(frozen=True)
class GameSpec:
    """One game's harness configuration. The defaults fit most games; the
    rationale for any override belongs in the game's own test module."""

    short_name: str
    filename: str

    # What judges this game from outside our own derivation. It has no default,
    # so a proof module that does not choose an arm fails the type checker.
    outside_judge: OutsideJudge

    # The zone family hiding each player's cards — what the swap tests
    # perturb. Most games hide a `hand`.
    hidden_zone: str = "hand"

    # Steps to replay before the indistinguishability check. Deep enough that
    # real decisions and movements happened; shallow enough that opponents
    # still hold swappable cards.
    depth: int = 12

    # 2-player games only: the hidden un-dealt stock the swap pairs the
    # opponent's hand against. The default is the `deck`.
    stock_zone: str = "deck"

    # 2-player games only: how many leading stock cards to exclude from the
    # swap pool.
    stock_swap_skip: int = 0

    # None = full `pyspiel.random_sim_test`, which plays one whole random game
    # through the adapter. That is the default, and a game keeps it while one
    # whole sim fits the whole-sim budget, 15 seconds on the CI runner. A game
    # past the budget, or one a uniform draw never finishes, sets a step count
    # and gets a bounded
    # random API walk instead (the sanctioned SP1 bridge-fallback precedent):
    # that many random legal actions checking current_player/legal-actions
    # consistency, info-state string non-crash, chance-node handling, and
    # terminal handling if reached.
    #
    # A bound is a BUDGET WITH A CHECKED CLAIM: `test_conformance_bounds.py`
    # asserts that the walk applies every verb of the game's declared action
    # space (`ActionSpace.verbs()`) except those listed below. Without that
    # claim a bound set too low under-covers SILENTLY — nothing notices when a
    # walk stops reaching a mechanic. Derive a bound as the worst
    # last-new-verb step observed across several rngs, plus margin; the pinned
    # `Random(7)` line is what the assertion then checks.
    conformance_steps: int | None = None

    # The PINNED COMPLEMENT of that claim: (verb, why) for every verb the walk
    # does not apply — typically a mechanic a uniform random policy reaches too
    # rarely to bound affordably, exercised elsewhere. The reason travels with
    # the verb rather than in prose someone must find, and is asserted
    # non-empty. The pin is TIGHT in both directions: a verb here that the walk
    # DOES reach fails just as loudly as one missing that is not here, so
    # neither the list nor the bound can drift silently. Only meaningful with a
    # bound: an unbounded game plays a full random_sim_test and declares none.
    conformance_verbs_unreached: tuple[tuple[str, str], ...] = ()

    # Which equivalence class a hidden swap must stay within so the swapped
    # world is genuinely indistinguishable to the observer (the swap must not
    # change any PUBLIC observation). "suit": follow-suit trick games (default,
    # today's behavior). "rank": rank-probing games (Go Fish — a public ask's
    # transfer COUNT is observed, so only same-rank swaps preserve it).
    # "any": no public card/rank observation (a pure betting vocabulary).
    swap_axis: Literal["suit", "rank", "any"] = "suit"

    @property
    def all_provenance_zones(self) -> tuple[str, ...]:
        """The proof's whole domain: every fully public zone whose Arrival
        Record a consumer reads in this game — derived from TWO sources, both
        registries, neither hand-listed.

        The CALL-FORM half walks this game's checked AST for every call in
        `ARRIVAL_RECORD_CALLS` and reads the zone name off its pile argument.
        That walk is only sound because resolve GUARANTEES the argument is a
        static zone reference (`_check_arrival_record_pile_args`, issue #250
        PR 1) — before that guard the argument could be any expression and the
        name was unknowable without running the game, which is why this half
        used to be a hand-listed `provenance_zones` field on each spec. A
        hand-listed field is a check narrower than its ledger: a game that
        grew a second consumer kept proving the first one only.

        The PRIMITIVE half is derived from `PRIMITIVE_READS.arrival_zones`
        (the rows whose game_file is this spec's), so a Primitive declaring
        `arrival_zones` joins the soundness proof automatically. It empties as
        the Primitives retire.

        A game with neither half records a vacuous cell rather than silently
        passing (most games consume no provenance today — the query surface is
        issue #253's).

        Residual: the PRIMITIVE half has now emptied for every game — no row
        declares `arrival_zones` since the Trick Order retired the last
        Primitive that read one (issue #250 PR 3) — so the union below adds
        nothing anywhere and cannot redden. Every provenance cell in the
        corpus rides the AST half alone. Recorded, not fixed: issue #379."""
        from cardlang.ast import nodes as n
        from cardlang.builtins.functions import ARRIVAL_RECORD_CALLS
        from cardlang.runtime.reads import PRIMITIVE_READS

        derived = {
            zone
            for row in PRIMITIVE_READS
            if row.game_file == self.filename
            for zone in row.arrival_zones
        }
        for call in _checked_game_nodes(self.path):
            if not isinstance(call, n.Call) or call.func not in ARRIVAL_RECORD_CALLS:
                continue
            arg = call.args[ARRIVAL_RECORD_CALLS[call.func]]
            if isinstance(arg, n.NameRef) and arg.ref_kind == "zone":
                derived.add(arg.name)
            elif isinstance(arg, n.Subscript) and isinstance(arg.obj, n.NameRef):
                derived.add(arg.obj.name)
        return tuple(sorted(derived))

    # Named moves the PROVENANCE walk plays before it goes greedy, for the
    # game whose greedy line provably never reaches the zone at all — not
    # merely late (that is `provenance_depth` below), but never.
    #
    # Belote is the case and the reason this field exists: `pass` sorts
    # below `take` and `take_suit`, so `legal[0]` throws every hand in at
    # eight actions and no card is ever played — no depth reaches a node the
    # line does not contain. One `take` at the first bidder's turn puts the
    # same line into a contract, after which greedy takes it through the
    # declarations and into the tricks.
    #
    # Scoped to the provenance walk ALONE, deliberately: the swap and rng
    # proofs pause at `depth`, whose per-game value is reasoned about the
    # greedy line as it stands (Belote's depth-7 sits inside the still-open
    # first auction, before the thrown-in hand's reshuffle), and an opening
    # would silently move that pause. Every other spec leaves this empty.
    #
    # A wrong opening cannot degrade to a plain greedy walk: each move is
    # encoded through the action space and asserted legal at its own turn, so
    # a name the game does not have, or a move illegal where it is played,
    # fails naming itself.
    provenance_opening: tuple[tuple[str, str | None], ...] = ()

    # Where the provenance walk starts, counted in greedy steps AFTER any
    # `provenance_opening`. The proof walks 40 greedy nodes from here and
    # REFUSES a run that compared zero record entries, so a game whose line
    # reaches its first play late must say so: Skat's greedy line climbs the
    # whole Reizen ladder and first plays to the trick at step 127 on every
    # manifest seed (measured 2026-08-15).
    provenance_depth: int = 0

    # A verb the greedy line takes wherever the node offers it, in place of
    # `legal[0]`.
    #
    # `legal[0]` is a measurement policy, not a fact about the game, and at a
    # decision between playing a hand out and settling it the lowest-encoded
    # candidate can be the settlement. Pinochle is the case that created the
    # field: `throw_in` (59) sorts below `play_on` (60), so the greedy line
    # concedes every hand — no side ever takes a trick point, each is set by
    # its bid in turn as the deal rotates the declarer, and the scores fall
    # without bound, so the line neither terminates nor reaches a trick.
    # Preferring `play_on` and staying greedy everywhere else terminates in 76
    # steps on every manifest seed (measured 2026-09-21).
    #
    # This is `provenance_opening`'s idea at a different scope, and the two do
    # not substitute for each other: that field names moves by POSITION and
    # steers the provenance walk alone, while this names a verb wherever the
    # game offers it.
    #
    # It steers the two walks whose point is how far the line GETS — the
    # adapter proof's and the perfect-recall proof's — and deliberately not
    # `_advance`, which the swap and rng proofs pause at `depth` on. Those
    # per-game depths are reasoned about the line as it stands, exactly as
    # `provenance_opening` records for itself, so steering `_advance` would
    # silently move every declaring game's pause.
    #
    # Declaring a preference that changes nothing is the failure this field can
    # have and the proof it serves cannot see, so `test_greedy_preference.py`
    # holds every declaration to being NEEDED.
    greedy_prefers: tuple[str, ...] = ()

    # Total greedy (legal[0], or `greedy_prefers` where it applies) steps
    # within which this game's line reaches
    # TerminalNode — measured across EVERY seed in `SWAP_SEEDS`, with headroom.
    # Across the whole manifest because line length varies with the deal, and
    # by a lot: Schnapsen's runs 64-188 over the five seeds, so a cap read off
    # one deal under-covers the others.
    #
    # Set it and the adapter-agreement
    # proof walks the line to the end and ASSERTS the DSL and pyspiel terminal
    # returns agree (it fails loudly if the line stops terminating, rather
    # than silently skipping). A line whose rules never end it ends at the
    # game's `max_length`, and the record says which (`ended_by`): Coup's is
    # one. None = the greedy line does not reach TerminalNode in affordable
    # steps -- it runs past any affordable cap, or cycles until its
    # `max_length` -- and the walk stops at `depth` with `terminal=False` in
    # the coverage record; the game's own proof module says what else compares
    # its returns.
    adapter_terminal_steps: int | None = None

    @property
    def path(self) -> str:
        return str(GAMES_DIR / self.filename)

    @property
    def unreached_verbs(self) -> frozenset[str]:
        return frozenset(v for v, _ in self.conformance_verbs_unreached)

    def swap_pairs(self, hand1: list[Any], hand2: list[Any]) -> list[Any]:
        """Swappable hidden-card pairs that keep the swapped world indistinguishable."""
        if self.swap_axis == "rank":
            return [(x, y) for x in hand1 for y in hand2 if x.rank == y.rank and x.suit != y.suit]
        elif self.swap_axis == "any":
            return [(x, y) for x in hand1 for y in hand2 if x != y]
        elif self.swap_axis == "suit":
            three_d = ("3", "diamonds")
            return [
                (x, y)
                for x in hand1
                for y in hand2
                if x.suit == y.suit
                and x != y
                # keep the 3♦ fixed: Big Two's opening filter keys on that exact card
                and (x.rank, x.suit) != three_d
                and (y.rank, y.suit) != three_d
            ]
        else:
            raise ValueError(f"unknown swap_axis {self.swap_axis!r}")


@dataclass(frozen=True)
class BoundedWalk:
    """What one bounded conformance walk observed. Gathering facts rather than
    asserting them lets the API-conformance proof and the bound's coverage grid
    read the SAME walk — running it twice would be the whole cost of the
    check twice over."""

    # (verb, the step that first applied it), ascending — the derivation a
    # bound is set from, kept as data rather than re-measured by hand: the
    # last entry's step is the smallest bound that still covers this line, and
    # the distance from there to `conformance_steps` is the margin.
    first_applied: tuple[tuple[str, int], ...]
    violations: tuple[str, ...]
    steps: int
    terminal: bool

    @property
    def verbs_applied(self) -> frozenset[str]:
        return frozenset(v for v, _ in self.first_applied)

    @property
    def last_new_verb(self) -> int | None:
        return self.first_applied[-1][1] if self.first_applied else None


@cache
def bounded_walk(short_name: str, path: str, steps: int) -> BoundedWalk:
    """`steps` random legal actions from a pinned rng, checking the pyspiel API
    invariants and recording the verb of every action APPLIED (offered-only
    would not exercise the mechanic behind the verb, which is what a bound is
    bought to reach). Cached: one walk per game per session."""
    _, space = load(path)
    game = pyspiel.load_game(short_name)
    rng = random.Random(7)
    state = game.new_initial_state()
    applied: dict[str, int] = {}
    violations: list[str] = []

    def check(ok: bool, msg: str) -> None:
        if not ok:
            violations.append(f"step {taken}: {msg}")

    taken = walked = 0
    terminal = False
    for taken in range(steps):
        if state.is_terminal():
            terminal = True
            check(
                len(state.returns()) == game.num_players(),
                f"terminal returns has {len(state.returns())} entries, "
                f"expected {game.num_players()}",
            )
            break
        if state.is_chance_node():
            outcomes = state.chance_outcomes()
            check(
                abs(sum(p for _, p in outcomes) - 1.0) < 1e-9,
                "chance outcome probabilities do not sum to 1",
            )
            action = rng.choice([a for a, _ in outcomes])
        else:
            player = state.current_player()
            check(0 <= player < game.num_players(), f"current_player {player} out of range")
            legal = state.legal_actions(player)
            check(bool(legal), "a decision node must offer at least one action")
            check(legal == sorted(set(legal)), "legal actions must be sorted, unique")
            check(
                all(0 <= a < game.num_distinct_actions() for a in legal),
                "a legal action is outside the action space",
            )
            check(bool(state.information_state_string(player)), "empty information state")
            if not legal:
                break
            action = rng.choice(legal)
            applied.setdefault(space.verb_of(action), taken)
        state.apply_action(action)
        walked += 1
    return BoundedWalk(
        tuple(sorted(applied.items(), key=lambda kv: kv[1])),
        tuple(violations),
        walked,
        terminal,
    )


class _GreedyCap(Exception):
    """The greedy line ran past its cap without terminating."""


def greedy_pick(space: Any, ids: list[int], prefers: tuple[str, ...]) -> int:
    """The greedy line's action at one node.

    The lowest-encoded candidate, unless the node offers a verb the spec
    prefers — then the lowest-encoded candidate of that verb. ONE definition,
    because the adapter proof walks its line twice (a replay per step to check
    information states, then `greedy_line` linearly to the end) and asserts the
    two agree: a second spelling of this rule would make that assertion compare
    two policies rather than one route walked two ways.

    `verb_of` is the action space's own name for a candidate, not a second
    parse of the rendered string.

    red under: drop the `prefers` arm — Belote's adapter proof fails with the
    greedy line no longer reaching TerminalNode within its declared cap."""
    if prefers:
        preferred = [aid for aid in ids if space.verb_of(aid) in prefers]
        if preferred:
            return min(preferred)
    return min(ids)


@cache
def greedy_line(
    path: str, seed: int, cap: int, prefers: tuple[str, ...] = ()
) -> tuple[tuple[int, ...], list[float] | None, EndedBy | None]:
    """The `legal[0]` line, walked ONCE and linearly: the action ids it takes,
    and, if it ends within `cap`, the terminal returns and whether its rules
    ended it or it reached its `max_length`.

    Identical to the line a caller gets by repeatedly replaying a growing
    history and taking `DecisionNode.legal[0]` — `legal` is `sorted({encode(c) for c in
    pool})`, so its head is the lowest-encoded candidate, which is what the
    chooser below picks. `test_adapter_agrees_with_the_dsl_information_state`
    asserts that agreement on the prefix it walks both ways, so the equivalence
    is checked rather than argued.

    Walking it linearly matters because the replay-per-step form is quadratic:
    every `run(path, seed, history)` re-simulates from step 0, so a 418-step
    line costs 418 re-simulations (44.4s on belote) to learn a line one
    simulation already knows.

    The line is walked one pick at a time through `sequential_decisions`, the
    way the adapter's tree numbers a call, so a call the game's bound cuts
    short records exactly the picks the adapter's history holds.

    red under: pick `max` instead of `min` — every game with
    `adapter_terminal_steps` fails the prefix cross-check at step 0."""
    game, space = load(path)
    ids: list[int] = []

    def pick(player: int, pool: list[Any]) -> Any:
        aid = greedy_pick(space, [space.encode(c) for c in pool], prefers)
        ids.append(aid)
        if len(ids) > cap:
            raise _GreedyCap
        return space.match(aid, pool)

    def chooser(player: int, candidates: list[Any], k: int) -> list[Any]:
        return sequential_decisions(player, candidates, k, pick)

    try:
        result = play_game(game, random.Random(seed), chooser=chooser)
    except _GreedyCap:
        return tuple(ids), None, None
    return tuple(ids), returns_for(game, result), result.ended_by


def verb_status(verb: str, applied: frozenset[str], exempt: frozenset[str]) -> str:
    """One declared verb's coverage cell, total over the 2x2 of (the walk
    applied it?, the spec exempts it?):

      applied & not exempt -> "covered"    the bound reaches the mechanic
      not applied & exempt -> "exempt"     declared missing, with a reason
      applied & exempt     -> "stale"      the reason outlived itself
      neither              -> "uncovered"  the bound under-covers SILENTLY

    Only the first two pass. "stale" is the cell that makes the exemption list
    self-cleaning: a verb the walk starts reaching fails until its exemption
    (and the prose justifying it) comes out."""
    if verb in applied:
        return "stale" if verb in exempt else "covered"
    return "exempt" if verb in exempt else "uncovered"


def pin_failures(spec: GameSpec, declared: frozenset[str]) -> list[str]:
    """Everything wrong with a spec's unreached-verb pin that the per-verb grid
    cannot see, because each is a way the pin fails to correspond to any cell:
    an entry naming a verb the game does not declare (no cell can ever clear
    it), an entry with no reason (an unexplained hole reads as a covered one),
    and any entry at all on an unbounded game (nothing walks, so nothing checks
    it). A pure function so the probes can exercise each arm on a synthetic
    spec — these guards fire on no game in the corpus, and a guard nothing
    executes is not a guard."""
    out: list[str] = []
    if spec.conformance_steps is None:
        if spec.conformance_verbs_unreached:
            out.append(
                "conformance_verbs_unreached is only checkable against a "
                "bounded walk; this game runs the full random_sim_test"
            )
        return out
    unknown = sorted(spec.unreached_verbs - declared)
    if unknown:
        out.append(
            f"conformance_verbs_unreached names {unknown}, which the action "
            f"space does not declare — no cell can ever clear them"
        )
    unreasoned = sorted(v for v, why in spec.conformance_verbs_unreached if not why.strip())
    if unreasoned:
        out.append(
            f"{unreasoned} are recorded as unreached with no reason — an "
            f"unexplained hole reads as a covered one"
        )
    return out


def render_opening(spec: GameSpec) -> str:
    """A spec's `provenance_opening` as the citable record writes it. The
    MOVES, not their count: a legal-but-wrong opening passes every guard here
    (it is legal, and it reaches the zone), so what the record has to carry is
    which line was certified -- the swap record's precedent, which stores the
    pairs it swapped rather than how many."""
    return ",".join(
        name if param is None else f"{name}({param})"
        for name, param in spec.provenance_opening
    )


def opening_status(needed: bool, declared: bool) -> str:
    """Whether a spec's `provenance_opening` corresponds to what the greedy
    line actually does — the classifier the grid's cells read
    (test_provenance_openings.py), in the shape `verb_status` above already
    uses for the conformance pin's declarations.

    `needed` is the measured fact: the plain greedy line compares ZERO Arrival
    Record entries, so without an opening the provenance certificate would be
    vacuous. `declared` is the authored judgment. The two disagree in both
    directions, and only one of them is loud already: a NEEDED opening nobody
    declared reddens the proof's own vacuity guard, while a declared opening
    that stopped being needed stays green forever -- which is the direction
    every other declaration in this package is tight in and this field was
    not."""
    if declared:
        return "covered" if needed else "stale"
    return "missing" if needed else "none"


def preference_status(needed: bool, declared: bool) -> str:
    """Whether a spec's `greedy_prefers` corresponds to what the greedy line
    actually does — the classifier the grid's cells read
    (test_greedy_preference.py), in the shape `opening_status` above already
    uses for `provenance_opening`.

    `needed` is the measured fact: the plain `legal[0]` line does not reach
    TerminalNode within the game's own `adapter_terminal_steps`, so without a
    preference the cap is unmeetable. `declared` is the authored judgment. The
    two disagree in both directions, and only one of them is loud already: a
    NEEDED preference nobody declared reddens the adapter proof's own terminal
    assertion, while a declared preference that stopped being needed stays
    green forever — the same asymmetry `opening_status` exists for."""
    if declared:
        return "covered" if needed else "stale"
    return "missing" if needed else "none"


def opening_actions(spec: GameSpec, seed: int) -> list[int]:
    """A spec's `provenance_opening` as action ids, each asserted legal where
    it is played.

    Two loud refusals rather than a quiet fall-back to the greedy line, which
    is the only way this knob could weaken a proof: an unknown move name
    raises out of the action space's own encode, and a move that is not legal
    at its turn fails naming the move and the game. Both executed 2026-08-19,
    reverted -- `("bid_nonesuch", None)`: "KeyError: ('bid_nonesuch', None)";
    a second `("bid_petite", None)`, illegal once a bid stands: "opening move
    ('bid_petite', None) is not legal at P1's turn 1"."""
    if not spec.provenance_opening:
        return []
    _game, space = load(spec.path)
    history: list[int] = []
    for move in spec.provenance_opening:
        r = run(spec.path, seed, tuple(history))
        assert isinstance(r, DecisionNode), (
            f"{spec.short_name}: the game ended after {len(history)} of the "
            f"{len(spec.provenance_opening)} opening moves"
        )
        try:
            action = space.encode(move)
        except (KeyError, ValueError) as exc:
            # The action space's own channel, but carrying this package's
            # voice: every other failure here names the game and the field,
            # and a bare `KeyError: ('bid_nonesuch', None)` named neither.
            raise KeyError(
                f"{spec.short_name}: `provenance_opening` names {move}, which "
                f"this game's action space does not encode"
            ) from exc
        assert action in r.legal, (
            f"{spec.short_name}: opening move {move} is not legal at P"
            f"{r.player}'s turn {len(history)} — re-derive "
            f"`provenance_opening`"
        )
        history.append(action)
    return history


def _advance(
    path: str, seed: int, depth: int, opening: list[int] | None = None
) -> tuple[list[int], DecisionNode]:
    history: list[int] = list(opening or ())
    base = len(history)
    r = run(path, seed, tuple(history))
    assert isinstance(r, DecisionNode)
    while len(history) - base < depth:
        history.append(r.legal[0])
        nxt = run(path, seed, tuple(history))
        if not isinstance(nxt, DecisionNode):
            # Short game: back off the greedy move appended two lines above.
            # It can never reach into a declared `provenance_opening`, by
            # construction rather than by any game's decision count — the
            # append and this pop are the same iteration, so the element
            # removed is always the one this loop put there.
            history.pop()
            break
        r = nxt
    return history, r


@dataclass(frozen=True)
class ProvenanceWalk:
    """What one provenance line reached: how many [[arrival-record]] entries
    the walk compared, and over how many nodes."""

    entries_compared: int
    nodes: int


PROVENANCE_NODES = 40


def provenance_walk(
    spec: GameSpec,
    seed: int,
    zones: tuple[str, ...],
    opening: list[int],
    certify: Callable[[int, str, list[tuple[Any, str]], DecisionNode], None]
    | None = None,
) -> ProvenanceWalk:
    """One provenance line, walked and counted — the proof's own loop, lifted
    so the proof and the grid that judges its `provenance_opening`
    (test_provenance_openings.py) run the SAME walk. A second implementation
    for the grid would let the two disagree about what a line reaches, which
    is the question the grid exists to settle.

    `certify` is called per node per zone instance with the engine's record;
    the proof passes its per-observer comparison, the grid passes nothing
    because it is asking only how far the line got.

    A declared zone may be a FAMILY (`highest_by_trick_order(piles[p])` is
    designed surface), and the AST derivation can only see the family's name —
    which instance a call reads is a runtime value. So the expansion happens
    here, where the live instances exist, and the comparison is per instance:
    treating the family as one label would derive [] and certify nothing."""
    history, r0 = _advance(spec.path, seed, spec.provenance_depth, opening)
    r: DecisionNode | Any = r0
    entries_compared = 0
    nodes = 0
    while isinstance(r, DecisionNode) and nodes < PROVENANCE_NODES:
        for zone_label in _instance_labels(r.rs, zones):
            name, _, key = zone_label.partition("[")
            zone = (
                r.rs.zones.instance(name, _instance_key(r.rs, name, key[:-1]))
                if key
                else r.rs.zones.single(name)
            )
            engine = [(a.actor, str(a.card)) for a in zone.arrivals]
            entries_compared += len(engine)
            if certify is not None:
                certify(nodes, zone_label, engine, r)
        history.append(r.legal[0])
        r = run(spec.path, seed, tuple(history))
        nodes += 1
    return ProvenanceWalk(entries_compared, nodes)


def _side_zone(rs: Any, side: tuple[str, int | None]) -> Any:
    """A swap side: a (family, key) pair (a per-player zone) or (name, None)
    (a single zone, e.g. Cribbage's `deck` — the other side of a 2-player
    swap when there is no second opponent hand to pair against)."""
    name, key = side
    return rs.zones.single(name) if key is None else rs.zones.instance(name, key)


def spread_pairs(pairs: list[tuple[Any, Any]]) -> list[tuple[Any, Any]]:
    """`pairs` reordered so the pairs tried first move distinct cards on both
    sides. `GameSpec.swap_pairs` lists every partner of the first side's first
    card before any other card, so a capped prefix of it would probe one
    opponent card only. Grouped by the first side's card, each group's
    partners rotated by the group's position, and the groups interleaved; the
    set of pairs is unchanged."""
    groups: dict[Any, list[Any]] = {}
    for x, y in pairs:
        groups.setdefault(x, []).append(y)
    rotated = [
        [(x, y) for y in ys[i % len(ys):] + ys[: i % len(ys)]]
        for i, (x, ys) in enumerate(groups.items())
    ]
    width = max((len(g) for g in rotated), default=0)
    return [g[j] for j in range(width) for g in rotated if j < len(g)]


def mentions(value: Any, card: Card) -> int:
    """How many times `value` -- a Seat View, or any part of one -- names
    `card`, as a card or as its rendering. Every field of the view is walked,
    so every route a seat learns a card by is read: a zone it sees at
    identity, a State Variable, and every observation event, whatever fields
    its kind carries (`observe.EVENT_PAYLOADS`)."""
    if isinstance(value, Card):
        return int(value == card)
    if isinstance(value, str):
        return int(value == str(card))
    if isinstance(value, dict):
        return sum(mentions(item, card) for pair in value.items() for item in pair)
    if isinstance(value, (tuple, list, set, frozenset)):
        return sum(mentions(item, card) for item in value)
    if is_dataclass(value) and not isinstance(value, type):
        return sum(mentions(getattr(value, f.name), card) for f in fields(value))
    return 0


def told_apart(a: SeatView, b: SeatView) -> bool:
    """Whether two Seat Views differ only in public state: every zone and
    every observation event outside the State Delta agree, so whatever tells
    the worlds apart is a State Variable's value, now or at an earlier
    decision node. State is public (decisions.md, "Hidden information lives
    only in zones; state is public"), so a swap that moves one moved a fact
    every seat was shown, the pause seat's view as much as a decider's
    (`_blind_decider`); the pair was never hidden from it, and a difference
    anywhere else is still the leak the swap proof refuses."""
    def private(view: SeatView) -> tuple[Any, ...]:
        return (view.zones, tuple(e for e in view.obs_log if not isinstance(e, WasEvent)))

    return a != b and private(a) == private(b)


def _blind_decider(a: RecordedPick, b: RecordedPick, hidden: frozenset[Card]) -> int | None:
    """The seat a pick is compared for, or None when it is sighted. One seat
    deciding in both worlds is sighted when its two views render different
    information states: it can tell which world it is in, by a card it has
    seen or by any fact the swap moved, such as a count a State Variable
    announces. A seat holding another copy of a two-deck card in both worlds
    renders the same state and is compared. Seats differing between the
    worlds are judged each on its own view, and one naming no hidden card is
    compared."""
    if a.decider == b.decider:
        seen = render_information_state(a.view) != render_information_state(b.view)
        return None if seen else a.decider
    for pick in (a, b):
        if not any(mentions(pick.view, card) for card in hidden):
            return pick.decider
    return None


def compare_blind_picks(
    game_name: str,
    history: list[int],
    picks_a: list[RecordedPick],
    picks_b: list[RecordedPick],
    hidden: frozenset[Card],
    refused_last: bool,
    what: str,
) -> int:
    """Hold every recorded pick whose decider is blind in either world to
    world A's offer: the same seat asked, the same legal action ids. Returns
    how many picks were compared.

    A decider is blind at a pick unless its Seat View there, as the pick
    recorded it, tells the two worlds apart (`_blind_decider`): whatever a
    seat has learned of the swap by that pick, through any route, makes it
    sighted. Picks of the
    first Chooser call are skipped: its candidates are computed before
    `on_first_decision` fires (`driver.play_game`), so they agree by
    construction. `refused_last` says world B's last pick is one its position
    does not offer, which fails the comparison at a blind decider. `what`
    names the difference between the worlds, for the failure."""
    last = len(picks_b) - 1
    compared = 0
    for k, (a, b) in enumerate(zip(picks_a, picks_b)):
        seat = _blind_decider(a, b, hidden)
        if a.call == 0 or seat is None:
            continue
        refused = refused_last and k == last
        if refused or (a.decider, a.legal) != (b.decider, b.legal):
            if a.decider != b.decider:
                detail = f"world A asks seat {a.decider} and world B asks seat {b.decider}"
            elif refused:
                detail = f"the recorded pick {history[k]} is offered in world A and not in world B"
            else:
                detail = (
                    f"only-in-A={sorted(set(a.legal) - set(b.legal))} "
                    f"only-in-B={sorted(set(b.legal) - set(a.legal))}"
                )
            raise AssertionError(
                f"{game_name}: same information, different offer at pick {k} for "
                f"seat {seat}: {detail}. {what}: the proof judges seat {seat}'s "
                f"information the same in both worlds, and its offer differs. "
                f"A rule or branch read something seat {seat} cannot see."
            )
        compared += 1
    return compared


@dataclass(frozen=True)
class PairReplay:
    """World B's replay of one swap pair. `pause` is None when the pair
    dropped, with `dropped` saying why; `blind_compared` counts the recorded
    picks compared at a blind decider, drops included."""

    pause: DecisionNode | None
    blind_compared: int
    dropped: str | None = None


def replay_pair(
    game_name: str,
    path: str,
    seed: int,
    history: list[int],
    picks_a: list[RecordedPick],
    sides: tuple[tuple[str, int | None], tuple[str, int | None]],
    pair: tuple[Any, Any],
) -> PairReplay:
    """Replay `history` once in world B, the world with `pair` swapped between
    `sides` at the first decision, and hold its blind picks to world A's
    offers (`compare_blind_picks`).

    A recorded pick that world B does not offer drops the pair when both
    worlds' deciders have seen a swapped card, since that seat's options may
    legitimately differ, and fails the proof otherwise. A swap that cannot
    apply drops the pair."""
    x, y = pair
    picks_b: list[RecordedPick] = []
    mismatch: HistoryMismatch | None = None
    pause: DecisionNode | TerminalNode | None = None
    try:
        pause = run(path, seed, tuple(history), _swap_fn(*sides, x, y), picks_b)
    except HistoryMismatch as exc:
        mismatch = exc
    except ValueError as exc:
        return PairReplay(None, 0, f"the swap does not apply: {exc}")
    compared = compare_blind_picks(
        game_name,
        history,
        picks_a,
        picks_b,
        frozenset(pair),
        mismatch is not None,
        f"Swap ({x},{y}) between {sides} at seed {seed}, depth {len(history)}",
    )
    if mismatch is not None:
        return PairReplay(None, compared, f"a sighted decider diverged: {mismatch}")
    assert isinstance(pause, DecisionNode), (
        f"{game_name}: swap ({x},{y}) between {sides} ended the game in world B "
        f"before the pause world A reaches, with every recorded pick replaying "
        f"-- whether the game goes on read hidden content\nworlds: seed={seed} "
        f"depth={len(history)}"
    )
    return PairReplay(pause, compared)


def _holding(rs: Any, card: Card, side: tuple[str, int | None]) -> Any:
    """The zone `card` is exchanged from: the named side when it holds the
    card (a deck declared with `copies` can hold a twin elsewhere, and the
    side's own copy is the one the pause sees), else the one other zone
    holding it — a card not yet dealt to the side lies in the stock. Held
    nowhere, or by several zones none of which is the side, the exchange
    does not apply."""
    named = _side_zone(rs, side)
    if card in named.cards:
        return named
    zones = [
        *rs.zones.singles.values(),
        *(z for family in rs.zones.families.values() for z in family.values()),
    ]
    holders = [z for z in zones if card in z.cards]
    if len(holders) != 1:
        raise ValueError(f"{card} is held by {len(holders)} zones, none of them {side}")
    return holders[0]


def _swap_fn(side1: tuple[str, int | None], side2: tuple[str, int | None], x: Any, y: Any) -> Any:
    """Exchange `x` and `y` between the two sides, each taking the other's
    position and arrival record — in the side's own zone when it holds the
    card, else wherever the card lies at the first decision. The sides name
    where the PAUSE finds them; a game that deals between the first decision
    and the pause (Tichu takes its first eight cards one at a time, polling
    for grand tichu after each) still holds one or both in the stock at the
    first decision, and exchanging them there yields the same paused world
    as exchanging them in the hands after the deal, because a deal is
    positional. A card that cannot be located raises, which `replay_pair`
    reads as a swap that does not apply."""

    def swap(rs: Any) -> None:
        zx, zy = _holding(rs, x, side1), _holding(rs, y, side2)
        ix, iy = zx.cards.index(x), zy.cards.index(y)
        zx.cards[ix], zy.cards[iy] = y, x
        for zone, before, after in ((zx, x, y), (zy, y, x)):
            i = next((k for k, a in enumerate(zone.arrivals) if a.card == before), None)
            if i is None:
                raise ValueError(f"{before} has no arrival record in its zone")
            zone.arrivals[i] = dataclasses.replace(zone.arrivals[i], card=after)

    return swap


class ReadinessProofs:
    """The readiness proofs, run against one game's `spec`. A game's
    module subclasses this as `class TestReadiness(ReadinessProofs)` with its
    `GameSpec` as the `spec` class attribute."""

    spec: ClassVar[GameSpec]

    def test_pyspiel_conformance(self) -> None:
        spec = self.spec
        steps = spec.conformance_steps
        if steps is None:
            game = pyspiel.load_game(spec.short_name)
            pyspiel.random_sim_test(game, num_sims=1, serialize=False, verbose=False)
            return
        walk = bounded_walk(spec.short_name, spec.path, steps)
        assert not walk.violations, (
            f"{spec.short_name}: pyspiel API conformance failed on the bounded "
            f"walk:\n  " + "\n  ".join(walk.violations)
        )

    @pytest.mark.parametrize("seed", manifest())
    def test_indistinguishability_under_hidden_swap(self, seed: int) -> None:
        spec = self.spec
        path = spec.path
        game, space = load(path)
        hz = spec.hidden_zone
        history, pause_a = _advance(path, seed, spec.depth)
        p = pause_a.player
        first = run(path, seed, ())
        assert isinstance(first, DecisionNode)
        d0 = first.player  # the swap must not touch the first decider (stale candidates)

        others = [q for q in range(len(pause_a.obs_logs)) if q not in (p, d0)]
        if len(others) >= 2:
            opp1, opp2 = others[0], others[1]
            # Skip pairs the replay rejects (a rule keyed on the specific card).
            hand1 = pause_a.rs.zones.instance(hz, opp1).cards
            hand2 = pause_a.rs.zones.instance(hz, opp2).cards
            candidates = spec.swap_pairs(hand1, hand2)
            side1: tuple[str, int | None] = (hz, opp1)
            side2: tuple[str, int | None] = (hz, opp2)
            who = f"players {opp1},{opp2}"
        else:
            # ONE other observer, so there is no second hand to swap against:
            # the harness swaps that observer's hidden zone against the un-dealt
            # stock instead, both hidden from P throughout the replayed prefix.
            # Two kinds of game land here. A 2-player game always does — P and
            # the first decider are the same seat, leaving the single opponent.
            # A 3-player game does whenever the pause and the first decider are
            # DIFFERENT seats, which a game whose street opener is read off the
            # cards cannot arrange away: Stud's opener varies with the deal, so
            # no one depth lands on the first decider across a whole manifest.
            #
            # What the branch needs is not that the pause coincide with the
            # first decider, but that the swap leave the FIRST DECIDER's own
            # hidden cards alone — the swap fires at the very first decision,
            # and a decider whose candidates were computed from the un-swapped
            # world must still be holding the cards they were computed from.
            # `others` excludes both `p` and `d0` by construction, so the seat
            # whose zone moves is neither, and that is the condition.
            #
            # The stock side is read AT THE PAUSE, which is what makes it safe
            # to deal from between the swap and the pause: a card still in the
            # stock there was dealt nowhere in the replayed prefix, so putting
            # the opponent's card in its place changes no public observation
            # the prefix already made.
            assert len(others) == 1, (
                f"{spec.short_name}: the stock-swap branch needs exactly one "
                f"observer who is neither the paused player nor the first "
                f"decider, and there are {len(others)} — with 2 players that "
                f"means the depth pause must coincide with the first decider "
                f"(p == d0); adjust the spec's depth"
            )
            opp = others[0]
            hand = pause_a.rs.zones.instance(hz, opp).cards
            deck = pause_a.rs.zones.single(spec.stock_zone).cards[spec.stock_swap_skip:]
            candidates = spec.swap_pairs(hand, deck)
            side1 = (hz, opp)
            side2 = (spec.stock_zone, None)
            who = f"player {opp}'s hand <-> the undealt {spec.stock_zone}"

        assert candidates, "no swap pair available; lower the spec's depth for this game"
        picks_a: list[RecordedPick] = []
        run(path, seed, tuple(history), picks=picks_a)

        info_a = information_state(p, pause_a.rs, pause_a.obs_logs[p])
        text_a = render_view(game, derive(p, pause_a.rs, pause_a.obs_logs[p]), your_turn=True)
        strings_a = action_strings(space, pause_a.legal)
        last_drop: str | None = None
        dropped = 0
        blind_compared = 0
        proved: list[str] = []
        for x, y in spread_pairs(candidates):
            if len(proved) >= SWAP_PAIRS_PER_SEED:
                break
            replayed = replay_pair(
                spec.short_name, path, seed, history, picks_a, (side1, side2), (x, y)
            )
            blind_compared += replayed.blind_compared
            if replayed.pause is None:
                last_drop = replayed.dropped
                dropped += 1
                continue
            pause_b = replayed.pause
            info_b = information_state(p, pause_b.rs, pause_b.obs_logs[p])
            if info_a != info_b and told_apart(
                derive(p, pause_a.rs, pause_a.obs_logs[p]),
                derive(p, pause_b.rs, pause_b.obs_logs[p]),
            ):
                last_drop = "the swap moved a public fact the pause seat was shown"
                dropped += 1
                continue
            assert info_a == info_b, (
                f"{spec.short_name}: swapping hidden {x}<->{y} ({who}) "
                f"CHANGED P{p}'s information state — the info-set leaks.\n"
                f"worlds: seed={seed} depth={len(history)} swap=({x},{y})\n"
                f"witness: {first_divergence(info_a, info_b)}"
            )
            # The text a person reads renders the same view, so it agrees as
            # well: the leak direction only, since a text showing nothing would
            # agree too. tests/test_play_view.py holds the other direction.
            text_b = render_view(
                game, derive(p, pause_b.rs, pause_b.obs_logs[p]), your_turn=True
            )
            assert text_a == text_b, (
                f"{spec.short_name}: swapping hidden {x}<->{y} ({who}) CHANGED "
                f"the text P{p}'s view renders as, while the information state "
                f"agreed.\nwitness: {first_divergence(text_a, text_b)}"
            )
            # Legal-action agreement: two worlds in the same information set
            # for the player to move must offer identical legal actions —
            # otherwise the offered moves are themselves a leak channel, one
            # OpenSpiel does not police.
            assert pause_b.player == p, (
                f"{spec.short_name}: the hidden swap moved the turn to "
                f"P{pause_b.player} — whose turn it is leaks hidden content"
            )
            assert pause_b.legal == pause_a.legal, (
                f"{spec.short_name}: same information set, different legal actions "
                f"— swap ({x},{y}) changed the offer for P{p}: "
                f"only-in-A={sorted(set(pause_a.legal) - set(pause_b.legal))} "
                f"only-in-B={sorted(set(pause_b.legal) - set(pause_a.legal))}"
            )
            # ...and the same offer must READ the same. Shadow Guard; the guard is
            # `test_action_strings.py` (see `action_strings`).
            assert action_strings(space, pause_b.legal) == strings_a, (
                f"{spec.short_name}: same legal actions, different rendered text "
                f"for P{p} — the action strings the prompt shows are a leak channel"
            )
            proved.append(f"{x}<->{y}")
        assert proved, (
            f"{spec.short_name}: no swap pair produced a legal replay at seed "
            f"{seed}; last drop: {last_drop}"
        )
        record(
            spec.short_name,
            "swap",
            seed=seed,
            depth=len(history),
            axis=spec.swap_axis,
            pairs=";".join(proved),
            pairs_proved=len(proved),
            pairs_cap=SWAP_PAIRS_PER_SEED,
            pairs_dropped=dropped,
            candidates=len(candidates),
            blind_picks_compared=blind_compared,
            legal_agreement=True,
            string_agreement=True,
            text_agreement=True,
        )

    @pytest.mark.parametrize("seed", manifest())
    def test_soundness_own_view_changes_the_state(self, seed: int) -> None:
        """The observer's own hand is theirs to see: move a card out of it and
        their information state MUST change.

        The pair does not have to preserve indistinguishability — this proof
        wants the opposite, a perturbation the observer CAN see — so the
        spec's swap axis is a preference here, not a requirement. It is tried
        first (so a game's declared axis still describes the probe wherever it
        applies), and any distinct pair serves when it yields none: Go Fish
        pairs same-rank only, and at some deals the two hands share no rank,
        which would block a proof that never needed the constraint. Which one
        was used goes into the coverage record rather than being absorbed
        silently.
        """
        spec = self.spec
        path = spec.path
        hz = spec.hidden_zone
        r0 = run(path, seed, ())
        assert isinstance(r0, DecisionNode)
        p = r0.player
        opp = next(q for q in range(len(r0.obs_logs)) if q != p)
        own = r0.rs.zones.instance(hz, p).cards
        theirs = r0.rs.zones.instance(hz, opp).cards
        pairs = spec.swap_pairs(own, theirs)
        axis: str = spec.swap_axis
        if not pairs:
            pairs = [(a, b) for a in own for b in theirs if a != b]
            axis = f"any (the {spec.swap_axis} axis yields no pair at this deal)"
        assert pairs, (
            f"{spec.short_name}: the two hands hold no distinct pair at seed "
            f"{seed} — nothing can perturb the observer's own view"
        )
        x, y = pairs[0]
        info_a = information_state(p, r0.rs, r0.obs_logs[p])
        r1 = run(path, seed, (), on_first_decision=_swap_fn((hz, p), (hz, opp), x, y))
        assert isinstance(r1, DecisionNode)
        info_b = information_state(r1.player, r1.rs, r1.obs_logs[r1.player])
        # The pause player is the same (no actions replayed); their own hand changed.
        assert r1.player == p and info_a != info_b, (
            f"{spec.short_name}: the info-state is insensitive to the player's own hand"
        )
        record(spec.short_name, "own_view", seed=seed, axis=axis, pair=f"{x}<->{y}")

    @pytest.mark.parametrize("seed", manifest())
    def test_soundness_every_visible_fact_is_in_the_state(self, seed: int) -> None:
        """Soundness, generalized (structural-infoset-proofs, 'nothing
        over-hidden'): one perturbation per visible fact, for EVERY observer,
        enumerated from the zone declarations — every zone projection the
        observer is entitled to, every public state variable, every
        observation event. The complement is checked too: a perturbation of
        content the observer is NOT entitled to (a count-preserving swap in a
        count_only zone, any change in a trivial zone) must NOT move their
        information state. Perturbations are applied to the paused world
        snapshot directly (mutate -> recompute -> restore), so no replay
        legality constraints apply; the replay-level soundness probe above
        stays as the end-to-end complement."""
        spec = self.spec
        _, pause = _advance(spec.path, seed, spec.depth)
        # Keyed by whatever the matrix counts, so a probe dimension it gains is
        # recorded rather than refused by a list of the ones it had.
        totals: dict[str, int] = {}
        for observer in range(len(pause.obs_logs)):
            failures, counts = check_visible_facts(
                pause.rs, pause.obs_logs[observer], observer
            )
            assert not failures, format_failures(spec.short_name, observer, failures)
            assert sum(counts.values()) > 0, (
                f"{spec.short_name}: the fact enumeration for P{observer} was empty"
            )
            for k, v in counts.items():
                totals[k] = totals.get(k, 0) + v
        record(spec.short_name, "facts", seed=seed, observers=len(pause.obs_logs),
               depth=spec.depth, **totals)

    @pytest.mark.parametrize("seed", manifest())
    def test_seed_and_undrawn_randomness_are_not_observable(self, seed: int) -> None:
        """No information state may be sensitive to the root chance seed
        beyond what dealt-and-observed cards already reveal, nor to rng draws
        not yet made (structural-infoset-proofs, 'Seed and undrawn-randomness
        non-observability'). Two direct perturbations at a paused world:
        replace the live generator outright (a different seed's entire future
        stream), and reverse the order of every all-hidden stock (the pending
        draw order). Every player's information state must be byte-identical
        under both."""
        spec = self.spec
        _, pause = _advance(spec.path, seed, spec.depth)
        players = range(len(pause.obs_logs))
        before = {
            q: information_state(q, pause.rs, pause.obs_logs[q]) for q in players
        }

        pause.rs.rng = random.Random(0xC0FFEE)
        stocks: list[str] = []
        for name, key, zone in zone_instances(pause.rs):
            if all_hidden(pause.rs, name) and len(zone.cards) >= 2:
                zone.cards.reverse()
                stocks.append(name if key is None else f"{name}[{key}]")

        for q in players:
            after = information_state(q, pause.rs, pause.obs_logs[q])
            assert after == before[q], (
                f"{spec.short_name}: P{q}'s information state is sensitive to "
                f"undrawn randomness (reseeded rng; reversed {stocks})\n"
                f"witness: {first_divergence(before[q], after)}"
            )
        record(
            spec.short_name,
            "rng",
            seed=seed,
            depth=spec.depth,
            reseeded=True,
            stocks_reversed=len(stocks),
            vacuous_stock=(len(stocks) == 0),
            # A Chance-Free Game is degenerate here twice over: it has no
            # undrawn stock AND no draw was ever going to be made, so the
            # reseed perturbs a generator the game never consults. Recorded so
            # a reader of the coverage row can tell that from a game that
            # merely happens to have no stock at this depth.
            chance_free=chance_free(spec.path),
        )

    @pytest.mark.parametrize("seed", manifest())
    def test_provenance_is_derivable_from_every_observers_stream(
        self, seed: int
    ) -> None:
        """The soundness rows of issue #256's no-leak criterion: for every
        zone a consumer reads the Arrival Record of
        (`spec.all_provenance_zones`, derived from the checked AST and the
        Primitive reads rows),
        the engine's (deciding actor, card) sequence equals what EVERY
        observer derives from their own observation log — so the record adds
        nothing beyond what observation entails, which is the executable
        form of "per-observer provenance is derived, never
        stored-then-stripped". Games with no provenance consumer record a
        vacuous cell honestly.

        red under: mis-attribute one recorded arrival (e.g. shift
        `record_actor` by one seat at execute._movement's single-destination
        site) — every observer's derivation disagrees with the record at the
        first play (executed 2026-08-15; see the change's completeness
        ledger in tests/test_arrival_record.py)."""
        spec = self.spec
        zones = spec.all_provenance_zones  # AST-derived call half + registry-derived Primitive half
        if not zones:
            record(spec.short_name, "provenance", seed=seed, zones=0, vacuous=True)
            return
        from .partition import derive_arrivals

        # Walk the greedy line and certify at EVERY node, counting record
        # entries actually compared: one pause can legitimately catch the
        # pile empty (doppelkopf's opening announcement lap), and an
        # empty-vs-empty comparison certifies nothing — the count below is
        # the proof's own vacuity guard. The walk starts after the spec's
        # `provenance_opening` (French Tarot's greedy line never plays a card
        # at all) and its provenance_depth (Skat's first play sits past its
        # whole auction).
        def certify(
            node: int, label: str, engine: list[tuple[Any, str]], r: DecisionNode
        ) -> None:
            for observer in range(len(r.obs_logs)):
                derived = derive_arrivals(r.rs, r.obs_logs[observer], label)
                assert derived == engine, (
                    f"{spec.short_name}: step {node}: P{observer}'s "
                    f"stream derives {derived} for '{label}' but "
                    f"the engine record holds {engine} — the record "
                    f"exposes provenance observation does not entail "
                    f"(or the emission lost a fact)"
                )

        walk = provenance_walk(
            spec, seed, zones, opening_actions(spec, seed), certify
        )
        entries_compared, nodes = walk.entries_compared, walk.nodes
        assert entries_compared > 0, (
            f"{spec.short_name}: the greedy line never put a card in "
            f"{zones} within {nodes} steps — the certificate "
            f"was vacuous; deepen the walk"
        )
        record(
            spec.short_name,
            "provenance",
            seed=seed,
            zones=len(zones),
            opening=render_opening(spec) or "-",
            depth=spec.provenance_depth,
            nodes=nodes,
            entries_compared=entries_compared,
            vacuous=False,
        )

    @pytest.mark.parametrize("seed", manifest())
    def test_wash_hidden_stock_order_is_not_provenance(self, seed: int) -> None:
        """The wash pin (issue #256): washing is an invariance, not an
        operation. At a paused world — the standing residue of every mixing
        event replayed so far (the initial shuffle always; inter-hand
        face-down gathers where the depth crosses a hand) — permute every
        all-hidden stock by a rotation (a DIFFERENT permutation from the
        rng proof's reversal, so the two pins cannot share a blind spot) and
        assert every observer's information state is byte-identical. Legal
        actions are covered by composition, stated here because the direct
        form is not executable: the replay hook fires after the first
        decider's candidates are computed (driver.py's staleness contract),
        so a pause's legal set cannot be recomputed post-mutation — but the
        swap proof's legal-action agreement certifies legal actions are a
        function of the information state, and this pin certifies the
        information state is invariant, so the legal-action set is too.

        red under: append the deck's raw card order to the information
        state (infostate.py) — the rotation moves every observer's state
        (executed 2026-08-15; see tests/test_arrival_record.py's ledger)."""
        spec = self.spec
        _, pause = _advance(spec.path, seed, spec.depth)
        players = range(len(pause.obs_logs))
        before = {
            q: information_state(q, pause.rs, pause.obs_logs[q]) for q in players
        }
        rotated: list[str] = []
        for name, key, zone in zone_instances(pause.rs):
            if all_hidden(pause.rs, name) and len(zone.cards) >= 2:
                zone.cards[:] = zone.cards[1:] + zone.cards[:1]
                rotated.append(name if key is None else f"{name}[{key}]")
        for q in players:
            after = information_state(q, pause.rs, pause.obs_logs[q])
            assert after == before[q], (
                f"{spec.short_name}: P{q}'s information state moved under a "
                f"hidden-stock rotation (rotated {rotated}) — provenance or "
                f"order is leaking through a projection\n"
                f"witness: {first_divergence(before[q], after)}"
            )
        record(
            spec.short_name,
            "wash",
            seed=seed,
            depth=spec.depth,
            stocks_rotated=len(rotated),
            vacuous_stock=(len(rotated) == 0),
            legal_by_composition=True,
        )

    @pytest.mark.parametrize("seed", manifest())
    def test_perfect_recall_logs_are_append_only(self, seed: int) -> None:
        spec = self.spec
        path = spec.path
        _game, space = load(path)
        history: list[int] = []
        r = run(path, seed, ())
        prev: dict[int, tuple[ObservationEvent, ...]] = {}
        steps = 0
        while isinstance(r, DecisionNode) and steps < 40:
            for q, log in r.obs_logs.items():
                if q in prev:
                    assert log[: len(prev[q])] == prev[q], (
                        f"{spec.short_name}: P{q}'s observation log rewrote history"
                    )
                prev[q] = tuple(log)
            history.append(greedy_pick(space, list(r.legal), spec.greedy_prefers))
            r = run(path, seed, tuple(history))
            steps += 1

    @pytest.mark.parametrize("seed", manifest())
    def test_adapter_agrees_with_the_dsl_information_state(self, seed: int) -> None:
        """The readiness proofs run at the DSL level; the partition OpenSpiel
        algorithms actually consume is the registered game's. Walk one line
        and assert the two renderings agree at every step — current player,
        legal actions, and every player's information-state string. Because
        the pyspiel state answers from runs of its own, independent of this
        test's `run` calls, the comparison doubles as a per-game determinism
        check: two independent runs of the same (seed, history) must render
        byte-identically.

        When the spec sets `adapter_terminal_steps` (a game whose greedy line
        ends within an affordable cap), the walk then continues cheaply to the
        end of the game and asserts the DSL and pyspiel TERMINAL RETURNS
        agree; reaching TerminalNode within the cap is itself asserted, so the
        returns comparison cannot rot into dead code. A game whose spec sets
        none records `terminal=False` in the coverage record — its returns
        surface is exercised by the conformance sim and by whatever its own
        proof module adds."""
        spec = self.spec
        game = pyspiel.load_game(spec.short_name)
        _, space = load(spec.path)
        state = game.new_initial_state()
        # A Chance-Free Game opens on its first decision; every other game
        # opens on the root [[shuffle-seed]] draw. Read from the adapter's own
        # source (`replay.chance_free`) rather than re-derived here, so this
        # walk cannot agree with a classification the adapter does not hold.
        if chance_free(spec.path):
            assert not state.is_chance_node()
        else:
            assert state.is_chance_node()
            state.apply_action(seed)

        history: list[int] = []
        r = run(spec.path, seed, ())
        steps = 0
        # Whether the loop below ran at all, which is the only thing that makes
        # the record's `action_strings_compared` true. `steps` cannot answer it:
        # the `adapter_terminal_steps` branch overwrites it with the greedy
        # line's length, and a spec at depth 0 skips the loop entirely while
        # still reaching the record.
        compared = False
        while isinstance(r, DecisionNode) and steps < spec.depth:
            compared = True
            assert not state.is_terminal()
            assert state.current_player() == r.player, (
                f"{spec.short_name}: step {steps}: adapter player "
                f"{state.current_player()} != DSL player {r.player}"
            )
            assert state.legal_actions() == r.legal, (
                f"{spec.short_name}: step {steps}: adapter legal actions disagree"
            )
            # The prompt-facing bytes, from the two implementations. Unlike the
            # world-pair sites this one is discriminating: `action_to_string`
            # goes through the pyspiel state — the call
            # `experiments/llm_eval/referee.py` makes — while `to_string` goes
            # through the DSL-level action space, so an adapter that decorated
            # or localized its rendering would diverge here and nowhere else.
            assert [state.action_to_string(r.player, a) for a in state.legal_actions()] == (
                action_strings(space, r.legal)
            ), (
                f"{spec.short_name}: step {steps}: adapter and DSL action "
                f"renderings disagree — the strings a prompt shows are not the "
                f"strings the DSL-level proofs reason about"
            )
            for q in range(len(r.obs_logs)):
                expected = information_state(q, r.rs, r.obs_logs[q])
                got = state.information_state_string(q)
                assert got == expected, (
                    f"{spec.short_name}: step {steps}: adapter info state for "
                    f"P{q} diverged\nwitness: {first_divergence(expected, got)}"
                )
            action = greedy_pick(space, list(r.legal), spec.greedy_prefers)
            state.apply_action(action)
            history.append(action)
            r = run(spec.path, seed, tuple(history))
            steps += 1
        cap = spec.adapter_terminal_steps
        dsl_returns = r.returns if isinstance(r, TerminalNode) else None
        ended_by = r.ended_by if isinstance(r, TerminalNode) else None
        if cap is not None:
            # Continue the greedy line to the end of the game. The line comes
            # from ONE linear walk rather than a replay per step (`greedy_line`
            # explains why), and its prefix is asserted to be the very line the
            # expensive phase above walked — so the terminal returns compared
            # below belong to the line whose information states were checked,
            # not merely to a line derived the same way.
            line, returns, ended_by = greedy_line(spec.path, seed, cap, spec.greedy_prefers)
            assert list(line[: len(history)]) == history, (
                f"{spec.short_name}: the linear greedy walk diverges from the "
                f"replayed one at step "
                f"{next(i for i, (a, b) in enumerate(zip(line, history)) if a != b)}"
            )
            assert returns is not None, (
                f"{spec.short_name}: greedy line no longer reaches TerminalNode "
                f"within adapter_terminal_steps={cap} — re-measure the line "
                f"and adjust the spec (do not silently drop the returns check)"
            )
            for action in line[len(history):]:
                state.apply_action(action)
            steps = len(line)
            dsl_returns = returns
        if dsl_returns is not None:
            assert state.is_terminal(), (
                f"{spec.short_name}: DSL line terminal but adapter is not"
            )
            assert state.returns() == dsl_returns, (
                f"{spec.short_name}: terminal returns disagree — "
                f"adapter {state.returns()} != DSL {dsl_returns}"
            )
        record(spec.short_name, "adapter", seed=seed, steps=steps,
               terminal=dsl_returns is not None,
               ended_by=None if ended_by is None else ended_by.value,
               returns_compared=dsl_returns is not None,
               action_strings_compared=compared)
