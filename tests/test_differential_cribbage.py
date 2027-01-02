"""Differential validation: cardlang Cribbage against OpenSpiel's NATIVE
`cribbage`, over sampled whole games to 121, through the hidden-information
walker (`tests/native_partition_oracle.py`) and a declared Action Map
(`tests/native_action_map.py`).

The pairing. Our first dealer is seat 1 and native's is its seat 0, so `MAP`
swaps the seats, and the deal alternates in both. Native lays two cards in
the crib by one action and ours picks them one at a time, so one native
action is said in two ways. Each game asks its own seat 0 to lay away first,
on every deal, and the two seats 0 are not one player, so the map asks them
in our order. Native deals six cards to its seat 0, six to its seat 1, and
the starter once both have laid away; every deal after the first depends on
the line, so `_later` reads it off our state. `DIFFERENCES` names where the
two games part.

Both games show every seat the score at every decision, so
`test_every_score_on_the_way_is_natives` compares it at each: a score that
is paid wrongly splits no information state. `SHOWS` rigs the hands and the
crib of a first deal to count what uniform deals rarely hold.

Completeness ledger:
- property:  on every sampled line, our game and the native one agree on the
             player to move and the legal actions under the map, a forced
             pass aside, and on both scores at every decision; each mover's
             information-state strings split the sampled nodes as the native
             game's do; a game both end has one winner where native's count
             leaves one seat past 121, and ours scores no more than native.
- domain:    `SEEDS` games; per game `LINES` seeded uniform lines and `FORKS`
             siblings of each; per game a first deal alike to each seat and
             one alike to both until the starter, replaying the same lines;
             each line to its end, or to a crib of four of a suit that misses
             its starter. `SHOWS`, over the first deal. `PLANTS`, `BENDS` and
             `SCORE_BENDS` for the faults.
- registry:  the samplers above; `DIFFERENCES`, each row naming the test that
             fails once the difference is gone;
             `cardlang.stdlib.zones.ZONE_PROJECTIONS`, whose levels `PLANTS`
             swap; the game's own text, which the bends edit.
- held by:   Derived and Pinned.
- does not prove: any line outside the sample; what ours counts in the hand
             that ends the game beyond the bound above, and which seat wins
             it where native's count takes both past 121; that the cards a
             show turns up reach the other seat, since native's strings never
             show the crib or a hand counted, and ours does not show the
             crib (issue #1226); what a seat that is not to move
             can tell apart; that the native game is Cribbage as Pagat gives
             it (it is the oracle, and a disagreement is settled against
             Pagat).
- red under: each member of `PLANTS`, `BENDS` and `SCORE_BENDS`, the two bent
             maps below, and the map without `reorders` or its silent pass.
- measured:  2027-01-02, this module's sample: 72 lines, 8,045 paired
             decisions, no disagreement; 57 games end and 14 lines are cut at
             the crib; both seats pass 121 in native's count in 4 ends; per
             seat 89 and 142 nodes share a native string with another.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import cache
from pathlib import Path
import random
import re
from typing import Any

import pytest

pyspiel = pytest.importorskip("pyspiel")

import cardlang.openspiel.game  # noqa: F401  (registers our games)
from cardlang.runtime.chance import Outcome
from cardlang.stdlib.zones import ProjectionLevel

from tests.native_action_map import SILENT, ActionMap, Difference, Mapped, Said
from tests.native_pairing import (
    Place,
    World,
    alike,
    arranged,
    bent_game,
    exchanged,
    opened,
    world,
    world_at,
)
from tests.native_partition_oracle import Deal, Kind, Side, Walk, assert_agrees, sample
from tests.openspiel_ready.harness import GAMES_DIR
from tests.test_differential_kuhn_poker import planted

PATH = str(GAMES_DIR / "cribbage.cardlang")
OURS = "cardlang_cribbage"
SEATS = 2
TARGET = 121
WINNER_BONUS = 1000
NATIVE_PARAMETERS = {"players": SEATS, "winner_bonus_reward": float(WINNER_BONUS)}
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
SUITS = {"C": "\u2663", "D": "\u2666", "H": "\u2665", "S": "\u2660"}
CARDS = tuple(rank + suit for suit in SUITS.values() for rank in RANKS)
# A native chance outcome is a card, suit by suit from the ace up.
DEALT = {card: number for number, card in enumerate(CARDS)}


def _card(native: str) -> str:
    return native[0].replace("T", "10") + SUITS[native[1]]


def _said(state: Any, action: int) -> list[str]:
    """A native action's own words: `Pass`, or `Choose` and its cards."""
    words: list[str] = state.action_to_string(state.current_player(), action).split()
    return words


