"""Differential validation: cardlang Gin Rummy against OpenSpiel's NATIVE
`gin_rummy`, over sampled lines of the first hand, through the
hidden-information walker (`tests/native_partition_oracle.py`) and a declared
Action Map (`tests/native_action_map.py`).

The pairing. Native is loaded with `gin_bonus=20` and `undercut_bonus=10`,
the two our game scores. Our seat 0 deals first and seat 1 speaks first;
native's seat 0 speaks first, so `MAP` swaps the seats. Native deals ten
cards to its seat 0, ten to its seat 1, the upcard, and a card for each draw
from the stock. Our turn ends in an announcement and then a card: native's
open discard is one action and is said in our two strings, and its knock is
two actions as ours is. Our meld is announced and then named, and is one
native action. `DIFFERENCES` names where the two games part.

Native has no information-state string here. The string a seat is compared on
is the sequence of its observations, built by `Mapped` and held to the
information states of the native games that have both strings
(`tests/test_native_action_map.py`).

The showdown. The walk runs to the knocker's last meld. The defender's
window is played outside it, by `_showdown`: native has every layoff come
before every meld and ours takes them in any order, so native's order is
played in both, the cards and melds offered are compared at each step, and
the hand's score at the end. `_made` deals melds to both seats, since
uniform play from a seed's deal rarely knocks, and `KNOCKS` rigs the endings
the sample does not hold.

Completeness ledger:
- property:  on every sampled line of the first hand up to the defender's
             window, our game and the native one agree on the player to move
             and the legal actions under the map, the card just taken aside;
             each mover's information-state strings split the sampled nodes as
             the native game's do; in the defender's window, played layoffs
             first, they offer the same layoffs and the same melds of at most
             `LONGEST` cards, and the hand scores as native pays, equal counts
             aside.
- domain:    `SEEDS` and `MADE_SEEDS` deals; per deal `LINES` seeded uniform
             lines and `FORKS` siblings of each; per deal and seat one deal
             alike to that seat, replaying the same lines. For the defender's
             window, every knock of the sample but gin laid down short, and
             each of `KNOCKS` laid down and answered several ways. `PLANTS`,
             `BENDS` and `SCORE_BENDS` for the faults.
- registry:  the samplers above; `DIFFERENCES`, each row naming the test that
             fails once the difference is gone;
             `cardlang.stdlib.zones.ZONE_PROJECTIONS`, whose levels `PLANTS`
             swap; the game's own text, which the bends edit.
- held by:   Derived and Pinned. Gin laid down short is the `xfail` of
             `test_gin_laid_down_short_scores_as_native_pays`.
- does not prove: any line outside the sample; anything past the first hand
             (the match to 100, the boxes, the winner's deal beyond who is
             named for it); a defender of ours who melds and then lays off;
             what the defender is shown in its window, where native shows the
             knock card; a knocker's run longer than native's; what a seat
             that is not to move can tell apart; that the native game is Gin
             Rummy as Pagat gives it (it is the oracle, and a disagreement is
             settled against Pagat).
- red under: each member of `PLANTS`, `BENDS` and `SCORE_BENDS`, the two bent
             maps below, and the map that offers the card just taken.
- measured:  2027-01-02, this module's sample: 126 lines, 11,820 paired
             decisions, no disagreement; of 105 cuts, 82 at the end of the
             stock, 21 at a knock and 2 at a long run; 50 defender's windows
             agree and 4 more are gin laid down short; per seat 766 and 982
             nodes share a native string with another.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
import random
import re
from typing import Any

import pytest

pyspiel = pytest.importorskip("pyspiel")

import cardlang.openspiel.game  # noqa: F401  (registers our games)
from cardlang.openspiel.replay import DecisionNode
from cardlang.runtime.chance import Outcome
from cardlang.stdlib.zones import ProjectionLevel

from tests.native_action_map import SILENT, UNOFFERED, ActionMap, Difference, Mapped, Said
from tests.native_pairing import Place, alike, arranged, bent_game, opened, world, world_at
from tests.native_partition_oracle import Cut, Deal, Kind, Side, Walk, assert_agrees, sample
from tests.openspiel_ready.harness import GAMES_DIR
from tests.test_differential_kuhn_poker import planted

PATH = str(GAMES_DIR / "gin-rummy.cardlang")
OURS = "cardlang_gin_rummy"
SEATS = 2
NATIVE_PARAMETERS = {"gin_bonus": 20, "undercut_bonus": 10}
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
SUITS = {"s": "\u2660", "c": "\u2663", "d": "\u2666", "h": "\u2665"}
CARDS = tuple(rank + suit for suit in SUITS.values() for rank in RANKS)
DRAW_UPCARD, DRAW_STOCK, PASS, KNOCK, FIRST_MELD = 52, 53, 54, 55, 56


def _native() -> Any:
    return pyspiel.load_game("gin_rummy", NATIVE_PARAMETERS)


def _meld_name(cards: tuple[str, ...]) -> str:
    kind = "set" if len({card[:-1] for card in cards}) == 1 else "run"
    return f"{kind}[{','.join(sorted(cards))}]"


def _melds() -> dict[int, str]:
    """Each native meld action as our string for the same cards."""
    native = _native()
    state = native.new_initial_state()
    found = {}
    for action in range(FIRST_MELD, native.num_distinct_actions()):
        words = state.action_to_string(0, action).rsplit(" ", 1)[1]
        cards = tuple(
            words[i].replace("T", "10") + SUITS[words[i + 1]] for i in range(0, len(words), 2)
        )
        found[action] = _meld_name(cards)
    return found


MELDS = _melds()
MOVES = (
    "pass_upcard", "take_upcard", "draw_stock", "take_discard",
    "end_discard", "end_knock", "declare_meld", "finish_arranging",
)
PHASE = re.compile(r"^Phase: (\w+)$", re.M)


def _phase(state: Any) -> str:
    found = PHASE.search(state.observation_string(0))
    assert found
    return found.group(1)


def _taken(state: Any) -> int | None:
    """The card the seat to move took from the discard pile this turn: the
    last card named before its draw, if the draw was of the upcard."""
    past = state.history()
    draw = max(i for i, action in enumerate(past) if action in (DRAW_UPCARD, DRAW_STOCK))
    if past[draw] == DRAW_STOCK:
        return None
    return int([action for action in past[:draw] if action < len(CARDS)][-1])


def _says(state: Any, action: int) -> tuple[Said, ...]:
    """Our turn ends in an announcement and then a card. Native's open discard
    is the card alone, so it is our two strings; native's knock is announced
    and then discarded, as ours is. A meld is ours to declare and then to
    name. When both seats have passed the upcard the draw from the stock is
    forced, and ours asks nobody."""
    phase = _phase(state)
    if action < len(CARDS):
        if action == _taken(state):
            return UNOFFERED
        card = CARDS[action]
        return ((card,),) if phase == "Knock" else (("end_discard", card),)
    if action == DRAW_UPCARD:
        return (("take_upcard",),) if phase == "FirstUpcard" else (("take_discard",),)
    if action == DRAW_STOCK:
        return SILENT if state.legal_actions() == [action] else (("draw_stock",),)
    if action == PASS:
        return (("pass_upcard",),) if phase == "FirstUpcard" else (("finish_arranging",),)
    if action == KNOCK:
        knocked = state.clone()
        knocked.apply_action(action)
        possible = set(knocked.legal_actions()) - {_taken(state)}
        return (("end_knock",),) if possible else UNOFFERED
    return (("declare_meld", MELDS[action]),)


LONGEST = 5


def _holds_a_longer_run(state: Any) -> bool:
    """The runs the knocker may lay down join, in one suit, into a run longer
    than native's longest."""
    held = {
        CARDS.index(card)
        for action in state.legal_actions()
        if action >= FIRST_MELD and MELDS[action].startswith("run")
        for card in MELDS[action][4:-1].split(",")
    }
    suits = [range(first, first + len(RANKS)) for first in range(0, len(CARDS), len(RANKS))]
    return any(
        held >= set(suit[low : low + LONGEST + 1])
        for suit in suits
        for low in range(len(RANKS) - LONGEST)
    )


