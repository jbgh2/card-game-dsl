"""Differential validation: cardlang Oh Hell against OpenSpiel's NATIVE
`oh_hell`, over sampled lines of the first hand, through the
hidden-information walker (`tests/native_partition_oracle.py`).

The pairing. Native is loaded for four seats with `num_tricks_fixed=10`, our
first hand's size. Its chance nodes are the hand size, the dealer, forty
cards dealt card `i` to seat `i mod 4`, and the turned-up trump; `_deal`
reads our dealer, hands and trump indicator to name them. A bid `n` is
native id `52 + n` and a card is rank by suit. Native ends with the hand;
ours deals the next, so every line is cut there and
`test_the_hand_scores_as_native_pays` holds our score to the native payoff
across the cut.

No action of this game is hidden, so two lines of one deal never look alike
to any seat. The nodes a seat cannot tell apart come from the deals alike to
it alone: two cards exchanged among the other hands and the undealt stock,
played by the same strings while they stay legal.

Completeness ledger:
- property:  on every sampled line of the first hand, our game and the native
             one agree on the player to move and the legal actions under the
             map (the dealer's forbidden bid among them), the hand runs its
             full length in both, and each seat's score is the native
             payoff; each mover's information-state strings split the
             sampled nodes as the native game's do.
- domain:    `SEEDS` deals; per deal `LINES` seeded uniform lines and `FORKS`
             siblings of each; per deal and seat one deal alike to that
             seat, replaying the same lines. `PLANTS` and `BENDS` for the
             faults.
- registry:  the samplers above; `cardlang.stdlib.zones.ZONE_PROJECTIONS`,
             whose levels `PLANTS` swap; the game's own text, which `BENDS`
             edit.
- held by:   Derived and Pinned.
- does not prove: any line outside the sample; anything past the first hand
             (the shrinking and growing hands, the dealer's rotation, the
             game's end); what a seat that is not to move can tell apart;
             that the native game is Oh Hell as Pagat gives it (it is the
             oracle, and a disagreement is settled against Pagat).
- red under: each member of `PLANTS` and of `BENDS`, and the bent pairings
             below.
- measured:  2026-12-31, this module's sample: 360 lines, 10,741 paired
             decisions, no disagreement; the dealer is forbidden a bid on 39
             lines; per seat 663 to 802 nodes share a native string with
             another.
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

PATH = str(GAMES_DIR / "oh-hell.cardlang")
OURS = "cardlang_oh_hell"
SEATS = 4
TRICKS = 10
NATIVE_PARAMETERS = {"players": SEATS, "num_tricks_fixed": TRICKS}
RANKS = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")
SUITS = "\u2663\u2666\u2660\u2665"
CARD = {rank + suit: 4 * r + s for r, rank in enumerate(RANKS) for s, suit in enumerate(SUITS)}
TO_NATIVE = CARD | {str(bid): 52 + bid for bid in range(TRICKS + 1)}
HAND_DECISIONS = SEATS + SEATS * TRICKS
SEEDS = range(12)
LINES, FORKS = 2, 2
PLANT_SEEDS = range(3)
ENDS_ALONE: tuple[Side, ...] = ("native",)


def _native() -> Any:
    return pyspiel.load_game("oh_hell", NATIVE_PARAMETERS)


def _script(deal: Deal) -> tuple[Outcome, ...]:
    script: tuple[Outcome, ...] = deal.ours._script if deal.ours is not None else ()
    return script


def _deal(label: str, seed: int, script: tuple[Outcome, ...] = (), follows: str = "") -> Deal:
    root = run(PATH, seed, (), script=script)
    assert isinstance(root, DecisionNode)
    dealer = root.rs.frames[1]["dealer"]
    held = world(PATH, seed, script)
    hands = [held[("hand", seat)] for seat in range(SEATS)]
    assert {len(hand) for hand in hands} == {TRICKS}, hands
    (trump,) = held[("trump_indicator", None)]
    cards = tuple(CARD[hands[seat][i]] for i in range(TRICKS) for seat in range(SEATS))
    ours = opened(pyspiel.load_game(OURS), seed, script) if script else None
    return Deal(label, seed, (TRICKS, dealer, *cards, CARD[trump]), ours, follows)


@cache
def _deals(seeds: range) -> tuple[Deal, ...]:
    """Each seed's deal, then for each seat a deal that seat cannot tell from
    it: two cards exchanged among the other hands and the undealt stock."""
    found: list[Deal] = []
    for seed in seeds:
        base = _deal(f"seed{seed}", seed)
        found.append(base)
        for seat in range(SEATS):
            hidden: list[Place] = [("hand", other) for other in range(SEATS) if other != seat]
            hidden.append(("deck", None))
            script = alike(PATH, seed, hidden, random.Random(f"oh hell/{seed}/{seat}"))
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


def test_oh_hell_agrees_with_native_on_every_sampled_line() -> None:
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
    """Native pays each seat its tricks, and ten more for a bid made exactly;
    ours has added the same to the seat's score when the next hand's first
    decision comes."""
    result = _green()
    made = 0
    for cut in result.cuts:
        after = run(PATH, cut.deal.seed, cut.actions, script=_script(cut.deal))
        assert isinstance(after, DecisionNode)
        scores = after.rs.frames[0]["score"]
        assert [scores[seat] for seat in range(SEATS)] == list(cut.returns), cut.line
        made += any(paid >= 10 for paid in cut.returns)
    assert result.cuts and made > 0


def _hooked(result: Walk) -> int:
    """The sampled lines on which the dealer was forbidden a bid: the first
    three bids leave a number from nothing to the hand's size to forbid."""
    return sum(sum(int(bid) for bid in cut.line[: SEATS - 1]) <= TRICKS for cut in result.cuts)