def _says(state: Any, action: int) -> tuple[Said, ...]:
    """One native action lays two cards in the crib and ours picks them one
    at a time, in either order; a card played is itself; a native seat that
    cannot play says so and ours is not asked."""
    words = _said(state, action)
    if words == ["Pass"]:
        return SILENT
    cards = tuple(_card(word) for word in words[1:])
    return (cards,) if len(cards) == 1 else (cards, cards[::-1])


def _native_asks_the_other_seat_first(state: Any) -> bool:
    """Both seats lay away their cards unseen. Each game asks its own seat 0
    first, and the two seats 0 are not one player."""
    return (
        not state.is_chance_node()
        and not state.is_terminal()
        and "Phase: Card" in state.observation_string(0)
        and state.current_player() == 0
    )


CRIB = re.compile(r"^Crib:((?: \w\w){4})$", re.M)
STARTER = re.compile(r"^Starter: \w(\w)$", re.M)


def _the_crib_is_four_of_a_suit(state: Any) -> bool:
    """The starter is cut and the crib's four cards are of one suit that is
    not its own."""
    table = str(state)
    crib, starter = CRIB.search(table), STARTER.search(table)
    if not crib or not starter:
        return False
    suits = {card[1] for card in crib.group(1).split()}
    return len(suits) == 1 and starter.group(1) not in suits


# Our first dealer is seat 1 and native's is its seat 0.
MAP = ActionMap(
    names=CARDS, seats=(1, 0), says=_says, reorders=_native_asks_the_other_seat_first,
    over=_the_crib_is_four_of_a_suit,
)


def _after_two_hands(state: Any) -> bool:
    return "Round: 2\n" in state.observation_string(0)


TWO_HANDS = replace(
    MAP, over=lambda state: _after_two_hands(state) or _the_crib_is_four_of_a_suit(state)
)
SEEDS = range(6)
LINES, FORKS = 1, 2
PLANT_SEEDS = range(3)
ENDS_ALONE: tuple[Side, ...] = ("native",)

DIFFERENCES: dict[str, Difference] = {
    "who lays away first": Difference(
        ours="seat 0 lays away first on every deal",
        native="its seat 0, which is our seat 1, lays away first on every deal",
        by_the_rules="either",
        treated="the map asks the two seats in our order; neither sees the other's cards",
        witness="test_laying_away_in_natives_order_reddens",
    ),
    "a player who cannot play": Difference(
        ours="nobody is asked: the turn goes over unsaid",
        native="the player is asked, and may only pass",
        by_the_rules="either",
        treated="the map plays native's pass, and only where it is the one action offered",
        witness="test_a_go_is_asked_of_nobody_in_ours_alone",
    ),
    "four of a suit in the crib": Difference(
        ours="nothing: a flush in the crib needs the starter's suit too",
        native="four points",
        by_the_rules="ours",
        treated="a line is cut where such a crib meets its starter",
        witness="test_native_pays_four_of_a_suit_in_the_crib",
    ),
    "counting once a player is out": Difference(
        ours="the count stops as a player reaches 121",
        native="the whole show is counted, and then a winner is looked for",
        by_the_rules="ours",
        treated="ours is held to no more than native's score, seat by seat",
        witness="test_native_counts_on_past_the_target",
    ),
    "who wins when both are past 121": Difference(
        ours="the first to reach 121, the non-dealer counting first",
        native="its seat 0, whoever reached 121 first",
        by_the_rules="ours",
        treated="the winners are compared where native's count leaves one seat past 121",
        witness="test_native_names_the_wrong_winner_when_both_are_past_the_target",
    ),
}