def _past_the_knockers_melds(state: Any) -> bool:
    """The defender's window; the last word native gives the next player when
    the stock is down to two cards; a knocker's run longer than native's."""
    if state.is_chance_node() or state.is_terminal():
        return False
    phase = _phase(state)
    return phase in ("Layoff", "Wall") or phase == "Knock" and _holds_a_longer_run(state)


# Our seat 0 deals first, so seat 1 speaks first; native's seat 0 does.
MAP = ActionMap(
    names=(*MOVES, *CARDS, *MELDS.values()),
    seats=(1, 0),
    says=_says,
    over=_past_the_knockers_melds,
)
SEEDS, MADE_SEEDS = range(4), range(10)
LINES, FORKS = 1, 2
PLANT_SEEDS = range(4)
ENDS_ALONE: tuple[Side, ...] = ("native",)
UPCARD_DRAWS = 50
LAST_STOCK = 2
STOCK = len(CARDS) - 10 * SEATS - 1

DIFFERENCES: dict[str, Difference] = {
    "discarding the card just taken": Difference(
        ours="refused: a card taken from the discard pile stays in the hand that turn",
        native="allowed",
        by_the_rules="ours",
        treated="the map marks the card as unoffered, and a knock no other card allows",
        witness="test_native_lets_a_player_discard_the_card_just_taken",
    ),
    "the stock down to two cards": Difference(
        ours="the hand is cancelled as the discard is made",
        native="the next player may still knock with that discard, or pass",
        by_the_rules="ours",
        treated="the line is cut before native asks",
        witness="test_native_asks_once_more_at_the_end_of_the_stock",
    ),
    "taking the discard without end": Difference(
        ours="nothing stops it but the game's length bound",
        native="the fiftieth such draw after the first turn cancels the hand",
        by_the_rules="ours",
        treated="the line is cut where native ends",
        witness="test_native_cancels_the_hand_at_the_fiftieth_upcard",
    ),
    "the knock card": Difference(
        ours="laid face down, and the defender is not shown it",
        native="shown to the defender on the discard pile",
        by_the_rules="ours",
        treated="no information state is compared in the defender's window",
        witness="test_native_shows_the_defender_the_knock_card",
    ),
    "equal counts": Difference(
        ours="an undercut: ten to the defender",
        native="nobody scores",
        by_the_rules="ours",
        treated="where native's own counts are equal, ours pays the defender ten",
        witness="test_native_pays_nobody_for_equal_counts",
    ),
    "the defender's order": Difference(
        ours="melds and layoffs in any order",
        native="every layoff, then every meld",
        by_the_rules="either",
        treated="the defender's window is played in native's order, outside the walk",
        witness="test_our_defender_may_meld_before_laying_off",
    ),
    "a run of six or more": Difference(
        ours="declared as one meld or as several",
        native="no meld has more than five cards, so as several",
        by_the_rules="ours",
        treated="a line is cut where the knocker holds one, and the defender names none",
        witness="test_a_run_of_six_is_one_meld_in_ours_alone",
    ),
}


