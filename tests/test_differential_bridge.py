"""Differential validation: cardlang Bridge against OpenSpiel's NATIVE
`bridge`, over sampled lines of the first deal, through the
hidden-information walker (`tests/native_partition_oracle.py`) and a declared
Action Map (`tests/native_action_map.py`).

The pairing. Native is loaded with `use_double_dummy_result=False`, so its
tricks are played. It deals card `i` to seat `i mod 4`. Our first dealer is
seat 1 and native's is its seat 0, so `MAP` sits each of our seats one chair
back; partners stay across. A card and a call are one action in both games,
and declarer plays dummy's cards in both. A native bid is a level and a
strain; ours is a strain, bid at the cheapest level it now has, so `_says`
reads the level off what native still offers. `DIFFERENCES` names where the
two games part.

Uniform bidding climbs to the seven level and the contract fails, so
`_contracts` opens lines with a chosen auction: every level, strain and
doubling, once as the seed deals and once with a declarer who takes every
trick however the cards fall. Native pays the first deal by duplicate
scoring with neither side vulnerable, which is our rubber scoring of that
deal but for the bonus on a part score; the score is compared, and with it
the count of tricks.

Completeness ledger:
- property:  on every sampled line of the first deal, and on a line of every
             contract, our game and the native one agree on the player to
             move and the legal actions under the map, jump bids aside, and
             on the deal's score, a part score's bonus aside; each mover's
             information-state strings split the sampled nodes as the native
             game's do, dummy's hand being shown one play early.
- domain:    `SEEDS` deals; per deal `LINES` seeded uniform lines and `FORKS`
             siblings of each; per deal and seat one deal alike to that
             seat, replaying the same lines. `_contracts`: `LEVELS` by
             `STRAINS` by `DOUBLINGS`, by two deals, and a deal passed out.
             `PLANTS`, `BENDS` and `SCORE_BENDS` for the faults.
- registry:  the samplers above; `DIFFERENCES`, each row naming the test that
             fails once the difference is gone;
             `cardlang.stdlib.zones.ZONE_PROJECTIONS`, whose levels `PLANTS`
             swap; the game's own text, which the bends edit.
- held by:   Derived and Pinned.
- does not prove: any line outside the sample; a jump bid, which ours does
             not have; anything past the first deal (vulnerability, a game,
             the rubber, its bonuses, the twelve-deal stop); what a seat that
             is not to move can tell apart; that the opening leader should
             see dummy, which it should not; that the native game is Bridge
             as Pagat gives it (it is the oracle, and a disagreement is
             settled against Pagat).
- red under: each member of `PLANTS`, `BENDS` and `SCORE_BENDS`, the two bent
             maps below, and the map without `shows`.
- measured:  2027-01-02, this module's samples: 240 lines, 11,974 paired
             decisions; 211 contract lines, 13,234 paired decisions, 119 of
             them made; no disagreement; per seat 363 to 581 nodes share a
             native string with another.
"""

from __future__ import annotations

from dataclasses import replace
from functools import cache
from itertools import product
from pathlib import Path
import random
import re
from typing import Any

import pytest

pyspiel = pytest.importorskip("pyspiel")

import cardlang.openspiel.game  # noqa: F401  (registers our games)
from cardlang.openspiel.replay import DecisionNode, run
from cardlang.runtime.chance import Outcome
from cardlang.stdlib.zones import ProjectionLevel

from tests.native_action_map import UNOFFERED, ActionMap, Difference, Mapped, Said
from tests.native_pairing import Place, alike, arranged, bent_game, opened, world
from tests.native_partition_oracle import Deal, Kind, Side, Walk, assert_agrees, sample
from tests.openspiel_ready.harness import GAMES_DIR
from tests.test_differential_kuhn_poker import planted