def _later(state: Any) -> list[int]:
    """The starter, or the twelve cards of the next deal, as our state at
    the decision after them holds them."""
    held = world_at(state)
    if not held:
        return []
    starter = held[("starter", None)]
    return [DEALT[card] for card in starter] if starter else _hands(held)


def _hands(held: World) -> list[int]:
    hands = [held[("hand", MAP.seats.index(seat))] for seat in range(SEATS)]
    assert {len(hand) for hand in hands} == {6}, hands
    return [DEALT[card] for hand in hands for card in hand]


def _deal(
    label: str,
    seed: int,
    script: tuple[Outcome, ...] = (),
    follows: str = "",
    opening: tuple[str, ...] = (),
    game: str = OURS,
) -> Deal:
    ours = opened(pyspiel.load_game(game), seed, script) if script else None
    dealt = tuple(_hands(world(PATH, seed, script)))
    return Deal(label, seed, dealt, ours, follows, _later, opening)


@cache
def _deals(seeds: range) -> tuple[Deal, ...]:
    """Each seed's game, then for each seat a game whose first deal that seat
    cannot tell from it: two cards exchanged between the other hand and the
    undealt cards. Then one neither seat can tell from it until the cut,
    where another card is the starter."""
    found: list[Deal] = []
    for seed in seeds:
        base = _deal(f"seed{seed}", seed)
        found.append(base)
        for seat in range(SEATS):
            hidden: list[Place] = [("hand", 1 - seat), ("deck", None)]
            script = alike(PATH, seed, hidden, random.Random(f"cribbage/{seed}/{seat}"))
            found.append(_deal(f"seed{seed}~{seat}", seed, script, base.label))
        cut, under = world(PATH, seed)[("deck", None)][:2]
        script = exchanged(PATH, seed, cut, under)
        found.append(_deal(f"seed{seed}~starter", seed, script, base.label))
    return tuple(found)


FOUR_IN_THE_CRIB = "four of a suit in the crib"
# What the first show counts: each player's four cards, then the two each lays
# in the crib, then the starter. C D H S name the suits.
SHOWS: dict[str, tuple[str, str, str, str, str]] = {
    "twenty-nine": ("5C 5D 5H JS", "2C 9D", "KC KD QH 8S", "3C 7H", "5S"),
    "a flush in the crib": ("AC 3D 6S 8C", "2H 7H", "AD 3S 6C 8D", "9H KH", "4H"),
    FOUR_IN_THE_CRIB: ("AC 3D 6S 8C", "2H 7H", "AD 3S 6C 8D", "9H KH", "4S"),
    "flushes of four and of five": ("2S 4S 7S KS", "9C JD", "AH 3H 8H JH", "5C QD", "6H"),
    "a run of five and a double run of four": (
        "2C 3D 4H 5S", "KC JD", "8C 9D 10H JS", "KS 2D", "9S",
    ),
    "a run of five": ("2C 3D 4H 5S", "KC JD", "8C 9D 10H JS", "KS 2D", "6S"),
    "a triple run and a double double run": (
        "7C 7D 8S 9H", "KC JD", "8C 8D 9C 7S", "KS 2D", "7H",
    ),
    "four of a kind and the ace below the two": (
        "AC 2D 3S KH", "QC JD", "6C 6D 6H QS", "9S 2C", "6S",
    ),
    "his heels": ("AC 2D 3S KH", "QC 8D", "6C 6D 9H QS", "9S 2C", "JH"),
}


COMPARED_SHOWS = [name for name in SHOWS if name != FOUR_IN_THE_CRIB]