def _deal(
    label: str,
    seed: int,
    script: tuple[Outcome, ...] = (),
    follows: str = "",
    opening: tuple[str, ...] = (),
    game: str = OURS,
) -> Deal:
    """Our hands from the first to speak on, the upcard, then the stock in
    the order ours draws it."""
    held = world(PATH, seed, script)
    hands = [held[("hand", MAP.seats.index(seat))] for seat in range(SEATS)]
    assert {len(hand) for hand in hands} == {10}, hands
    cards = [*hands[0], *hands[1], *held[("discard_top", None)], *held[("deck", None)]]
    ours = opened(pyspiel.load_game(game), seed, script) if script else None
    return Deal(
        label, seed, tuple(CARDS.index(card) for card in cards), ours, follows, opening=opening
    )


def _holding(seed: int, hands: dict[int, list[str]]) -> tuple[Outcome, ...]:
    """The seed's deal with each seat named holding the cards named."""
    held = world(PATH, seed)
    wanted: dict[str, str] = {}
    for seat, cards in hands.items():
        wanted.update(zip(held[("hand", seat)], cards))
    return arranged(PATH, seed, wanted)


def _made(seed: int) -> tuple[Outcome, ...]:
    """A deal uniform play knocks from: each seat holds two melds, and some
    a third."""
    chooser = random.Random(f"gin rummy made/{seed}")
    hands: dict[int, list[str]] = {}
    used: set[str] = set()
    for seat in range(SEATS):
        hand: list[str] = []
        for _ in range(chooser.choice((2, 2, 3))):
            fits = [
                cards
                for cards in (name[4:-1].split(",") for name in MELDS.values())
                if not used & set(cards) and len(hand) + len(cards) <= 10
            ]
            if fits:
                hand += chooser.choice(fits)
                used |= set(hand)
        hands[seat] = hand
    return _holding(seed, hands)