PATH = str(GAMES_DIR / "bridge.cardlang")
OURS = "cardlang_bridge"
SEATS = 4
FIRST_DEALER = 1
NATIVE_PARAMETERS = {"use_double_dummy_result": False}
RANKS = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")
SUITS = "\u2663\u2666\u2665\u2660"
CARDS = tuple(rank + suit for rank in RANKS for suit in SUITS)
STRAINS = ("clubs", "diamonds", "hearts", "spades", "notrump")
BIDS = (*(f"submit_bid({strain})" for strain in STRAINS[:4]), "submit_bid")
CALLS = ("pass", "double", "redouble")
FIRST_CALL, FIRST_BID = 52, 55


def _strain(bid: int) -> int:
    return (bid - FIRST_BID) % len(STRAINS)


def _says(state: Any, action: int) -> tuple[Said, ...]:
    """A card is itself and so is a call. A bid is our bid of its strain where
    it is the cheapest that strain now has, and a jump otherwise."""
    if action < FIRST_CALL:
        return ((CARDS[action],),)
    if action < FIRST_BID:
        return ((CALLS[action - FIRST_CALL],),)
    strain = [a for a in state.legal_actions() if a >= FIRST_BID and _strain(a) == _strain(action)]
    return ((BIDS[_strain(action)],),) if action == min(strain) else UNOFFERED


DUMMY = re.compile(r"^Dummy is \w+; it holds:\n(?:.*\n){4}", re.M)


def _shows_dummy(state: Any, seat: int) -> str:
    """Dummy's hand at the opening lead, as native shows it one play later."""
    shown = state.information_state_string(seat)
    if "Contract:" not in shown or DUMMY.search(shown):
        return ""
    led = state.clone()
    led.apply_action(min(led.legal_actions()))
    found = DUMMY.search(led.information_state_string(seat))
    assert found, led.information_state_string(seat)
    return found.group(0)


# Our first dealer is seat 1 and native's is its seat 0.
MAP = ActionMap(
    names=(*CALLS, *BIDS, *CARDS),
    seats=tuple((seat - FIRST_DEALER) % SEATS for seat in range(SEATS)),
    says=_says,
    shows=_shows_dummy,
)


SEEDS = range(8)
LINES, FORKS = 2, 2
PLANT_SEEDS = range(2)
ENDS_ALONE: tuple[Side, ...] = ("native",)
LEVELS, DOUBLINGS = range(1, 8), (1, 2, 4)


DIFFERENCES: dict[str, Difference] = {
    "jump bids": Difference(
        ours="a bidder names a strain and bids it at the cheapest level it now has",
        native="a bidder names any level and strain above the standing bid",
        by_the_rules="native",
        treated="the map marks a jump as unoffered, so no line holds one",
        witness="test_a_bidder_may_jump",
    ),
    "when dummy is exposed": Difference(
        ours="dummy's hand is exposed before the opening lead (a declared deviation)",
        native="dummy's hand is exposed after the opening lead",
        by_the_rules="native",
        treated="the map shows dummy's hand one play early, at the opening lead alone",
        witness="test_dummy_is_exposed_before_the_lead_in_ours_alone",
    ),
    "what a part score is worth": Difference(
        ours="rubber scoring: a part score carries toward a game and earns no bonus",
        native="duplicate scoring: a made contract short of a game earns 50",
        by_the_rules="either",
        treated="the score test adds the 50 to ours where a part score stands",
        witness="test_the_contracts_hold_made_part_scores",
    ),
    "what follows the deal": Difference(
        ours="a rubber, or twelve deals",
        native="one deal, neither side vulnerable",
        by_the_rules="either",
        treated="every line is cut where native ends",
        witness="test_bridge_agrees_with_native_on_every_sampled_line",
    ),
}


