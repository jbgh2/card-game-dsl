"""Differential validation: cardlang Leduc poker against OpenSpiel's NATIVE
`leduc_poker`, over the whole tree, through the hidden-information walker
(`tests/native_partition_oracle.py`).

The pairing. Native deals by chance nodes: one private card per seat at the
root, then the public card when the first betting round closes. A native
card is an id whose rank is `id // 2`; `_deals` finds one seed of ours per
(private, private, public) triple, reading the two hands off the world at
the root and the public card off the board after both seats check, and
numbers each rank's two cards in sorted order. Native has three actions,
Fold (0), Call (1) and Raise (2): our `check` and `call` are its Call, our
`bet` and `raise` its Raise.

Completeness ledger:
- property:  at every node of every deal, our game and the native one agree
             on the player to move, the legal actions under the map and the
             returns; and each seat's information-state strings split the
             decision nodes exactly as the native game's do, the public card
             included.
- domain:    every ordered triple of distinct cards from the deck crossed
             with every betting line; `PLANTS` for the faults.
- registry:  `_deals`, which refuses to return fewer triples than the deck
             admits; `cardlang.runtime.observe.ZONE_PROJECTIONS`, whose
             levels the plants swap.
- held by:   Derived and Pinned.
- does not prove: anything about the strings' spelling, which the two games
             do not share; information states at terminal nodes; that the
             native game is Leduc poker as its authors wrote it (it is the
             oracle); that a seed's public card is the same on a line other
             than check-check, except through the returns and the partition
             every such line is compared on.
- red under: each member of `PLANTS`, run by `test_a_planted_fault_reddens`
             over the deals of `PLANT_DEALS`.
"""

from __future__ import annotations

from functools import cache
from itertools import permutations

import pytest

pyspiel = pytest.importorskip("pyspiel")

import cardlang.openspiel.game  # noqa: F401  (registers our games)
from cardlang.openspiel.replay import DecisionNode, load, run
from cardlang.stdlib.zones import ProjectionLevel

from tests.native_partition_oracle import Deal, Kind, assert_agrees, walk
from tests.openspiel_ready.harness import GAMES_DIR
from tests.test_differential_kuhn_poker import planted

PATH = str(GAMES_DIR / "leduc-poker.cardlang")
OURS = "cardlang_leduc_poker"
NATIVE = "leduc_poker"
TO_NATIVE = {"fold": 0, "check": 1, "call": 1, "bet": 2, "raise": 2}
RANKS = "JQK"
DECK = 2 * len(RANKS)


@cache
def _deals() -> tuple[Deal, ...]:
    _, space = load(PATH)
    check = next(a for a in range(space.num_distinct_actions) if space.to_string(a) == "check")
    wanted = len(list(permutations(range(DECK), 3)))
    seen: dict[tuple[str, str, str], int] = {}
    cards: set[str] = set()
    for seed in range(20000):
        root = run(PATH, seed, ())
        assert isinstance(root, DecisionNode)
        hands = [str(c) for q in range(2) for c in root.rs.zones.instance("hand", q).cards]
        cards.update(hands)
        cards.update(str(c) for c in root.rs.zones.single("deck").cards)
        after = run(PATH, seed, (check, check))
        assert isinstance(after, DecisionNode)
        (public,) = (str(c) for c in after.rs.zones.single("board").cards)
        seen.setdefault((hands[0], hands[1], public), seed)
        if len(seen) == wanted:
            break
    assert len(seen) == wanted, f"{len(seen)} of {wanted} Leduc deals found"
    assert len(cards) == DECK, sorted(cards)
    ids: dict[str, int] = {}
    for rank_index, rank in enumerate(RANKS):
        low, high = sorted(card for card in cards if card.startswith(rank))
        ids[low], ids[high] = 2 * rank_index, 2 * rank_index + 1
    return tuple(
        Deal(f"{a}{b}|{c}", seed, (ids[a], ids[b], ids[c]))
        for (a, b, c), seed in sorted(seen.items())
    )


def test_leduc_agrees_with_native_at_every_node() -> None:
    result = walk(pyspiel.load_game(OURS), pyspiel.load_game(NATIVE), TO_NATIVE, _deals())
    assert_agrees(result)
    assert (result.decisions, result.terminals) == (4320, 5880)
    assert result.classes(0) == result.classes(1) == (936, 936)


PLANTS: dict[str, tuple[str, ProjectionLevel, Kind]] = {
    "a hand is shown to every seat": ("Hand", "identity", "ours finer"),
    "the stock shows the cards still to come": ("Deck", "identity", "ours finer"),
    "the public card is face down": ("Discard", "count_only", "ours coarser"),
    "a hand is hidden from its owner": ("Hand", "count_only", "ours coarser"),
}
# One private pair with each public card it admits: enough for a seat to be
# told apart or held together wrongly, at a fraction of the whole tree.
PLANT_DEALS = 24


@pytest.mark.parametrize("fault", PLANTS)
def test_a_planted_fault_reddens(fault: str) -> None:
    zone_type, level, kind = PLANTS[fault]
    with planted(zone_type, level):
        result = walk(
            pyspiel.load_game(OURS), pyspiel.load_game(NATIVE), TO_NATIVE, _deals()[:PLANT_DEALS]
        )
    assert {d.kind for d in result.disagreements} == {kind}, result.disagreements