# Knocks on the first turn: seat 1's ten cards, seat 0's ten, and the upcard,
# which seat 1 takes before it knocks with its two of clubs.
LAID = "5s 5c 5d 8s 9s 10s Jh Qh Kh 2c"
KNOCKS: dict[str, tuple[str, str, str]] = {
    "gin, against cards that would lay off": (LAID, "5h Js As 3c 3d 9d 9c 9h Qd 6c", "7s"),
    "a count under the knocker's": (LAID, "3c 3d 3h 9d 9c 9h Kd Kc Ks As", "7d"),
    "a count equal to the knocker's": (LAID, "3c 3d 3h 9d 9c 9h Kd Kc Ks 4h", "4d"),
    "cards to lay off on a set and on runs": (LAID, "5h Js 7s 3c 3d 3h 10h 9h Kd Ac", "As"),
}


def _card(word: str) -> str:
    return word[:-1] + SUITS[word[-1]]


def _knock(name: str, first: str, second: str, upcard: str) -> Deal:
    held = world(PATH, 0)
    places = (*held[("hand", 1)], *held[("hand", 0)], *held[("discard_top", None)])
    cards = [_card(word) for word in f"{first} {second} {upcard}".split()]
    opening = ("take_upcard", "end_knock", _card("2c"))
    script = arranged(PATH, 0, dict(zip(places, cards, strict=True)))
    return _deal(name, 0, script, opening=opening)


@cache
def _deals(seeds: range, made: range) -> tuple[Deal, ...]:
    """Each seed's deal and each made deal, and for each seat a deal that
    seat cannot tell from it: two cards exchanged between the other hand and
    the stock."""
    found: list[Deal] = []
    rooted = [(f"seed{seed}", seed, ()) for seed in seeds]
    for label, seed, script in (*rooted, *((f"made{seed}", seed, _made(seed)) for seed in made)):
        found.append(_deal(label, seed, script))
        for seat in range(SEATS):
            hidden: list[Place] = [("hand", 1 - seat), ("deck", None)]
            chooser = random.Random(f"gin rummy/{label}/{seat}")
            other = alike(PATH, seed, hidden, chooser, script=script)
            found.append(_deal(f"{label}~{seat}", seed, other, label))
    return tuple(found)


def _sample(
    deals: tuple[Deal, ...],
    ours: str = OURS,
    action_map: ActionMap = MAP,
    lines: int = LINES,
    forks: int = FORKS,
) -> Walk:
    return sample(
        pyspiel.load_game(ours), Mapped(_native(), action_map), action_map.ids(), deals,
        lines, forks, may_end_alone=ENDS_ALONE, movers=True,
    )


@cache
def _green() -> Walk:
    return _sample(_deals(SEEDS, MADE_SEEDS))


def _knocked(cut: Cut) -> bool:
    return cut.line[-1] == "finish_arranging"


def _draws(cut: Cut) -> tuple[int, int]:
    """The cards the line drew from the stock, the forced first draw among
    them, and from the discard pile once the first turn was over."""
    forced = cut.line[:2] == ("pass_upcard", "pass_upcard")
    return cut.line.count("draw_stock") + forced, cut.line.count("take_discard")


def test_gin_rummy_agrees_with_native_on_every_sampled_line() -> None:
    result = _green()
    assert_agrees(result)
    deals = (len(SEEDS) + len(MADE_SEEDS)) * (1 + SEATS)
    assert len(result.lines) == deals * LINES * (1 + FORKS) and result.terminals == 0


def test_every_line_is_cut_at_a_named_difference() -> None:
    """A line ends at the knocker's last meld, at a knocker's run longer than
    native's, at the last of the stock, or at native's bound on draws from the
    discard pile; the first and the third are most of the sample."""
    knocks = walls = long_runs = 0
    for cut in _green().cuts:
        stock, taken = _draws(cut)
        if _knocked(cut):
            knocks += 1
        elif stock == STOCK - LAST_STOCK:
            walls += 1
        elif cut.line[-2] == "end_knock":
            long_runs += 1
            assert _offers_a_longer_run(_ours_after(cut)), cut.line
        else:
            assert taken == UPCARD_DRAWS, (cut.deal.label, stock, taken)
    assert min(knocks, walls) > long_runs, (knocks, walls, long_runs)