def _rigged(name: str, game: str = OURS) -> Deal:
    mine, mine_away, theirs, theirs_away, starter = (
        tuple(_card(word.replace("10", "T")) for word in cards.split()) for cards in SHOWS[name]
    )
    held = world(PATH, 0)
    places = (*held[("hand", 0)], *held[("hand", 1)], held[("deck", None)][0])
    cards = (*mine, *mine_away, *theirs, *theirs_away, *starter)
    script = arranged(PATH, 0, dict(zip(places, cards, strict=True)))
    return _deal(name, 0, script, opening=(*mine_away, *theirs_away), game=game)


def _points(paid: Sequence[float]) -> list[int]:
    """Native pays each seat its score and the winner's bonus on it, or
    takes the bonus from it."""
    return [int(p) - (WINNER_BONUS if p == max(paid) else -WINNER_BONUS) for p in paid]


def _wins(ours: Sequence[float], native: Sequence[float]) -> bool:
    """One seat of ours is out and no score is above native's, and the winner
    is native's wherever native's own count leaves one seat past the
    target."""
    points = _points(native)
    out = [score >= TARGET for score in ours]
    if sum(out) != 1 or any(mine > theirs for mine, theirs in zip(ours, points)):
        return False
    return min(points) >= TARGET or out == [paid == max(native) for paid in native]


def _sample(
    deals: tuple[Deal, ...],
    ours: str = OURS,
    action_map: ActionMap = MAP,
    paid: Callable[[Sequence[float], Sequence[float]], bool] = _wins,
    lines: int = LINES,
    forks: int = FORKS,
) -> Walk:
    native = Mapped(pyspiel.load_game("cribbage", NATIVE_PARAMETERS), action_map)
    return sample(
        pyspiel.load_game(ours), native, action_map.ids(), deals, lines, forks,
        may_end_alone=ENDS_ALONE, paid=paid, movers=True,
    )


End = tuple[list[float], list[float]]


@cache
def _played() -> tuple[Walk, list[End]]:
    """The sample, and what the two games pay at the end of each line."""
    ends: list[End] = []

    def paid(ours: Sequence[float], native: Sequence[float]) -> bool:
        ends.append((list(ours), list(native)))
        return _wins(ours, native)

    return _sample(_deals(SEEDS), paid=paid), ends


def _green() -> Walk:
    return _played()[0]


OUR_SCORE = re.compile(r"[|;]score=\{0:(\d+),1:(\d+)\}")
NATIVE_SCORE = re.compile(r"^Scores: (\d+) (\d+)$", re.M)


def _misscored(result: Walk) -> list[str]:
    """The paired decisions at which the two games show different scores."""
    wrong = []
    for rows in result.seen.values():
        for ours, native, where in rows:
            mine, theirs = OUR_SCORE.search(ours), NATIVE_SCORE.search(native)
            assert mine and theirs, (ours, native)
            if mine.groups() != tuple(theirs.groups()[seat] for seat in MAP.seats):
                wrong.append(f"{where}: ours {mine.groups()} native {theirs.groups()}")
    return wrong


def test_cribbage_agrees_with_native_to_the_end_of_every_sampled_game() -> None:
    result = _green()
    assert_agrees(result)
    assert len(result.lines) == len(SEEDS) * (2 + SEATS) * LINES * (1 + FORKS)
    assert result.terminals > len(result.cuts)


def test_every_line_cut_short_holds_four_of_a_suit_in_the_crib() -> None:
    game = pyspiel.load_game(OURS)
    for cut in _green().cuts:
        script = cut.deal.ours._script if cut.deal.ours is not None else ()
        state = opened(game, cut.deal.seed, script)
        for action in cut.actions:
            state.apply_action(action)
        held = world_at(state)
        (starter,) = held[("starter", None)]
        suits = {card[-1] for card in held[("crib", None)]}
        assert len(suits) == 1 and starter[-1] not in suits, (cut.deal.label, held)


def test_every_score_on_the_way_is_natives() -> None:
    """Every point of the pegging, the show and the heels is on the board at
    the next decision, so a rule that pays wrongly is caught where it pays."""
    assert _misscored(_green()) == []


