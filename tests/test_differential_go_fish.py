"""Differential validation: cardlang Go Fish against OpenSpiel's NATIVE
`go_fish`, over sampled lines of the whole game, through the
hidden-information walker (`tests/native_partition_oracle.py`).

The pairing. Native is loaded for four seats with `end_on_first_out=True`.
It plays with ranks alone: a chance outcome is the rank dealt or drawn, five
to seat 0, then five to seat 1 and on, then one per draw from the stock.
`_deal` reads our hands and our stock in the order ours draws it and names
their ranks. An ask of seat `t` for rank `r` is native id `13 t + r`.

The endings. Pagat ends the game when a hand is empty or the stock runs
out, and so does ours. Native ends when the seat asking empties its own
hand, and there both games end: native pays the seats with the most books
and ours pays each seat its books, so `_same_winners` holds the two payoffs
to one set of winners. Native plays on when the stock runs out, and when a
seat hands over its last card to an ask; ours ends at both, as Pagat does.
Such a line is cut, and `test_a_line_ours_ends_alone_ends_as_pagat_says`
holds every cut to one of those two states of the native game and to the
book counts the native game shows.

Native shows every seat the rank of every card drawn from the stock. Pagat
has the asker show a drawn card when it is the rank asked for and keep it
otherwise, which is what ours shows, so `_as_pagat_shows` blanks the rank of
a draw that missed before a native string is compared.

Native shows a seat the asks made since its own last turn and nothing
older, so its partition is refined by what the seat was shown at its own
earlier turns (`recall`). No action of this game is hidden: the nodes a seat
cannot tell apart come from the deals alike to it alone, two cards of
different ranks exchanged among the other hands and the stock.

Completeness ledger:
- property:  on every sampled line, our game and the native one agree on the
             player to move and the legal actions under the map, so on every
             hit, miss, draw, go-again and book that later asks depend on;
             a line both end has one set of winners, and a line ours ends
             alone has an empty stock or an empty hand in the native game,
             and native's book counts; each mover's
             information-state strings split the sampled nodes as the native
             game's do.
- domain:    `SEEDS` deals; per deal `LINES` seeded uniform lines and `FORKS`
             siblings of each; per deal and seat one deal alike to that
             seat, replaying the same lines. `PLANTS` and `BENDS` for the
             faults.
- registry:  the samplers above; `cardlang.stdlib.zones.ZONE_PROJECTIONS`,
             whose levels `PLANTS` swap; the game's own text, which `BENDS`
             edit.
- held by:   Derived and Pinned.
- does not prove: any line outside the sample; anything about suits, which
             the native game does not have, so a seat shown the suit of a
             card it should not see is not caught here; a book dealt
             complete, which no sampled deal held; what a seat that is not to
             move can tell apart; that the native game is Go Fish as Pagat
             gives it (it is the oracle, and a disagreement is settled
             against Pagat).
- red under: each member of `PLANTS` and of `BENDS`, and the bent pairings
             below.
- measured:  2026-12-31, this module's sample: 360 lines, 13,110 paired
             decisions, no disagreement; 9 lines end in both games and 351
             in ours alone; per seat 439 to 610 nodes share a native string
             with another.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import cache
from pathlib import Path
import random
from typing import Any
import re

import pytest

pyspiel = pytest.importorskip("pyspiel")

import cardlang.openspiel.game  # noqa: F401  (registers our games)
from cardlang.runtime.chance import Outcome
from cardlang.stdlib.zones import ProjectionLevel

from tests.native_pairing import Place, alike, bent_game, opened, world
from tests.native_partition_oracle import Deal, Kind, Side, Walk, assert_agrees, sample
from tests.openspiel_ready.harness import GAMES_DIR
from tests.test_differential_kuhn_poker import planted

PATH = str(GAMES_DIR / "go-fish.cardlang")
OURS = "cardlang_go_fish"
SEATS = 4
NATIVE_PARAMETERS = {"players": SEATS, "end_on_first_out": True}
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
TO_NATIVE = {
    f"ask({target},{rank})": len(RANKS) * target + r
    for target in range(SEATS)
    for r, rank in enumerate(RANKS)
}
SEEDS = range(12)
LINES, FORKS = 2, 2
PLANT_SEEDS = range(3)
ENDS_ALONE: tuple[Side, ...] = ("ours",)


def _native() -> Any:
    return pyspiel.load_game("go_fish", NATIVE_PARAMETERS)


def _rank(card: str) -> str:
    return card[:-1]


def _deal(label: str, seed: int, script: tuple[Outcome, ...] = (), follows: str = "") -> Deal:
    held = world(PATH, seed, script)
    cards = [card for seat in range(SEATS) for card in held[("hand", seat)]]
    assert len(cards) == 5 * SEATS and not any(held[("book", seat)] for seat in range(SEATS))
    cards.extend(held[("deck", None)])
    ours = opened(pyspiel.load_game(OURS), seed, script) if script else None
    return Deal(label, seed, tuple(RANKS.index(_rank(card)) for card in cards), ours, follows)


@cache
def _deals(seeds: range) -> tuple[Deal, ...]:
    """Each seed's deal, then for each seat a deal that seat cannot tell from
    it: two cards of different ranks exchanged among the other hands and the
    stock. Two cards of one rank would be one deal to the native game."""
    found: list[Deal] = []
    for seed in seeds:
        base = _deal(f"seed{seed}", seed)
        found.append(base)
        for seat in range(SEATS):
            hidden: list[Place] = [("hand", other) for other in range(SEATS) if other != seat]
            hidden.append(("deck", None))
            script = alike(
                PATH, seed, hidden, random.Random(f"go fish/{seed}/{seat}"),
                unlike=lambda one, other: _rank(one) != _rank(other),
            )
            found.append(_deal(f"seed{seed}~{seat}", seed, script, base.label))
    return tuple(found)


def _same_winners(ours: Sequence[float], native: Sequence[float]) -> bool:
    """Ours pays books and native pays the winners: the seats ours pays most
    are the seats native pays most."""
    return [paid == max(ours) for paid in ours] == [paid == max(native) for paid in native]


DRAW = re.compile(r"^(\d+) asked -3 for (\d+) recieved 1\n(\d+) asked (\d+) for (\d+)$", re.M)


def _as_pagat_shows(native: str) -> str:
    """The native string with the rank of a drawn card blanked wherever it is
    not the rank the drawer had just asked for. Native lists the newest
    event first, so a draw stands on the line above the ask that missed."""

    def blank(found: re.Match[str]) -> str:
        drawer, drawn, asker, target, asked = found.groups()
        assert drawer == asker, native
        if drawn == asked:
            return found.group(0)
        return f"{drawer} asked -3 for ? recieved 1\n{asker} asked {target} for {asked}"

    return DRAW.sub(blank, native)


def _sample(
    seeds: range,
    ours: str = OURS,
    to_native: dict[str, int] = TO_NATIVE,
    deals: Sequence[Deal] | None = None,
) -> Walk:
    return sample(
        pyspiel.load_game(ours), _native(), to_native,
        _deals(seeds) if deals is None else deals, LINES, FORKS,
        may_end_alone=ENDS_ALONE, paid=_same_winners, recall=True, movers=True,
        read=_as_pagat_shows,
    )


@cache
def _green() -> Walk:
    return _sample(SEEDS)


def test_go_fish_agrees_with_native_on_every_sampled_line() -> None:
    result = _green()
    assert_agrees(result)
    assert len(result.lines) == len(SEEDS) * (1 + SEATS) * LINES * (1 + FORKS)
    assert {cut.ended for cut in result.cuts} == {"ours"}


def test_the_sample_holds_both_endings() -> None:
    """Some lines end in both games as a hand empties, and some in ours alone
    as the stock runs out."""
    result = _green()
    assert result.terminals > 0 and result.cuts


def test_every_seat_meets_nodes_the_native_game_cannot_tell_apart() -> None:
    """The partition comparison is live: each seat has paired nodes that share
    a native string, which is where a leak would show as `ours finer`."""
    result = _green()
    assert all(result.shared(seat) > 0 for seat in range(SEATS)), [
        result.shared(seat) for seat in range(SEATS)
    ]


def test_a_line_ours_ends_alone_ends_as_pagat_says() -> None:
    """Where ours ends and native plays on, native has drawn the whole stock
    or shows a seat holding no card, and the books native shows each seat
    holding are what ours pays."""
    native = _native()
    stock_out = hand_out = 0
    for cut in _green().cuts:
        twin = native.new_initial_state()
        pending = list(cut.deal.native_chance)
        for name in ("", *cut.line):
            if name:
                twin.apply_action(TO_NATIVE[name])
            while twin.is_chance_node() and pending:
                twin.apply_action(pending.pop(0))
        assert not twin.is_chance_node() and not twin.is_terminal(), cut.line
        shown = re.findall(r"player \d+ cards (\d+) books (\d+)", twin.information_state_string(0))
        assert [float(books) for _, books in shown] == list(cut.returns), (cut.line, shown)
        if pending:
            assert "0" in [cards for cards, _ in shown], (cut.deal.label, cut.line, shown)
            hand_out += 1
        else:
            stock_out += 1
    assert stock_out > 0 and hand_out > 0, (stock_out, hand_out)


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


BENDS: dict[str, tuple[str, str, Kind]] = {
    "a seat may ask for a rank it does not hold": (
        "when: target is not actor\n        and (any card in hand[actor] where card.rank is rank)",
        "when: target is not actor",
        "legal actions",
    ),
    "a miss that draws another rank goes again": (
        "went_again := false                // drew a non-matching card: pass left",
        "went_again := true",
        "player to move",
    ),
    "a hit passes the turn": (
        "went_again := true                   // a hit: \"you go again\"",
        "went_again := false",
        "player to move",
    ),
    "a hit hands over one card of the rank": (
        "move all cards from hand[target] where card.rank is rank to hand[actor]",
        "move 1 card from hand[target] where card.rank is rank to hand[actor]",
        "legal actions",
    ),
    "a book stays in the hand": (
        "    if any rank where rank_count(actor, rank) is 4 {\n      move all cards from hand[actor]\n           where rank_count(actor, card.rank) is 4\n           to book[actor]\n      book_count[actor] += 1\n    }",
        "",
        "legal actions",
    ),
}


@pytest.mark.parametrize("fault", BENDS)
def test_a_bent_rule_reddens(fault: str, tmp_path: Path) -> None:
    old, new, kind = BENDS[fault]
    stem = "go_fish_bent_" + str(list(BENDS).index(fault))
    result = _sample(PLANT_SEEDS, bent_game(tmp_path, PATH, stem, old, new))
    assert kind in {d.kind for d in result.disagreements}, result.disagreements[:3]


def test_a_wrong_action_map_reddens() -> None:
    """red under: asks of seat 0 and of seat 1 exchanged."""
    bent = {name: (native + 13 if native < 13 else native - 13 if native < 26 else native)
            for name, native in TO_NATIVE.items()}
    result = _sample(PLANT_SEEDS, to_native=bent)
    assert "legal actions" in {d.kind for d in result.disagreements}, result.disagreements[:3]


def test_a_wrong_stock_order_reddens() -> None:
    """red under: the native stock drawn from its other end."""
    bent = [
        Deal(d.label, d.seed, (*d.native_chance[: 5 * SEATS], *reversed(d.native_chance[5 * SEATS :])), d.ours, d.follows)
        for d in _deals(PLANT_SEEDS)
    ]
    result = _sample(PLANT_SEEDS, deals=bent)
    assert {"legal actions", "player to move"} & {d.kind for d in result.disagreements}, (
        result.disagreements[:3]
    )