def test_every_seat_meets_nodes_the_native_game_cannot_tell_apart() -> None:
    """The partition comparison is live: each seat has paired nodes that share
    a native string, which is where a leak would show as `ours finer`."""
    result = _green()
    assert all(result.shared(seat) > 0 for seat in range(SEATS)), [
        result.shared(seat) for seat in range(SEATS)
    ]


def _ours_after(cut: Cut, game: str = OURS) -> Any:
    script = cut.deal.ours._script if cut.deal.ours is not None else ()
    state = opened(pyspiel.load_game(game), cut.deal.seed, script)
    for action in cut.actions:
        state.apply_action(action)
    return state


def _native_after(cut: Cut, action_map: ActionMap = MAP) -> Any:
    """The native state a cut line stops at."""
    twin = Mapped(_native(), action_map).new_initial_state()
    pending = list(cut.deal.native_chance)
    ids = action_map.ids()
    for name in ("", *cut.line):
        if name:
            twin.apply_action(ids[name])
        while twin.is_chance_node():
            twin.apply_action(pending.pop(0))
    return twin.native


def _offered(state: Any) -> dict[str, int]:
    player = state.current_player()
    return {state.action_to_string(player, action): action for action in state.legal_actions()}


def _offers_a_longer_run(state: Any) -> bool:
    """Our seat to move, about to declare, may name a run past native's."""
    naming = state.clone()
    naming.apply_action(_offered(naming)["declare_meld"])
    return any(name.count(",") >= LONGEST for name in _offered(naming))


def _match(state: Any) -> tuple[list[int], int]:
    """The match score at the first decision of the next hand, and who deals
    it."""
    node = state._run()
    assert isinstance(node, DecisionNode)
    frame = node.rs.frames[0]
    return [frame["match_score"][seat] for seat in range(SEATS)], frame["dealer"]


def test_a_hand_the_stock_ends_is_scored_by_nobody() -> None:
    for cut in _green().cuts:
        if not _knocked(cut) and _draws(cut)[0] == STOCK - LAST_STOCK:
            state = _ours_after(cut)
            assert "take_upcard" in _offered(state), cut.line[-4:]
            assert _match(state) == ([0, 0], 0)
            native = _native_after(cut)
            native.apply_action(PASS)
            assert native.is_terminal() and list(native.returns()) == [0.0, 0.0]


@dataclass(frozen=True, slots=True)
class Showdown:
    """One defender's window, played alike in both games."""

    wrong: tuple[str, ...]
    how: str
    laid_off: int
    native_paid: tuple[float, ...] = ()


def _all_meld(cards: frozenset[str]) -> bool:
    """Whether the cards divide into melds with none left over."""
    if not cards:
        return True
    first = min(cards)
    return any(
        _all_meld(cards - meld)
        for meld in (frozenset(name[4:-1].split(",")) for name in MELDS.values())
        if first in meld and meld <= cards
    )


def _gin_laid_short(cut: Cut) -> bool:
    """The knocker holds gin and has laid down an arrangement that leaves a
    card over."""
    ours = _ours_after(cut)
    held, knocker = world_at(ours), 1 - ours.current_player()
    shown = [held[(place, knocker)] for place in ("meldA", "meldB", "meldC", "shown_deadwood")]
    return bool(shown[-1]) and _all_meld(frozenset(card for pile in shown for card in pile))


COUNTED = re.compile(r"^Player\d: Deadwood=(\d+)$", re.M)
LAYOFFS = ("lay_off_a", "lay_off_b", "lay_off_c")