def _deal(
    label: str,
    seed: int,
    script: tuple[Outcome, ...] = (),
    follows: str = "",
    opening: tuple[str, ...] = (),
) -> Deal:
    """Our four hands, read from the first dealer on, as native deals them:
    card `i` to its seat `i mod 4`."""
    held = world(PATH, seed, script)
    hands = [held[("hand", MAP.seats.index(seat))] for seat in range(SEATS)]
    assert {len(hand) for hand in hands} == {13}, hands
    cards = tuple(CARDS.index(hands[seat][i]) for i in range(13) for seat in range(SEATS))
    ours = opened(pyspiel.load_game(OURS), seed, script) if script else None
    return Deal(label, seed, cards, ours, follows, opening=opening)


@cache
def _deals(seeds: range) -> tuple[Deal, ...]:
    """Each seed's deal, then for each seat a deal that seat cannot tell from
    it until a card is shown: two cards exchanged between the other hands."""
    found: list[Deal] = []
    for seed in seeds:
        base = _deal(f"seed{seed}", seed)
        found.append(base)
        for seat in range(SEATS):
            hidden: list[Place] = [("hand", other) for other in range(SEATS) if other != seat]
            script = alike(PATH, seed, hidden, random.Random(f"bridge/{seed}/{seat}"))
            found.append(_deal(f"seed{seed}~{seat}", seed, script, base.label))
    return tuple(found)


def _auction(level: int, bid: str, doubling: int) -> tuple[str, ...]:
    """The dealer's side bids one strain up to `level`, one level a turn,
    while the other side passes; then the doubling, and three passes."""
    climb = (bid, "pass") * level
    last = {1: (), 2: ("double",), 4: ("double", "redouble")}[doubling]
    return (*climb[:-1], *last, "pass", "pass", "pass")


def _all_tricks(seed: int, strain: str) -> tuple[Outcome, ...]:
    """A deal whose declarer takes every trick in `strain` however the cards
    are played: the whole suit, or the top three of each suit and a jack.
    Partners bid in turn, and the first to name the strain is the dealer."""
    want = (
        [rank + suit for suit in SUITS for rank in "AKQ"] + ["J" + SUITS[0]]
        if strain == "notrump"
        else [rank + SUITS[STRAINS.index(strain)] for rank in RANKS]
    )
    held = world(PATH, seed)[("hand", FIRST_DEALER)]
    return arranged(PATH, seed, dict(zip(held, want, strict=True)))


@cache
def _contracts() -> tuple[Deal, ...]:
    """Every contract, played once by a declarer who takes every trick and
    once as the seed deals, and the deal four passes throw in."""
    found = [_deal("passed out", 0, opening=("pass",) * SEATS)]
    for number, (level, strain, doubling) in enumerate(product(LEVELS, STRAINS, DOUBLINGS)):
        opening = _auction(level, BIDS[STRAINS.index(strain)], doubling)
        label = f"{level} {strain} x{doubling}"
        found.append(_deal(label, number, opening=opening))
        rigged = _all_tricks(number, strain)
        found.append(_deal(f"{label}, every trick", number, rigged, opening=opening))
    return tuple(found)


def _sample(
    deals: tuple[Deal, ...],
    ours: str = OURS,
    action_map: ActionMap = MAP,
    lines: int = LINES,
    forks: int = FORKS,
) -> Walk:
    native = Mapped(pyspiel.load_game("bridge", NATIVE_PARAMETERS), action_map)
    return sample(
        pyspiel.load_game(ours), native, action_map.ids(), deals, lines, forks,
        may_end_alone=ENDS_ALONE, movers=True,
    )


@cache
def _green() -> Walk:
    return _sample(_deals(SEEDS))


@cache
def _played_contracts() -> Walk:
    return _sample(_contracts(), lines=1, forks=0)


def test_bridge_agrees_with_native_on_every_sampled_line() -> None:
    result = _green()
    assert_agrees(result)
    assert len(result.lines) == len(SEEDS) * (1 + SEATS) * LINES * (1 + FORKS)
    assert min(result.lines) > len(CARDS)
    assert {cut.ended for cut in result.cuts} == {"native"} and result.terminals == 0