@pytest.mark.parametrize("name", COMPARED_SHOWS)
def test_a_rigged_show_counts_as_native_counts_it(name: str) -> None:
    result = _sample((_rigged(name),), action_map=TWO_HANDS, lines=2, forks=0)
    assert_agrees(result)
    assert result.cuts and _misscored(result) == []


def test_every_seat_meets_nodes_the_native_game_cannot_tell_apart() -> None:
    """The partition comparison is live: each seat has paired nodes that share
    a native string, which is where a leak would show as `ours finer`."""
    result = _green()
    assert all(result.shared(seat) > 0 for seat in range(SEATS)), [
        result.shared(seat) for seat in range(SEATS)
    ]


def test_native_counts_on_past_the_target() -> None:
    assert any(ours != _points(native) for ours, native in _played()[1])


def test_native_names_the_wrong_winner_when_both_are_past_the_target() -> None:
    both = [
        (ours.index(max(ours)), native.index(max(native)))
        for ours, native in _played()[1]
        if min(_points(native)) >= TARGET
    ]
    first_seat = MAP.seats.index(0)
    assert {theirs for _, theirs in both} == {first_seat}
    assert {ours for ours, _ in both} > {first_seat}


def test_native_pays_four_of_a_suit_in_the_crib() -> None:
    """On the first deal the crib is seat 1's, and native's seat 0 is ours 1."""
    counted = replace(MAP, over=_after_two_hands)
    result = _sample((_rigged(FOUR_IN_THE_CRIB),), action_map=counted, lines=1, forks=0)
    assert_agrees(result)
    next_deal = [row for row in result.seen[0] + result.seen[1] if "Round: 1\n" in row[1]]
    assert next_deal
    for ours, native, where in next_deal[:1]:
        mine, theirs = OUR_SCORE.search(ours), NATIVE_SCORE.search(native)
        assert mine and theirs
        assert int(theirs.group(1)) == int(mine.group(2)) + 4, where
        assert theirs.group(2) == mine.group(1), where


def test_laying_away_in_natives_order_reddens() -> None:
    plain = replace(TWO_HANDS, reorders=ActionMap(MAP.names, MAP.seats, MAP.says).reorders)
    result = _sample(_deals(PLANT_SEEDS), action_map=plain)
    assert {d.kind for d in result.disagreements} == {"player to move"}, result.disagreements[:3]


def test_a_go_is_asked_of_nobody_in_ours_alone() -> None:
    def says(state: Any, action: int) -> tuple[Said, ...]:
        return (("pass",),) if _said(state, action) == ["Pass"] else _says(state, action)

    asked = replace(TWO_HANDS, names=(*CARDS, "pass"), says=says)
    result = _sample(_deals(PLANT_SEEDS), action_map=asked)
    kinds = {d.kind for d in result.disagreements}
    assert kinds and kinds <= {"player to move", "legal actions", "native chance past the deal"}, (
        result.disagreements[:3]
    )


@pytest.mark.parametrize("name", DIFFERENCES)
def test_a_known_difference_names_the_test_that_shows_it(name: str) -> None:
    assert callable(globals()[DIFFERENCES[name].witness])


PLANTS: dict[str, tuple[str, ProjectionLevel, Kind]] = {
    "a hand is shown to every seat": ("Hand", "identity", "ours finer"),
    "a hand is hidden from its owner": ("Hand", "count_only", "ours coarser"),
    "the crib is shown to every seat": ("FaceDownPile", "identity", "ours finer"),
    "the starter is hidden from every seat": ("Discard", "count_only", "ours coarser"),
}


@pytest.mark.parametrize("fault", PLANTS)
def test_a_planted_visibility_fault_reddens(fault: str) -> None:
    zone_type, level, kind = PLANTS[fault]
    with planted(zone_type, level):
        result = _sample(_deals(PLANT_SEEDS), action_map=TWO_HANDS)
    assert {d.kind for d in result.disagreements} == {kind}, result.disagreements[:3]