def _showdown(cut: Cut, chooser: random.Random, game: str = OURS) -> Showdown:
    """Play the defender's window from a knock, in native's order: layoffs,
    then melds. At each step the two games offer the same cards or melds,
    and at the end they pay the same. A card laid off may fit two melds of
    ours, and the first is taken; native names no meld. A run of ours past
    native's longest is left out of the melds compared."""
    ours, native = _ours_after(cut, game), _native_after(cut)
    defender = ours.current_player()
    knocker = 1 - defender
    gin = not world_at(ours)[("shown_deadwood", knocker)]
    wrong: list[str] = []
    laid_off = 0

    def say(*names: str) -> None:
        for name in names:
            ours.apply_action(_offered(ours)[name])

    def candidates(move: str) -> list[str]:
        if move not in _offered(ours):
            return []
        ahead = ours.clone()
        ahead.apply_action(_offered(ours)[move])
        return sorted(name for name in _offered(ahead) if name.count(",") < LONGEST)

    while True:
        where = {card: move for move in reversed(LAYOFFS) for card in candidates(move)}
        if gin:
            # Native goes straight to the melds, where no card is offered.
            wrong.extend(f"{card} lays off against gin" for card in sorted(where))
            break
        legal = [action for action in native.legal_actions() if action != PASS]
        if {CARDS[action] for action in legal} != set(where):
            wrong.append(f"layoffs: ours {sorted(where)} native {[CARDS[a] for a in legal]}")
            break
        action = chooser.choice(native.legal_actions())
        native.apply_action(action)
        if action == PASS:
            break
        say(where[CARDS[action]], CARDS[action])
        laid_off += 1
    while not wrong and not native.is_terminal():
        legal = [action for action in native.legal_actions() if action != PASS]
        if {MELDS[action] for action in legal} != set(candidates("declare_meld_d")):
            wrong.append(f"melds: ours {candidates('declare_meld_d')} native {legal}")
            break
        action = chooser.choice(native.legal_actions())
        native.apply_action(action)
        say(*(("finish_defense",) if action == PASS else ("declare_meld_d", MELDS[action])))
    if wrong:
        return Showdown(tuple(wrong), "", laid_off)
    score, dealer = _match(ours)
    paid = [native.returns()[seat] for seat in MAP.seats]
    first, second = COUNTED.findall(str(native))
    level = first == second and not gin
    due = [10.0 if seat == defender else -10.0 for seat in range(SEATS)] if level else paid
    if [score[0] - score[1], score[1] - score[0]] != due or min(score) != 0:
        wrong.append(f"score: ours {score} native {paid}")
    winner = score.index(max(score))
    if dealer != winner:
        wrong.append(f"the next dealer is {dealer}, and {winner} won")
    how = "gin" if gin else "level" if level else "knock" if winner == knocker else "undercut"
    return Showdown(tuple(wrong), how, laid_off, tuple(paid))


Window = tuple[Cut, random.Random]


def _windows(result: Walk, laid_short: bool = False) -> list[Window]:
    """Each knock of the sample with the chooser of its defender's moves: the
    knocks whose knocker laid gin down short, or all the others."""
    return [
        (cut, random.Random(f"{cut.deal.label}/{'-'.join(cut.line)}"))
        for cut in result.cuts
        if _knocked(cut) and _gin_laid_short(cut) == laid_short
    ]


@cache
def _rigged() -> Walk:
    """The knocks of `KNOCKS`, each laid down several ways."""
    return _sample(tuple(_knock(name, *KNOCKS[name]) for name in KNOCKS), lines=6, forks=0)


@cache
def _every_window() -> tuple[Window, ...]:
    """Every defender's window compared: the sample's once, and the rigged
    ones played several ways."""
    rigged = [
        (cut, random.Random(f"{chooser.random()}/{way}"))
        for cut, chooser in _windows(_rigged())
        for way in range(3)
    ]
    return (*_windows(_green()), *rigged)


@cache
def _showdowns() -> tuple[Showdown, ...]:
    """Each window played out. A chooser is made again for each playing, so
    a bent game's window is played by the same rule."""
    return tuple(_showdown(cut, _again(chooser)) for cut, chooser in _every_window())


def _again(chooser: random.Random) -> random.Random:
    copy = random.Random()
    copy.setstate(chooser.getstate())
    return copy


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="a knocker who holds gin and lays it down with a card over is paid for gin by "
    "ours, which reads the hand, and for a knock by native, which reads what is laid down; "
    "the rules have the knocker arrange the whole hand as far as it goes (issue #1225)",
)
def test_gin_laid_down_short_scores_as_native_pays() -> None:
    windows = _windows(_green(), laid_short=True)
    if not windows:
        raise RuntimeError("the sample holds no gin laid down short")
    assert [s.wrong for s in (_showdown(*window) for window in windows) if s.wrong] == []


def test_every_rigged_knock_agrees_with_native() -> None:
    assert_agrees(_rigged())
    assert {cut.deal.label for cut, _ in _windows(_rigged())} == set(KNOCKS)


def test_every_showdown_offers_and_scores_as_native_does() -> None:
    assert [shown.wrong for shown in _showdowns() if shown.wrong] == []


