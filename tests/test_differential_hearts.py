"""Differential validation: cardlang Hearts against OpenSpiel's NATIVE
`hearts`, over sampled lines of the first hand, through the
hidden-information walker (`tests/native_partition_oracle.py`).

The pairing. Native is loaded with `no_pts_on_first_trick=False` and
`qs_breaks_hearts=False`, the two parameters whose defaults our variant does
not play. Its first chance node is the pass direction, held to Left as our
first hand passes; the next fifty-two deal card `i` to seat `i mod 4`, so
`_deal` reads our four hands and interleaves them. A card is one native id,
rank by suit, for a pass pick and a play alike. Native ends with the hand;
ours offers the shooter's choice or deals the next hand, so every line is
cut there and `test_the_hand_scores_as_native_pays` holds our score to the
native payoff across the cut.

Two readings of the native string, both made by the walker under a flag:
native forgets the order of a seat's own pass picks, so its partition is
refined by the seat's own actions (`recall`); and a seat our game has not
yet asked for its simultaneous picks reads as not yet asked, so a seat's
strings are compared where it moves (`movers`).

Completeness ledger:
- property:  on every sampled line of the first hand, our game and the native
             one agree on the player to move and the legal actions under the
             map, the hand runs its full length in both, and the points each
             seat takes are the native payoff's; each mover's
             information-state strings split the sampled nodes as the native
             game's do.
- domain:    `SEEDS` deals; per deal `LINES` seeded uniform lines and `FORKS`
             siblings of each, differing by one choice; per deal and seat
             one deal alike to that seat (two cards exchanged between the
             other hands), replaying the same lines. `PLANTS` and `BENDS`
             for the faults.
- registry:  the samplers above; `cardlang.stdlib.zones.ZONE_PROJECTIONS`,
             whose levels `PLANTS` swap; the game's own text, which `BENDS`
             edit.
- held by:   Derived and Pinned.
- does not prove: any line outside the sample, which is a vanishing part of
             the hand's tree; anything past the first hand (the later pass
             directions, the game's end at 100, crediting the shooter); what a seat that is not to move can
             tell apart; the order in which a seat recalls its own picks;
             that the native game is Hearts as Pagat gives it (it is the
             oracle, and a disagreement is settled against Pagat).
- red under: each member of `PLANTS` and of `BENDS`, and the two bent
             pairings below.
- measured:  2026-12-31, this module's sample: 600 lines, 27,855 paired
             decisions, no disagreement; per seat 1,162 to 1,692 nodes share a
             native string with another.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
import random
from typing import Any

import pytest

pyspiel = pytest.importorskip("pyspiel")

import cardlang.openspiel.game  # noqa: F401  (registers our games)
from cardlang.openspiel.replay import DecisionNode, run
from cardlang.runtime.chance import Outcome
from cardlang.stdlib.zones import ProjectionLevel

from tests.native_pairing import Place, alike, bent_game, opened, world
from tests.native_partition_oracle import Deal, Kind, Side, Walk, assert_agrees, sample
from tests.openspiel_ready.harness import GAMES_DIR
from tests.test_differential_kuhn_poker import planted

PATH = str(GAMES_DIR / "hearts.cardlang")
OURS = "cardlang_hearts"
NATIVE_PARAMETERS = {"no_pts_on_first_trick": False, "qs_breaks_hearts": False}
SEATS = 4
PASS_LEFT = 1
RANKS = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")
SUITS = "\u2663\u2666\u2665\u2660"
TO_NATIVE = {rank + suit: 4 * r + s for r, rank in enumerate(RANKS) for s, suit in enumerate(SUITS)}
HAND_DECISIONS = 3 * SEATS + 52
SEEDS = range(12)
LINES, FORKS = 2, 4
PLANT_SEEDS = range(3)
ENDS_ALONE: tuple[Side, ...] = ("native",)


def _native() -> Any:
    return pyspiel.load_game("hearts", NATIVE_PARAMETERS)


def _deal(label: str, seed: int, script: tuple[Outcome, ...] = (), follows: str = "") -> Deal:
    held = world(PATH, seed, script)
    hands = [held[("hand", seat)] for seat in range(SEATS)]
    assert {len(hand) for hand in hands} == {13}, hands
    cards = tuple(TO_NATIVE[hands[seat][i]] for i in range(13) for seat in range(SEATS))
    ours = opened(pyspiel.load_game(OURS), seed, script) if script else None
    return Deal(label, seed, (PASS_LEFT, *cards), ours, follows)


@cache
def _deals(seeds: range) -> tuple[Deal, ...]:
    """Each seed's deal, then for each seat a deal that seat cannot tell from
    it: two cards exchanged between the other three hands."""
    found: list[Deal] = []
    for seed in seeds:
        base = _deal(f"seed{seed}", seed)
        found.append(base)
        for seat in range(SEATS):
            hidden: list[Place] = [("hand", other) for other in range(SEATS) if other != seat]
            script = alike(PATH, seed, hidden, random.Random(f"hearts/{seed}/{seat}"))
            found.append(_deal(f"seed{seed}~{seat}", seed, script, base.label))
    return tuple(found)


def _sample(seeds: range, ours: str = OURS, to_native: dict[str, int] = TO_NATIVE) -> Walk:
    return sample(
        pyspiel.load_game(ours), _native(), to_native, _deals(seeds), LINES, FORKS,
        may_end_alone=ENDS_ALONE, recall=True, movers=True,
    )


@cache
def _green() -> Walk:
    return _sample(SEEDS)


def test_hearts_agrees_with_native_on_every_sampled_line() -> None:
    result = _green()
    assert_agrees(result)
    assert set(result.lines) == {HAND_DECISIONS}
    assert len(result.lines) == len(SEEDS) * (1 + SEATS) * LINES * (1 + FORKS)
    assert {cut.ended for cut in result.cuts} == {"native"} and result.terminals == 0


def test_every_seat_meets_nodes_the_native_game_cannot_tell_apart() -> None:
    """The partition comparison is live: each seat has paired nodes that share
    a native string, which is where a leak would show as `ours finer`."""
    result = _green()
    assert all(result.shared(seat) > 0 for seat in range(SEATS)), [
        result.shared(seat) for seat in range(SEATS)
    ]


def test_the_hand_scores_as_native_pays() -> None:
    """Native pays each seat 26 less the points it took. Ours has added those
    points to each score when the next hand's first decision comes, unless a
    seat took all 26: then that seat is offered the shooter's choice, and
    charging the others is the scoring native pays."""
    result = _green()
    game = pyspiel.load_game(OURS)
    shot = 0
    for cut in result.cuts:
        points = [26 - int(paid) for paid in cut.returns]
        script = cut.deal.ours._script if cut.deal.ours is not None else ()
        history = cut.actions
        if sorted(points) == [0, 26, 26, 26]:
            shot += 1
            state = opened(game, cut.deal.seed, script)
            for action in history:
                state.apply_action(action)
            shooter = state.current_player()
            assert points[shooter] == 0, (cut.deal.label, cut.line)
            offered = {state.action_to_string(shooter, a): a for a in state.legal_actions()}
            assert set(offered) == {"charge_the_others", "credit_the_shooter"}, offered
            history += (offered["charge_the_others"],)
        after = run(PATH, cut.deal.seed, history, script=script)
        assert isinstance(after, DecisionNode)
        scores = after.rs.frames[0]["cumulative_score"]
        assert [scores[seat] for seat in range(SEATS)] == points, (cut.deal.label, cut.line)
    assert result.cuts and shot > 0


PLANTS: dict[str, tuple[str, ProjectionLevel, Kind]] = {
    "a hand is shown to every seat": ("Hand", "identity", "ours finer"),
    "a hand is hidden from its owner": ("Hand", "count_only", "ours coarser"),
}


@pytest.mark.parametrize("fault", PLANTS)
def test_a_planted_visibility_fault_reddens(fault: str) -> None:
    zone_type, level, kind = PLANTS[fault]
    with planted(zone_type, level):
        result = _sample(PLANT_SEEDS)
    assert {d.kind for d in result.disagreements} == {kind}, result.disagreements[:3]


BENDS: dict[str, tuple[str, str]] = {
    "any card may open the first trick": (
        "active_rules: [MustFollowSuit, MustLeadTwoOfClubs]",
        "active_rules: [MustFollowSuit]",
    ),
    "hearts may be led before they are broken": (
        "active_rules: [+ NoLeadingSuitUntilBroken(hearts)]",
        "active_rules: []",
    ),
    "a seat need not follow suit": (
        "active_rules: [MustFollowSuit, MustLeadTwoOfClubs]",
        "active_rules: [MustLeadTwoOfClubs]",
    ),
    "the first hand passes to the right": (
        "rotate pass_direction through [left, right, across, hold]",
        "rotate pass_direction through [right, left, across, hold]",
    ),
    "the seat left of the trick's winner leads next": (
        "leader := winner\n",
        "leader := winner offset_by left\n",
    ),
}


@pytest.mark.parametrize("fault", BENDS)
def test_a_bent_rule_reddens(fault: str, tmp_path: Path) -> None:
    old, new = BENDS[fault]
    stem = "hearts_bent_" + str(list(BENDS).index(fault))
    result = _sample(PLANT_SEEDS, bent_game(tmp_path, PATH, stem, old, new))
    assert {"legal actions", "player to move"} & {d.kind for d in result.disagreements}, (
        result.disagreements[:3]
    )


def test_a_wrong_action_map_reddens() -> None:
    """red under: the two of clubs and the two of diamonds exchanged."""
    clubs, diamonds = "2" + SUITS[0], "2" + SUITS[1]
    bent = TO_NATIVE | {clubs: TO_NATIVE[diamonds], diamonds: TO_NATIVE[clubs]}
    result = _sample(PLANT_SEEDS, to_native=bent)
    assert "legal actions" in {d.kind for d in result.disagreements}, result.disagreements[:3]


def test_a_wrong_pass_direction_reddens() -> None:
    """red under: the native pass direction held to Right."""
    right = 3
    bent = [Deal(d.label, d.seed, (right, *d.native_chance[1:]), d.ours, d.follows) for d in _deals(PLANT_SEEDS)]
    result = sample(
        pyspiel.load_game(OURS), _native(), TO_NATIVE, bent, LINES, FORKS,
        may_end_alone=ENDS_ALONE, recall=True, movers=True,
    )
    assert "legal actions" in {d.kind for d in result.disagreements}, result.disagreements[:3]