def test_every_contract_agrees_with_native() -> None:
    result = _played_contracts()
    assert_agrees(result)
    assert len(result.cuts) == len(_contracts())


def test_every_seat_meets_nodes_the_native_game_cannot_tell_apart() -> None:
    """The partition comparison is live: each seat has paired nodes that share
    a native string, which is where a leak would show as `ours finer`."""
    result = _green()
    assert all(result.shared(seat) > 0 for seat in range(SEATS)), [
        result.shared(seat) for seat in range(SEATS)
    ]


PART_SCORE = 50


def _misscored(result: Walk, path: str = PATH) -> list[str]:
    """The deals whose score is not native's. Native pays one side what the
    other loses; ours writes each side its points, and a part score standing
    below the line is the one native pays `PART_SCORE` more for."""
    wrong = []
    for cut in result.cuts:
        script = cut.deal.ours._script if cut.deal.ours is not None else ()
        after = run(path, cut.deal.seed, cut.actions, script=script)
        assert isinstance(after, DecisionNode)
        total, below = after.rs.frames[0]["total_score"], after.rs.frames[0]["below_current"]
        side = [total[team] + PART_SCORE * (below[team] > 0) for team in range(2)]
        ahead = side[0] - side[1]
        if [ahead, -ahead, ahead, -ahead] != list(cut.returns):
            wrong.append(f"{cut.deal.label}: ours {side} native {list(cut.returns)}")
    return wrong


def test_the_deal_scores_as_native_pays() -> None:
    """For one contract the score moves with every trick declarer takes, so
    equal scores are equal tricks, the last one included."""
    assert _misscored(_green()) == []
    assert _misscored(_played_contracts()) == []


def test_the_contracts_hold_made_part_scores() -> None:
    paid = {cut.deal.label: cut.returns[FIRST_DEALER] for cut in _played_contracts().cuts}
    assert paid["1 clubs x1, every trick"] == 7 * 20 + PART_SCORE
    assert paid["passed out"] == 0


def test_dummy_is_exposed_before_the_lead_in_ours_alone() -> None:
    bare = replace(MAP, shows=ActionMap(MAP.names, MAP.seats, MAP.says).shows)
    result = _sample(_deals(PLANT_SEEDS), action_map=bare)
    assert {d.kind for d in result.disagreements} == {"ours finer"}, result.disagreements[:3]


def _says_every_bid(state: Any, action: int) -> tuple[Said, ...]:
    return _says(state, action) or ((f"jump({action})",),)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="our bidder names a strain and never a level, so no jump bid can be made; "
    "Bridge allows any bid above the standing one (issue #1224)",
)
def test_a_bidder_may_jump() -> None:
    jumps = tuple(f"jump({bid})" for bid in range(FIRST_BID, FIRST_BID + 7 * len(STRAINS)))
    every = replace(MAP, names=(*MAP.names, *jumps), says=_says_every_bid)
    result = _sample(_deals(range(1)), action_map=every)
    if {d.kind for d in result.disagreements} - {"legal actions"}:
        raise RuntimeError(f"not the jump bids alone: {result.disagreements[:3]}")
    assert_agrees(result)


@pytest.mark.parametrize("name", DIFFERENCES)
def test_a_known_difference_names_the_test_that_shows_it(name: str) -> None:
    assert callable(globals()[DIFFERENCES[name].witness])


PLANTS: dict[str, tuple[str, ProjectionLevel, Kind]] = {
    "a hand is shown to every seat": ("Hand", "identity", "ours finer"),
    "a hand is hidden from its owner": ("Hand", "count_only", "ours coarser"),
    "dummy's hand is hidden from every seat": ("PublicHand", "count_only", "ours coarser"),
}