def test_the_sample_holds_every_ending_of_a_showdown() -> None:
    assert {shown.how for shown in _showdowns()} == {"gin", "knock", "undercut", "level"}
    assert any(shown.laid_off for shown in _showdowns())


def test_native_pays_nobody_for_equal_counts() -> None:
    paid = {shown.native_paid for shown in _showdowns() if shown.how == "level"}
    assert paid == {(0.0, 0.0)}


def test_native_lets_a_player_discard_the_card_just_taken() -> None:
    def says(state: Any, action: int) -> tuple[Said, ...]:
        if action < len(CARDS) and _phase(state) == "Discard":
            return (("end_discard", CARDS[action]),)
        return _says(state, action)

    result = _sample(_deals(range(2), range(0)), action_map=replace(MAP, says=says))
    assert {d.kind for d in result.disagreements} == {"legal actions"}, result.disagreements[:3]


def test_native_asks_once_more_at_the_end_of_the_stock() -> None:
    asked = replace(
        MAP, over=lambda state: _past_the_knockers_melds(state) and _phase(state) != "Wall"
    )
    result = _sample(_deals(range(1), range(0)), action_map=asked)
    kinds = {d.kind for d in result.disagreements}
    assert kinds and kinds <= {"legal actions", "player to move"}, result.disagreements[:3]


def _taking_every_discard() -> tuple[str, ...]:
    """A line in which each turn takes the discard and leaves another card,
    never knocking, up to native's bound."""
    state = opened(pyspiel.load_game(OURS), 0, ())
    line: list[str] = []
    for number in range(1 + UPCARD_DRAWS):
        for move in ("take_discard" if number else "take_upcard", "end_discard", None):
            offered = _offered(state)
            name = move or min(offered, key=CARDS.index)
            state.apply_action(offered[name])
            line.append(name)
    return tuple(line)


def test_native_cancels_the_hand_at_the_fiftieth_upcard() -> None:
    line = _taking_every_discard()
    last_turn = len(line) - 2
    result = _sample((_deal("no stock drawn", 0, opening=line[:last_turn]),), lines=1, forks=0)
    assert_agrees(result)
    (cut,) = result.cuts
    assert cut.line == line[:last_turn] and _draws(cut) == (0, UPCARD_DRAWS)
    assert cut.returns == (0.0, 0.0) and _native_after(cut).is_terminal()
    assert "end_discard" in _offered(_ours_after(cut))


def test_native_shows_the_defender_the_knock_card() -> None:
    (cut, _), *_rest = _windows(_green())
    knock_card = cut.line[cut.line.index("end_knock") + 1]
    ours, native = _ours_after(cut), _native_after(cut)
    defender = ours.current_player()
    native_card = native.action_to_string(0, CARDS.index(knock_card)).rsplit(" ", 1)[1]
    shown = native.observation_string(MAP.seats[defender])
    assert re.search(rf"^Discard pile: .*{native_card}$", shown, re.M), shown
    assert "face_down=#1" in ours.information_state_string(defender)


def test_our_defender_may_meld_before_laying_off() -> None:
    both = [
        cut
        for cut, _ in _windows(_green())
        if {"declare_meld_d"} < set(_offered(_ours_after(cut)))
        and set(LAYOFFS) & set(_offered(_ours_after(cut)))
    ]
    assert both
    melds = set(MELDS)
    for cut in both:
        assert not melds & set(_native_after(cut).legal_actions()), cut.line


def test_a_run_of_six_is_one_meld_in_ours_alone() -> None:
    first, second = "8s 9s 10s Js Qs Ks 3c 3d 3h 2c", "5h 5c 6d 6h 8d 9c 10h Jd Kc Kd"
    deal = _knock("six in a row", first, second, "Ac")
    bare = replace(
        MAP, over=lambda state: not state.is_chance_node() and _phase(state) == "Layoff"
    )
    result = _sample((deal,), action_map=bare, lines=1, forks=0)
    assert {d.kind for d in result.disagreements} == {"action with no native id"}
    (cut,) = _sample((deal,), lines=1, forks=0).cuts
    assert cut.line == deal.opening and _offers_a_longer_run(_ours_after(cut))


@pytest.mark.parametrize("name", DIFFERENCES)
def test_a_known_difference_names_the_test_that_shows_it(name: str) -> None:
    assert callable(globals()[DIFFERENCES[name].witness])