BENDS: dict[str, tuple[str, str]] = {
    "the dealer leads to the count": (
        "active := the player where player is not dealer\n",
        "active := dealer\n",
    ),
    "the count may pass thirty-one": (
        "where total + card_points(card) <= 31 to play_pile",
        "where total + card_points(card) <= 41 to play_pile",
    ),
    "the last to play leads the next count": (
        "active := the player where player is not last_played",
        "active := last_played",
    ),
    "the deal does not alternate": (
        "dealer := the player where player is not dealer   // the deal alternates",
        "dealer := 1",
    ),
}


@pytest.mark.parametrize("fault", BENDS)
def test_a_bent_rule_reddens(fault: str, tmp_path: Path) -> None:
    old, new = BENDS[fault]
    stem = "cribbage_bent_" + str(list(BENDS).index(fault))
    bent = bent_game(tmp_path, PATH, stem, old, new)
    result = _sample(_deals(PLANT_SEEDS), bent, TWO_HANDS)
    assert {"legal actions", "player to move"} & {d.kind for d in result.disagreements}, (
        result.disagreements[:3]
    )


SCORE_BENDS: dict[str, tuple[str, str]] = {
    "his heels pay one": ("score[dealer] += 2\n", "score[dealer] += 1\n"),
    "fifteen pays nothing in the play": (
        "if total is 15 or total is 31 { score[active] += 2 }",
        "if total is 31 { score[active] += 2 }",
    ),
    "the last card of a count pays nothing": (
        "score[last_played] += 1          // the go point",
        "score[last_played] += 0          // the go point",
    ),
    "pairs pay nothing in the play": ("score[active] += peg_pair_points()\n", "\n"),
    "runs pay nothing in the play": ("score[active] += peg_run_points()\n", "\n"),
    "a flush of five pays four": (
        "suit_of(starter) is suit then 5\n    elif",
        "suit_of(starter) is suit then 4\n    elif",
    ),
    "a flush of four pays nothing": (" is 4 then 4\n", " is 4 then 0\n"),
    "a flush in the crib pays nothing": (
        "and suit_of(starter) is suit then 5 else 0",
        "and suit_of(starter) is suit then 0 else 0",
    ),
    "a run of five pays as two of four": (
        "if runs_of(5, p) > 0 then 5 * runs_of(5, p)\n    elif",
        "if",
    ),
    "a double run pays once": ("then 3 * runs_of(3, p)", "then 3"),
}


@pytest.mark.parametrize("fault", SCORE_BENDS)
def test_a_bent_score_reddens(fault: str, tmp_path: Path) -> None:
    old, new = SCORE_BENDS[fault]
    stem = "cribbage_misscored_" + str(list(SCORE_BENDS).index(fault))
    bent = bent_game(tmp_path, PATH, stem, old, new)
    shows = tuple(_rigged(name, bent) for name in COMPARED_SHOWS)
    result = _sample(shows, bent, TWO_HANDS, lines=2, forks=0)
    assert not result.disagreements and _misscored(result)


def test_a_wrong_action_map_reddens() -> None:
    """red under: the two of clubs and the two of diamonds exchanged."""
    clubs, diamonds = "2" + SUITS["C"], "2" + SUITS["D"]
    swap = {clubs: diamonds, diamonds: clubs}

    def says(state: Any, action: int) -> tuple[Said, ...]:
        return tuple(tuple(swap.get(name, name) for name in said) for said in _says(state, action))

    result = _sample(_deals(PLANT_SEEDS), action_map=replace(TWO_HANDS, says=says))
    assert "legal actions" in {d.kind for d in result.disagreements}, result.disagreements[:3]


def test_a_wrong_seating_reddens() -> None:
    """red under: each of our seats sat in native's chair of its number."""
    result = _sample(_deals(PLANT_SEEDS), action_map=replace(TWO_HANDS, seats=(0, 1)))
    assert {"player to move", "legal actions"} & {d.kind for d in result.disagreements}, (
        result.disagreements[:3]
    )