def test_the_sample_reaches_the_dealers_forbidden_bid() -> None:
    assert _hooked(_green()) > 0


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


HOOK = (
    "bid[t] := choose integer in 0 .. hand_size up to 10\n                    excluding hand_size - total_bid",
    "bid[t] := choose integer in 0 .. hand_size up to 10",
)
BENDS: dict[str, tuple[str, str]] = {
    "the dealer bids first": (
        "turns t from dealer offset_by left over players where not has_bid[player]",
        "turns t from dealer over players where not has_bid[player]",
    ),
    "the dealer leads": (
        "leader := dealer offset_by left             // eldest hand leads",
        "leader := dealer",
    ),
    "a seat need not follow suit": (
        "active_rules: [MustFollowSuit]",
        "active_rules: []",
    ),
    "trumps do not beat the led suit": (
        "winner highest_trump_or_led_suit trump trump_suit",
        "winner highest_of_led_suit",
    ),
}


@pytest.mark.parametrize("fault", BENDS)
def test_a_bent_rule_reddens(fault: str, tmp_path: Path) -> None:
    old, new = BENDS[fault]
    stem = "oh_hell_bent_" + str(list(BENDS).index(fault))
    result = _sample(PLANT_SEEDS, bent_game(tmp_path, PATH, stem, old, new))
    assert {"legal actions", "player to move"} & {d.kind for d in result.disagreements}, (
        result.disagreements[:3]
    )


def test_a_dealer_free_to_bid_any_number_reddens(tmp_path: Path) -> None:
    """red under: the dealer's forbidden bid removed. Run over the whole
    sample, since only a line that reaches the forbidden bid can tell."""
    result = _sample(SEEDS, bent_game(tmp_path, PATH, "oh_hell_bent_hook", *HOOK))
    assert {d.kind for d in result.disagreements} == {"legal actions"}, result.disagreements[:3]


def test_a_wrong_action_map_reddens() -> None:
    """red under: the two of clubs and the two of diamonds exchanged."""
    clubs, diamonds = "2" + SUITS[0], "2" + SUITS[1]
    bent = TO_NATIVE | {clubs: TO_NATIVE[diamonds], diamonds: TO_NATIVE[clubs]}
    result = _sample(PLANT_SEEDS, to_native=bent)
    assert "legal actions" in {d.kind for d in result.disagreements}, result.disagreements[:3]


def test_a_wrong_dealer_reddens() -> None:
    """red under: the native dealer one seat on from ours."""
    bent = [
        Deal(d.label, d.seed, (TRICKS, (d.native_chance[1] + 1) % SEATS, *d.native_chance[2:]), d.ours, d.follows)
        for d in _deals(PLANT_SEEDS)
    ]
    result = sample(
        pyspiel.load_game(OURS), _native(), TO_NATIVE, bent, LINES, FORKS,
        may_end_alone=ENDS_ALONE, recall=True, movers=True,
    )
    assert "player to move" in {d.kind for d in result.disagreements}, result.disagreements[:3]
