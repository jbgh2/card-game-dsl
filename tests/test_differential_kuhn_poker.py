"""Differential validation: cardlang Kuhn poker against OpenSpiel's NATIVE
`kuhn_poker`, over the whole tree, through the hidden-information walker
(`tests/native_partition_oracle.py`).

The pairing. Native deals by two chance nodes, one per seat, whose outcome is
the card's rank index (J, Q, K as 0, 1, 2); `_deals` finds one seed per deal
of ours and reads the two hands off the world to name those outcomes. Native
has two actions, Pass (0) and Bet (1): our `check` and `fold` are its Pass,
our `bet` and `call` its Bet. The map is two-to-one over the vocabulary and
one-to-one at every node, which the walker checks at each node.

Completeness ledger:
- property:  at every node of every deal, our game and the native one agree
             on the player to move, the legal actions under the map and the
             returns; and each seat's information-state strings split the
             decision nodes exactly as the native game's do.
- domain:    every deal (two of three cards, in seat order) crossed with
             every betting line; `PLANTS` for the faults.
- registry:  `_deals`, which refuses to return fewer deals than the deck
             admits; `cardlang.runtime.observe.ZONE_PROJECTIONS`, whose
             levels the plants swap.
- held by:   Derived and Pinned.
- does not prove: anything about the strings' spelling, which the two games
             do not share; information states at terminal nodes; that the
             native game is Kuhn poker as Kuhn wrote it (it is the oracle).
- red under: each member of `PLANTS`, run by `test_a_planted_fault_reddens`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from itertools import permutations
import pytest

pyspiel = pytest.importorskip("pyspiel")

import cardlang.openspiel.game  # noqa: F401  (registers our games)
from cardlang.openspiel import paused
from cardlang.openspiel.replay import DecisionNode, run
from cardlang.runtime import observe
from cardlang.runtime.state import RuntimeState
from cardlang.stdlib.zones import ProjectionLevel

from tests.native_partition_oracle import Deal, Kind, assert_agrees, walk
from tests.openspiel_ready.harness import GAMES_DIR

PATH = str(GAMES_DIR / "kuhn-poker.cardlang")
OURS = "cardlang_kuhn_poker"
NATIVE = "kuhn_poker"
TO_NATIVE = {"check": 0, "fold": 0, "bet": 1, "call": 1}
RANKS = "JQK"


def _deals() -> list[Deal]:
    found: dict[tuple[int, ...], Deal] = {}
    wanted = len(list(permutations(range(len(RANKS)), 2)))
    for seed in range(500):
        root = run(PATH, seed, ())
        assert isinstance(root, DecisionNode)
        hands = [str(c) for q in range(2) for c in root.rs.zones.instance("hand", q).cards]
        ranks = tuple(RANKS.index(card[0]) for card in hands)
        found.setdefault(ranks, Deal("".join(hands), seed, ranks))
        if len(found) == wanted:
            break
    assert len(found) == wanted, f"{len(found)} of {wanted} Kuhn deals found: {sorted(found)}"
    return [found[key] for key in sorted(found)]


@contextmanager
def planted(zone_type: str, level: ProjectionLevel) -> Iterator[None]:
    """Every zone of `zone_type` is seen at `level` by every seat."""
    real = observe.projection_for

    def bent(
        rs: RuntimeState, zone_name: str, key: int | str | None, observer: int
    ) -> ProjectionLevel:
        if rs.zones.zone_type[zone_name] == zone_type:
            return level
        return real(rs, zone_name, key, observer)

    paused.clear()
    observe.projection_for = bent
    try:
        yield
    finally:
        observe.projection_for = real
        paused.clear()


def test_kuhn_agrees_with_native_at_every_node() -> None:
    result = walk(pyspiel.load_game(OURS), pyspiel.load_game(NATIVE), TO_NATIVE, _deals())
    assert_agrees(result)
    assert (result.decisions, result.terminals) == (24, 30)
    assert result.classes(0) == result.classes(1) == (12, 12)


PLANTS: dict[str, tuple[str, ProjectionLevel, Kind]] = {
    "a hand is shown to every seat": ("Hand", "identity", "ours finer"),
    "a hand is hidden from its owner": ("Hand", "count_only", "ours coarser"),
}


@pytest.mark.parametrize("fault", PLANTS)
def test_a_planted_fault_reddens(fault: str) -> None:
    zone_type, level, kind = PLANTS[fault]
    with planted(zone_type, level):
        result = walk(pyspiel.load_game(OURS), pyspiel.load_game(NATIVE), TO_NATIVE, _deals())
    assert {d.kind for d in result.disagreements} == {kind}, result.disagreements


def test_a_wrong_action_map_reddens() -> None:
    """red under: `fold` mapped to native's Bet, beside `call`."""
    bent = TO_NATIVE | {"fold": 1}
    result = walk(pyspiel.load_game(OURS), pyspiel.load_game(NATIVE), bent, _deals())
    assert {d.kind for d in result.disagreements} == {"two actions on one native id"}


def test_a_wrong_deal_reddens() -> None:
    """red under: the two seats' native cards exchanged."""
    bent = [Deal(d.label, d.seed, d.native_chance[::-1]) for d in _deals()]
    result = walk(pyspiel.load_game(OURS), pyspiel.load_game(NATIVE), TO_NATIVE, bent)
    assert "returns" in {d.kind for d in result.disagreements}, result.disagreements