@pytest.mark.parametrize("fault", PLANTS)
def test_a_planted_visibility_fault_reddens(fault: str) -> None:
    zone_type, level, kind = PLANTS[fault]
    with planted(zone_type, level):
        result = _sample(_deals(PLANT_SEEDS))
    assert {d.kind for d in result.disagreements} == {kind}, result.disagreements[:3]


BENDS: dict[str, tuple[str, str]] = {
    "the seat left of the dealer opens the auction": (
        "turns bidder from dealer\n",
        "turns bidder from dealer offset_by left\n",
    ),
    "a seat may double its own side's bid": (
        "when: made_bid and team_of(actor) is not team_of(high_bidder) and doubled is 1",
        "when: made_bid and doubled is 1",
    ),
    "the last to name the strain declares": (
        "produce contract_finalized(d, cur_level, cur_strain, doubled)",
        "produce contract_finalized(high_bidder, cur_level, cur_strain, doubled)",
    ),
    "declarer leads": (
        "leader := declarer offset_by left          // declarer's left-hand opponent leads",
        "leader := declarer",
    ),
    "dummy plays its own cards": (
        "function chooser_for(p : Player) = if p is dummy then declarer else p",
        "function chooser_for(p : Player) = p",
    ),
    "a seat need not follow suit": ("active_rules: [MustFollowSuit]", "active_rules: []"),
    "trumps do not beat the led suit": (
        "winner highest_trump_or_led_suit trump trump_suit",
        "winner highest_of_led_suit",
    ),
}


@pytest.mark.parametrize("fault", BENDS)
def test_a_bent_rule_reddens(fault: str, tmp_path: Path) -> None:
    old, new = BENDS[fault]
    stem = "bridge_bent_" + str(list(BENDS).index(fault))
    result = _sample(_deals(PLANT_SEEDS), bent_game(tmp_path, PATH, stem, old, new))
    assert {"legal actions", "player to move"} & {d.kind for d in result.disagreements}, (
        result.disagreements[:3]
    )


SCORE_BENDS: dict[str, tuple[str, str]] = {
    "a small slam earns what a grand slam does": (
        "if contract_level is 6 { total_score[dteam] += if vuln then 750 else 500 }",
        "if contract_level is 6 { total_score[dteam] += if vuln then 1500 else 1000 }",
    ),
    "a made doubled contract earns no bonus": (
        "elif doubled_mult is 2 then 50\n",
        "elif doubled_mult is 2 then 0\n",
    ),
    "a doubled undertrick costs a flat hundred": (
        "elif under <= 3 then 200 * under - 100\n",
        "elif under <= 3 then 100 * under\n",
    ),
}


@pytest.mark.parametrize("fault", SCORE_BENDS)
def test_a_bent_score_reddens(fault: str, tmp_path: Path) -> None:
    old, new = SCORE_BENDS[fault]
    stem = "bridge_misscored_" + str(list(SCORE_BENDS).index(fault))
    bent_game(tmp_path, PATH, stem, old, new)
    assert _misscored(_played_contracts(), str(tmp_path / f"{stem}.cardlang"))


def test_a_bid_map_off_by_one_strain_reddens() -> None:
    """red under: our bid of clubs said to be native's diamonds, and theirs
    clubs."""
    swap = {BIDS[0]: BIDS[1], BIDS[1]: BIDS[0]}

    def says(state: Any, action: int) -> tuple[Said, ...]:
        return tuple(tuple(swap.get(name, name) for name in said) for said in _says(state, action))

    result = _sample(_deals(PLANT_SEEDS), action_map=replace(MAP, says=says))
    assert "legal actions" in {d.kind for d in result.disagreements}, result.disagreements[:3]


def test_a_wrong_seating_reddens() -> None:
    """red under: our seat 0 sat in native's dealer's chair."""
    result = _sample(_deals(PLANT_SEEDS), action_map=replace(MAP, seats=(0, 1, 2, 3)))
    assert "player to move" in {d.kind for d in result.disagreements}, result.disagreements[:3]