PLANTS: dict[str, tuple[str, ProjectionLevel, Kind]] = {
    "a hand is shown to every seat": ("Hand", "identity", "ours finer"),
    "a hand is hidden from its owner": ("Hand", "count_only", "ours coarser"),
    "the discard is hidden from every seat": ("Discard", "count_only", "ours coarser"),
}


@pytest.mark.parametrize("fault", PLANTS)
def test_a_planted_visibility_fault_reddens(fault: str) -> None:
    zone_type, level, kind = PLANTS[fault]
    with planted(zone_type, level):
        result = _sample(_deals(range(0), PLANT_SEEDS))
    assert {d.kind for d in result.disagreements} == {kind}, result.disagreements[:3]


BENDS: dict[str, tuple[str, str]] = {
    "the dealer speaks first": (
        "let nd = the player where player is not dealer\n",
        "let nd = dealer\n",
    ),
    "the next turn stays with whoever completed the first": (
        "turns t from (the player where player is not opener)",
        "turns t from opener",
    ),
    "the card just taken may be discarded": (
        "  effect { move all cards from discard_top to taken[actor] }",
        "  effect { move all cards from discard_top to hand[actor] }",
    ),
    "any card may be the knock card": (
        "move chosen one card from hand[actor] where gin_knock_ok(actor, card) to face_down",
        "move chosen one card from hand[actor] to face_down",
    ),
    "the hand ends with three cards in the stock": (
        "until knocked or ((number of cards in deck) <= 2)",
        "until knocked or ((number of cards in deck) <= 3)",
    ),
}


@pytest.mark.parametrize("fault", BENDS)
def test_a_bent_rule_reddens(fault: str, tmp_path: Path) -> None:
    old, new = BENDS[fault]
    stem = "gin_rummy_bent_" + str(list(BENDS).index(fault))
    bent = bent_game(tmp_path, PATH, stem, old, new)
    deals = tuple(_deal(f"made{s}", s, _made(s), game=bent) for s in MADE_SEEDS)
    result = _sample((_deal("seed0", 0), *deals), bent)
    assert {"legal actions", "player to move"} & {d.kind for d in result.disagreements}, (
        result.disagreements[:3]
    )


SCORE_BENDS: dict[str, tuple[str, str]] = {
    "gin pays twenty-five": (
        "match_score[knocker] += 20 + d_count", "match_score[knocker] += 25 + d_count"
    ),
    "an undercut earns no bonus": ("(k_count - d_count) + 10", "(k_count - d_count)"),
    "equal counts are the knocker's": ("if k_count < d_count {", "if k_count <= d_count {"),
    "a layoff is allowed against gin": (
        "  when: (not went_gin)\n"
        "        and (any card in hand[actor] where gin_lay_ok_a(card, knocker))",
        "  when: (any card in hand[actor] where gin_lay_ok_a(card, knocker))",
    ),
}


@pytest.mark.parametrize("fault", SCORE_BENDS)
def test_a_bent_showdown_reddens(fault: str, tmp_path: Path) -> None:
    old, new = SCORE_BENDS[fault]
    stem = "gin_rummy_misscored_" + str(list(SCORE_BENDS).index(fault))
    bent = bent_game(tmp_path, PATH, stem, old, new)
    windows = [window for window in _every_window() if window[0].deal.label in KNOCKS]
    assert any(_showdown(cut, _again(chooser), bent).wrong for cut, chooser in windows)


def test_a_wrong_action_map_reddens() -> None:
    """red under: the two of spades and the two of clubs exchanged."""
    spades, clubs = "2" + SUITS["s"], "2" + SUITS["c"]
    swap = {spades: clubs, clubs: spades}

    def says(state: Any, action: int) -> tuple[Said, ...]:
        return tuple(tuple(swap.get(name, name) for name in said) for said in _says(state, action))

    result = _sample(_deals(range(0), PLANT_SEEDS), action_map=replace(MAP, says=says))
    assert "legal actions" in {d.kind for d in result.disagreements}, result.disagreements[:3]


def test_a_wrong_seating_reddens() -> None:
    """red under: each of our seats sat in native's chair of its number."""
    result = _sample(_deals(range(0), PLANT_SEEDS), action_map=replace(MAP, seats=(0, 1)))
    assert "player to move" in {d.kind for d in result.disagreements}, result.disagreements[:3]
