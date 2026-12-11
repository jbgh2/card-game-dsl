"""The authoring benchmark's real-game check: facts that survive
relabelling, and the differential over them.

Known-positive controls come first, because a differential that always says
"diverges" would pass every reduced-game test: a file agrees with itself
under other seeds, with a copy whose zones are renamed and whose layout is
redone, and with copies that ask one choice as two decisions whose
candidates multiply to the one's. Then the files it must refuse: a reduced
deal, a different variant, and hands made public, the last being the fact
the language exists to derive.

Completeness ledger (decisions.md "Closed-domain completeness")
---------------------------------------------------------------
property:        a playout walks each observation event a seat is shown at
                 most once: the events spelled over a playout are exactly
                 the events in each seat's log at its last choice, so the
                 work of `known_at_choice` is linear in the log, not in the
                 log times the choices; and the count it takes at every
                 choice is the count `_known_identities` takes from scratch.
                 A playout the rules refuse is recorded in the words
                 `cardlang demo` prints for that refusal, after its seed.
                 `choice_bits` and `known_at_choice` do not see how a choice
                 is cut into decisions: decisions whose candidate counts
                 multiply to one decision's count, with nothing shown to the
                 seat between them, choose its bits to the last bit and
                 weigh its knowledge to the same six places, and the
                 differential agrees on the two files; a forced pick adds no
                 bits and weighs nothing; `move chosen N cards` adds what N
                 single-card moves add. Files whose seats know the same at
                 every decision under other candidate counts agree on
                 `known_at_choice`. A playout choosing no bits knows 0.0.
                 `choice_bits` stays exact past a float's range. `compare`
                 on a record against itself returns exactly the table facts
                 and then `PLAYOUT_FACTS`. A removed two-way choice beside a
                 sixteen-way one agrees at 100 playouts a side and diverges
                 at 400, a limit held on both sides.
domain:          the choices of `SEQUENTIAL` (several per seat, cards leaving
                 a hand and named as they land face up) and of Go Fish, on
                 several seeds; and a hand-built pair of views in which a
                 card leaves the seat's zones with no event naming it, which
                 neither game above shows: each names every card a seat
                 holds in that seat's log; a hand-built log that grows
                 between choices, by no event and by two, with nothing in
                 the seat's zones; Go Fish's `known_at_choice` on three
                 seeds, by value. The play refusal of a green file, once
                 per class `extract` records (`PLAY_REFUSALS`, pinned equal
                 to the classes `_as_the_command_line_prints` takes), and
                 its record printed to a Latin-1 stream. The cuts in
                 `FACTORED`, six as two then three and fifteen as three then
                 five (a pair whose base-2 logs, summed in floating point,
                 miss log2(15)), by value on several seeds, and the first
                 through `compare`; two of three cards shown in one move and
                 in two, by value; `REDUCED`, every decision of which is
                 forced, with the pools it reached recorded so the pin cannot
                 pass on a playout that reached none. The cuts in `KNOWING`,
                 the same two counts in a game where the seat knows one card
                 at the number and two at a later choice, by value on several
                 seeds, and the first through `compare`; `FORCED_SHOW`, a
                 forced pick made knowing more than the one choice, with its
                 pools recorded. `KNOCK_WITH` against `KNOCK_WITHOUT`,
                 whose unrounded quotients part in the last bits, through
                 `compare`. `BONUS_WITH` against `BONUS_WITHOUT` at 100 and
                 at 400 playouts a side, a limit pinned on both sides.
                 `REDUCED`'s `known_at_choice`, which chooses no bits;
                 corpus Hearts on one seed, whose product of candidate
                 counts is past a float's range. The facts `compare`
                 returns for one record against itself.
held by:         a single owner, `_SeatKnowledge`, the one reader of a log
                 at a choice, and `cardlang.cli`'s own renderer for the
                 refusal. Integer arithmetic for `choice_bits` and
                 `known_at_choice`: the product of the candidate counts, and
                 of each count raised to its seat's knowledge, are exact, and
                 each log is taken once; `known_at_choice` is rounded to six
                 places.
                 `PlayoutFacts`, the single owner `PLAYOUT_FACTS` is derived
                 from, for every fact extracted being in the registry, and
                 the registry pin, for `compare` comparing the registry
                 whole. These pins witness them.
does not prove:  that a playout's whole cost is linear: `derive` copies the
                 seat's log at each choice. The from-scratch comparison
                 shares the seat's names and helpers with the walk, so it
                 holds the bookkeeping only: which cards a log names is held
                 by the hand-built pins and by Go Fish's values, on those
                 inputs alone. Nor that `_playout` hands `derive` a seat's
                 whole log: the work pin counts against the log `derive` is
                 handed, and a log one event short moves no pinned value.
                 A refusal class `extract` does not catch is recorded as a
                 crash, and one that is the engine's own as the game's
                 (issue #1155). Summing the weighed bits, or the bits beneath
                 them, decision by decision in floating point moves
                 `known_at_choice` by far less than its sixth place and
                 leaves every pin green: the rounding absorbs it. Nor a cut
                 whose later candidates depend on the earlier ones, which
                 changes the playouts themselves; nor a `where jointly`
                 decision, which offers each set of cards once rather than
                 each order of it, against `move chosen N cards` picking
                 the same sets: the two encodings choose different bits
                 (issue #1158). A pool's candidates are counted, duplicates
                 included, by design: uniform play picks among the
                 candidates offered, so the bits count the branching the
                 playouts have; a two-deck pool holding two equal cards
                 counts both, and counting distinct candidates leaves every
                 pin green. A cut whose first decision shows the seat
                 something is a different game, and the facts see it: it
                 makes the second decision knowing more. A cut whose
                 counts multiply to the whole's, with nothing shown
                 between, or a forced pick one file offers and the other
                 performs, meets `max_length`, which counts every pick:
                 where playouts reach the bound, the file with more picks
                 stops sooner and the facts move (`PICK_ONE` and `PICK_TWO`
                 at `max_length: 1` stop on every playout of the second
                 alone); where they do not, that cut or pick changes
                 nothing the facts see. The two facts do not refute every
                 removed rule at 100 playouts a side: a removed decision of
                 few candidates beside wide ones moves `choice_bits` by its
                 share alone, and such a file can pass, as the bonus pair
                 agrees at 100 and diverges at 400.
red under:       not advancing `_SeatKnowledge.read` reddens the work pin
                 (every event is walked again at each later choice), and adding
                 a seat's zone cards to `_SeatKnowledge.named` reddens the
                 hand-built pin (a card that left the hand unnamed stays
                 counted); the playout pins stay green under it. Walking a log
                 from one event past `read` reddens the work pin and the
                 grown-log pin by value. Handing a seat no names reddens the Go
                 Fish pin and the knock pin. The refusal pin is red under
                 formatting either class by its name and message, and the
                 Latin-1 pin under printing the record unescaped. Counting
                 decisions instead of bits reddens both factored pairs through
                 `compare`, the knock pin, the bonus pin at 100, both
                 `FACTORED` and both `KNOWING` pins, the knowledge forced-pick
                 pin, the one-move pin, the Hearts pin, the work pin's value
                 and the Go Fish pin. Summing each decision's log2 in floating
                 point reddens the `FACTORED` fifteen pin and the work pin, and
                 leaves its six pin green. Counting a forced pick as a choice
                 of two reddens both forced-pick pins and the reduced-copy pin.
                 One count per Chooser call reddens the one-move pin and the
                 Hearts pin; the call's whole pool at each of its decisions
                 reddens the one-move pin alone. Leaving `choice_bits` out of
                 `compare` reddens the reduced-copy pin, the seven-card Go Fish
                 pin, the bonus pin at 400 and the registry pin. Skipping
                 `length_stopped` or `winner_count` in `compare`, or dropping a
                 field from `PLAYOUT_FACTS`, reddens the registry pin alone. A
                 playout choosing no bits given 1.0 reddens the zero-bit pin
                 alone; the product taken as a float raises OverflowError in
                 the Hearts pin alone. The unweighted mean over decisions
                 reddens the knowledge pair through `compare`, both `KNOWING`
                 pins and the Go Fish pin; so does weighing by the candidate
                 count instead of its bits. A forced pick weighed as a choice
                 of two reddens the knowledge forced-pick pin alone. Leaving
                 the knowledge out of the weight reddens both `KNOWING` pins,
                 the public-hands pin and the Go Fish pin. Leaving the fact
                 unrounded reddens the knock pin, both `KNOWING` pins and the
                 Go Fish pin.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import fields
from pathlib import Path
from typing import Any

import pytest

from .. import author_facts
from ..author_check import repo_root
from ..author_facts import (
    PLAYOUT_FACTS,
    DifferentialVerdict,
    FactsRecord,
    FactsRunner,
    FactsStatus,
    PlayoutFacts,
    _known_identities,
    _playout,
    compare,
    extract,
    ks_two_sample,
)
from .test_author_check import HIGH_CARD

GO_FISH = repo_root() / "docs" / "games" / "go-fish.cardlang"

_SHOW_ONE = "    each player simultaneously:\n      move chosen 1 card from hand[player] to shown[player]\n"

#: HighCard dealing five and showing four, one at a time: every seat makes
#: several choices, each after the log has grown.
SEQUENTIAL = HIGH_CARD.replace("deal 2 cards", "deal 5 cards").replace(_SHOW_ONE, _SHOW_ONE * 4)

#: HighCard with every zone renamed and the file laid out differently: the
#: same game, so every fact must agree.
RELABELLED = (
    HIGH_CARD.replace("hand", "holding")
    .replace("shown", "faceup")
    .replace("deck ", "stock ")
    .replace("deck\n", "stock\n")
    .replace("from deck", "from stock")
    .replace("  ", "    ")
)

#: HighCard dealing one card instead of two: it checks, it plays, and no
#: seat ever has a choice. A smaller game.
REDUCED = HIGH_CARD.replace("deal 2 cards", "deal 1 card")


#: One uniform number in 0..5, asked once.
PICK_ONE = """\
game PickOne {
  players: 2
  max_length: 20
  cards: standard52
  ranking: aces high
  zones { deck : Deck }
  state { score[player] : Integer = 0 }
  phase play {
    as 0 {
      score[0] := choose integer in 0 .. 5
    }
  }
  winner: highest score
}
"""

#: The same number asked as two questions whose options multiply to six:
#: the same game as `PICK_ONE`.
PICK_TWO = """\
game PickTwo {
  players: 2
  max_length: 20
  cards: standard52
  ranking: aces high
  zones { deck : Deck }
  state { score[player] : Integer = 0 }
  phase play {
    as 0 {
      let high = choose integer in 0 .. 1
      let low = choose integer in 0 .. 2
      score[0] := 3 * high + low
    }
  }
  winner: highest score
}
"""


#: Each game asked as one decision, as two whose candidate counts multiply to
#: the one's, and that count. Fifteen as three then five is a pair whose
#: base-2 logs, summed in floating point, are not log2(15).
FACTORED = {
    "6 = 2 x 3": (PICK_ONE, PICK_TWO, 6),
    "15 = 3 x 5": (
        PICK_ONE.replace("in 0 .. 5", "in 0 .. 14"),
        PICK_TWO.replace("in 0 .. 2", "in 0 .. 4")
        .replace("in 0 .. 1", "in 0 .. 2")
        .replace("3 * high", "5 * high"),
        15,
    ),
}

_THREE_CARDS = HIGH_CARD.replace("deal 2 cards", "deal 3 cards")

#: HighCard dealing three and showing two: in one move, and in two moves of
#: one card each. The same game.
TWO_AT_ONCE = _THREE_CARDS.replace("move chosen 1 card", "move chosen 2 cards")
TWO_ONE_BY_ONE = _THREE_CARDS.replace(_SHOW_ONE, _SHOW_ONE * 2)


#: Seat 0 picks a number in 0..5 knowing one card; each seat is dealt a
#: second and shows one of its two.
CARDS_ONE = """\
game CardsOne {
  players: 2
  max_length: 20
  cards: standard52
  ranking: aces high
  zones {
    deck          : Deck
    hand[player]  : Hand<player>
    shown[player] : PublicHand<player>
  }
  state { score[player] : Integer = 0 }
  phase deal {
    shuffle deck
    for each player p: deal 1 card from deck to hand[p]
  }
  phase bid {
    as 0 {
      score[0] := choose integer in 0 .. 5
    }
    for each player p: deal 1 card from deck to hand[p]
  }
  phase showdown {
    each player simultaneously:
      move chosen 1 card from hand[player] to shown[player]
    let a = sum of rank_value(card) over cards in shown[0]
    let b = sum of rank_value(card) over cards in shown[1]
    if a > b { score[0] += 1 } else { score[1] += 1 }
  }
  winner: highest score
}
"""

#: `CARDS_ONE` with the number asked as 0..1 and then 0..2, nothing shown
#: between the two: the same game.
CARDS_TWO = CARDS_ONE.replace("game CardsOne", "game CardsTwo").replace(
    "      score[0] := choose integer in 0 .. 5\n",
    "      let high = choose integer in 0 .. 1\n"
    "      let low = choose integer in 0 .. 2\n"
    "      score[0] := 3 * high + low\n",
)

#: Each pair of `CARDS_ONE` and a copy asking its number as two questions,
#: and how many numbers it offers.
KNOWING = {
    "6 = 2 x 3": (CARDS_ONE, CARDS_TWO, 6),
    "15 = 3 x 5": (
        CARDS_ONE.replace("in 0 .. 5", "in 0 .. 14"),
        CARDS_TWO.replace("in 0 .. 2", "in 0 .. 4")
        .replace("in 0 .. 1", "in 0 .. 2")
        .replace("3 * high", "5 * high"),
        15,
    ),
}

#: `CARDS_ONE` with the second card dealt to a zone of its own, so each seat
#: shows its one card from `hand`, a forced pick, knowing two.
#: Two files whose seats know the same cards at every decision and whose
#: candidate counts differ: `KNOCK_WITH` adds a two-way choice beside each
#: card laid. Not one game; what each seat knows at its choices is the same.
KNOCK_WITH = """\
game KnockWith {
  players: 2
  max_length: 2000
  cards: standard52
  ranking: aces high
  zones {
    deck          : Deck
    hand[player]  : Hand<player>
    pile          : FaceDownPile
    seen          : Discard
  }
  state { score[player] : Integer = 0 }
  phase deal {
    shuffle deck
    for each player p: deal 6 cards from deck to hand[p]
  }
  phase play {
    repeat until (number of cards in seen where card.rank is A) >= 2 or (number of cards in deck) < 3 {
      draw 1 card from deck to seen
      for each player p: as p {
        move chosen 1 card from hand[actor] to pile
        if (choose integer in 0 .. 1) is 1 { score[actor] += 1 }
        draw 1 card from deck to hand[actor]
      }
    }
  }
  winner: highest score
}
"""
KNOCK_WITHOUT = KNOCK_WITH.replace("game KnockWith", "game KnockWithout").replace(
    "        if (choose integer in 0 .. 1) is 1 { score[actor] += 1 }\n", ""
)

#: A two-way choice beside a sixteen-way one, over a number of turns that
#: varies from playout to playout; `BONUS_WITHOUT` removes the two-way
#: choice, a different game whose bits differ by that choice's share.
BONUS_WITH = """\
game BonusWith {
  players: 2
  max_length: 2000
  cards: standard52
  ranking: aces high
  zones {
    deck : Deck
    pile : FaceDownPile
  }
  state { score[player] : Integer = 0 }
  phase deal {
    shuffle deck
  }
  phase play {
    repeat until (number of cards in pile where card.rank is A) >= 2 {
      draw 1 card from deck to pile
      for each player p: as p {
        score[actor] += choose integer in 1 .. 16
        if (choose integer in 0 .. 1) is 1 { score[actor] += 1 }
      }
    }
  }
  winner: highest score
}
"""
BONUS_WITHOUT = BONUS_WITH.replace("game BonusWith", "game BonusWithout").replace(
    "        if (choose integer in 0 .. 1) is 1 { score[actor] += 1 }\n", ""
)

FORCED_SHOW = CARDS_ONE.replace(
    "    hand[player]  : Hand<player>\n",
    "    hand[player]  : Hand<player>\n    pile[player]  : Hand<player>\n",
).replace(
    "    for each player p: deal 1 card from deck to hand[p]\n  }\n  phase showdown",
    "    for each player p: deal 1 card from deck to pile[p]\n  }\n  phase showdown",
)


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _pool_sizes(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The candidate count of every decision a playout makes from here on."""
    from cardlang.runtime import chooser

    sizes: list[int] = []
    walk = chooser.sequential_decisions

    def counting(player: int, candidates: list[Any], n: int, decide: Any) -> list[Any]:
        def deciding(actor: int, pool: list[Any]) -> Any:
            sizes.append(len(pool))
            return decide(actor, pool)

        return walk(player, candidates, n, deciding)

    monkeypatch.setattr(chooser, "sequential_decisions", counting)
    return sizes


def test_ks_on_identical_and_disjoint_samples() -> None:
    assert ks_two_sample([1.0, 2.0, 3.0] * 10, [1.0, 2.0, 3.0] * 10) == (0.0, 1.0)
    statistic, p_value = ks_two_sample([0.0] * 40, [1.0] * 40)
    assert statistic == 1.0
    assert p_value < 1e-12


def test_high_card_agrees_with_itself_under_other_seeds(tmp_path: Path) -> None:
    path = _write(tmp_path, "game.cardlang", HIGH_CARD)
    ref = extract(path, playouts=30, seed_start=0)
    other = extract(path, playouts=30, seed_start=500)
    assert compare(ref, other).verdict is DifferentialVerdict.AGREES


def test_a_relabelled_copy_agrees(tmp_path: Path) -> None:
    ref = extract(_write(tmp_path, "a.cardlang", HIGH_CARD), playouts=30, seed_start=0)
    copy = extract(_write(tmp_path, "b.cardlang", RELABELLED), playouts=30, seed_start=0)
    assert copy.status is FactsStatus.OK, copy.detail
    assert "holding" in RELABELLED and "hand" not in RELABELLED
    assert compare(ref, copy).verdict is DifferentialVerdict.AGREES


def test_a_reduced_copy_diverges(tmp_path: Path) -> None:
    ref = extract(_write(tmp_path, "a.cardlang", HIGH_CARD), playouts=30, seed_start=0)
    reduced = extract(_write(tmp_path, "b.cardlang", REDUCED), playouts=30, seed_start=0)
    assert reduced.status is FactsStatus.OK, reduced.detail
    result = compare(ref, reduced)
    assert result.verdict is DifferentialVerdict.DIVERGES
    assert {c.fact for c in result.comparisons if not c.agrees} >= {"choice_bits"}


def test_a_choice_asked_as_two_factored_questions_agrees(tmp_path: Path) -> None:
    one = extract(_write(tmp_path, "one.cardlang", PICK_ONE), playouts=100, seed_start=0)
    two = extract(_write(tmp_path, "two.cardlang", PICK_TWO), playouts=100, seed_start=0)
    assert (one.status, two.status) == (FactsStatus.OK, FactsStatus.OK), (one.detail, two.detail)
    result = compare(one, two)
    assert result.verdict is DifferentialVerdict.AGREES, [c for c in result.comparisons if not c.agrees]


def test_what_a_seat_knows_at_a_choice_asked_as_two_factored_questions_agrees(
    tmp_path: Path,
) -> None:
    one = extract(_write(tmp_path, "one.cardlang", CARDS_ONE), playouts=100, seed_start=0)
    two = extract(_write(tmp_path, "two.cardlang", CARDS_TWO), playouts=100, seed_start=0)
    assert (one.status, two.status) == (FactsStatus.OK, FactsStatus.OK), (one.detail, two.detail)
    result = compare(one, two)
    assert result.verdict is DifferentialVerdict.AGREES, [c for c in result.comparisons if not c.agrees]


def test_the_same_knowledge_under_other_candidate_counts_agrees(tmp_path: Path) -> None:
    one = extract(_write(tmp_path, "one.cardlang", KNOCK_WITH), playouts=100, seed_start=0)
    two = extract(_write(tmp_path, "two.cardlang", KNOCK_WITHOUT), playouts=100, seed_start=0)
    assert (one.status, two.status) == (FactsStatus.OK, FactsStatus.OK), (one.detail, two.detail)
    known = {c.fact: c for c in compare(one, two).comparisons}["known_at_choice"]
    assert known.agrees, known


@pytest.mark.parametrize(("playouts", "refuted"), [(100, False), (400, True)])
def test_a_removed_narrow_choice_beside_wide_ones_is_refuted_only_at_more_playouts(
    tmp_path: Path, playouts: int, refuted: bool
) -> None:
    # A limit, pinned on both sides: removing the two-way choice moves the
    # bits by its share alone, which 100 playouts a side do not resolve and
    # 400 do.
    with_it = extract(_write(tmp_path, "w.cardlang", BONUS_WITH), playouts=playouts, seed_start=0)
    without = extract(_write(tmp_path, "o.cardlang", BONUS_WITHOUT), playouts=playouts, seed_start=0)
    result = compare(with_it, without)
    assert (result.verdict is DifferentialVerdict.DIVERGES) is refuted, result.comparisons


@pytest.mark.parametrize("pair", sorted(KNOWING))
def test_what_a_seat_knows_weighs_by_the_bits_it_chooses(
    tmp_path: Path, pair: str
) -> None:
    whole, cut, options = KNOWING[pair]
    # Seat 0 picks the number knowing one card; each seat then picks one of
    # two cards knowing two.
    expected = round(math.log2(options**1 * 2**2 * 2**2) / math.log2(options * 2 * 2), 6)
    for text in (whole, cut):
        record = extract(_write(tmp_path, "g.cardlang", text), playouts=5, seed_start=0)
        assert record.status is FactsStatus.OK, record.detail
        assert {p.known_at_choice for p in record.playouts} == {expected}


def test_a_forced_pick_weighs_nothing_in_what_a_seat_knows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from cardlang.pipeline import check_source

    game = check_source(_write(tmp_path, "g.cardlang", FORCED_SHOW))
    pools = _pool_sizes(monkeypatch)
    known = [_playout(game, seed).known_at_choice for seed in range(3)]
    assert sorted(set(pools)) == [1, 6]
    # Only the number weighs, and seat 0 picks it knowing one card.
    assert known == [1.0] * 3


@pytest.mark.parametrize("pair", sorted(FACTORED))
def test_a_factored_choice_adds_the_bits_of_the_whole_to_the_last_bit(
    tmp_path: Path, pair: str
) -> None:
    whole, cut, options = FACTORED[pair]
    for text in (whole, cut):
        record = extract(_write(tmp_path, "g.cardlang", text), playouts=5, seed_start=0)
        assert record.status is FactsStatus.OK, record.detail
        assert {p.choice_bits for p in record.playouts} == {math.log2(options)}


def test_cards_chosen_in_one_move_add_the_bits_of_one_move_each(tmp_path: Path) -> None:
    for text in (TWO_AT_ONCE, TWO_ONE_BY_ONE):
        record = extract(_write(tmp_path, "g.cardlang", text), playouts=5, seed_start=0)
        assert record.status is FactsStatus.OK, record.detail
        # Each seat picks two of three in order: three, then two.
        assert {p.choice_bits for p in record.playouts} == {math.log2((3 * 2) ** 2)}


def test_a_forced_pick_adds_no_bits(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from cardlang.pipeline import check_source

    game = check_source(_write(tmp_path, "g.cardlang", REDUCED))
    pools = _pool_sizes(monkeypatch)
    bits = [_playout(game, seed).choice_bits for seed in range(3)]
    assert pools and set(pools) == {1}
    assert bits == [0.0] * 3


def test_a_playout_that_chooses_no_bits_knows_nothing_at_its_choices(tmp_path: Path) -> None:
    from cardlang.pipeline import check_source

    game = check_source(_write(tmp_path, "g.cardlang", REDUCED))
    assert [_playout(game, seed).known_at_choice for seed in range(3)] == [0.0] * 3


def test_a_playout_choosing_past_a_float_still_has_its_bits() -> None:
    # A Hearts hand chooses more bits than a float's exponent holds as a
    # product, so the product stays an integer until its log is taken.
    from cardlang.pipeline import check_source

    facts = _playout(check_source(repo_root() / "docs" / "games" / "hearts.cardlang"), 0)
    assert facts.choice_bits > 1024


def test_compare_compares_every_fact_extracted(tmp_path: Path) -> None:
    record = extract(_write(tmp_path, "g.cardlang", PICK_ONE), playouts=5, seed_start=0)
    assert record.status is FactsStatus.OK, record.detail
    compared = tuple(row.fact for row in compare(record, record).comparisons)
    assert compared == ("players", "component_set", *PLAYOUT_FACTS)
    assert set(PLAYOUT_FACTS) == {f.name for f in fields(PlayoutFacts)} - {"seed"}


@pytest.fixture(scope="module")
def go_fish_reference() -> FactsRecord:
    return extract(GO_FISH, playouts=20, seed_start=0)


def test_go_fish_agrees_with_itself_under_other_seeds(go_fish_reference: FactsRecord) -> None:
    other = extract(GO_FISH, playouts=20, seed_start=1000)
    assert compare(go_fish_reference, other).verdict is DifferentialVerdict.AGREES


@pytest.mark.parametrize(
    ("old", "new", "fact"),
    [
        ("deal 5 cards from deck to each hand", "deal 7 cards from deck to each hand", "choice_bits"),
        ("hand[player] : Hand<player> ", "hand[player] : PublicHand<player> ", "known_at_choice"),
    ],
    ids=["seven-card deal", "hands made public"],
)
def test_a_changed_go_fish_diverges_on_the_fact_it_moved(
    tmp_path: Path, go_fish_reference: FactsRecord, old: str, new: str, fact: str
) -> None:
    text = GO_FISH.read_text(encoding="utf-8")
    assert old in text
    changed = extract(_write(tmp_path, "g.cardlang", text.replace(old, new)), playouts=20, seed_start=0)
    assert changed.status is FactsStatus.OK, changed.detail
    result = compare(go_fish_reference, changed)
    assert result.verdict is DifferentialVerdict.DIVERGES
    assert fact in {c.fact for c in result.comparisons if not c.agrees}


def test_a_green_file_that_refuses_at_play_does_not_play(tmp_path: Path) -> None:
    path = _write(tmp_path, "game.cardlang", HIGH_CARD.replace("move chosen 1 card", "move chosen 3 cards"))
    candidate = FactsRunner(repo_root=repo_root(), playouts=3).run(path)
    assert candidate.status is FactsStatus.PLAY_REFUSED
    ref = extract(_write(tmp_path, "ref.cardlang", HIGH_CARD), playouts=3, seed_start=0)
    assert compare(ref, candidate).verdict is DifferentialVerdict.DOES_NOT_PLAY


def test_the_subprocess_reports_a_crash_and_a_hang(tmp_path: Path) -> None:
    runner = FactsRunner(repo_root=repo_root(), playouts=3)
    assert runner.run(tmp_path / "missing.cardlang").status is FactsStatus.CRASHED
    slow = FactsRunner(repo_root=repo_root(), playouts=3, timeout_seconds=0.01)
    assert slow.run(_write(tmp_path, "game.cardlang", HIGH_CARD)).status is FactsStatus.TIMED_OUT


def test_a_reference_without_facts_compares_nothing() -> None:
    nothing = FactsRecord(FactsStatus.CRASHED, detail="boom")
    some = FactsRecord(FactsStatus.OK, 2, "standard52", (PlayoutFacts(0, 1.0, 0, 1, 2.0),))
    assert compare(nothing, some).verdict is DifferentialVerdict.NOT_COMPARABLE


def test_a_seat_knows_the_cards_its_log_names_as_well_as_those_it_sees() -> None:
    from cardlang.openspiel.infostate import SeatView
    from cardlang.runtime.observe import AnnounceEvent, MovementEvent
    from cardlang.runtime.values import Card

    view = SeatView(
        player=0,
        zones=(("hand[0]", (Card("A", "spades"), Card("2", "hearts"))), ("hand[1]", 2), ("deck", None)),
        state=(),
        obs_log=(
            MovementEvent("hand[1]", 1, "trick", ("5♣",)),
            MovementEvent("hand[0]", 1, "trick", ("A♠",)),
            AnnounceEvent(1, "pass"),
        ),
    )
    names = frozenset({"A♠", "2♥", "5♣", "9♦"})
    # Two in the hand and one more the log names; the hand's ace is not
    # counted twice, and a word that is no card is not a card.
    assert _known_identities(view, names) == 3


def test_a_playout_reads_each_observation_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from cardlang.openspiel import infostate
    from cardlang.pipeline import check_source
    from cardlang.runtime.observe import EVENT_KINDS, ObservationEvent

    spelled = [0]
    for kind in EVENT_KINDS.values():

        def counting(event: Any, _spell: Any = kind.spelled) -> Any:
            spelled[0] += 1
            return _spell(event)

        monkeypatch.setattr(kind, "spelled", counting)
    at_last_choice: dict[int, int] = {}
    derive = infostate.derive

    def holding(player: int, rs: Any, log: Sequence[ObservationEvent]) -> Any:
        at_last_choice[player] = len(log)
        return derive(player, rs, log)

    monkeypatch.setattr(infostate, "derive", holding)
    game = check_source(_write(tmp_path, "g.cardlang", SEQUENTIAL))
    facts = _playout(game, 0)
    # Each seat shows four of five cards one at a time: 5 x 4 x 3 x 2 apiece.
    assert facts.choice_bits == math.log2(120 * 120)
    assert sum(at_last_choice.values()) > 0
    assert spelled[0] == sum(at_last_choice.values())


@pytest.mark.parametrize("source", ["sequential", "go-fish"])
def test_the_count_at_every_choice_is_the_count_from_scratch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source: str
) -> None:
    from cardlang.pipeline import check_source

    path = GO_FISH if source == "go-fish" else _write(tmp_path, "g.cardlang", SEQUENTIAL)
    game = check_source(path)
    knowledge = author_facts._SeatKnowledge
    known = knowledge.known
    compared = [0]

    def checked(self: Any, view: Any) -> int:
        count = known(self, view)
        assert count == _known_identities(view, self.names)
        compared[0] += 1
        return count

    monkeypatch.setattr(knowledge, "known", checked)
    pools = _pool_sizes(monkeypatch)
    for seed in range(5):
        _playout(game, seed)
    assert compared[0] == sum(size >= 2 for size in pools) > 0


def test_go_fish_knowledge_is_held_by_value() -> None:
    from cardlang.pipeline import check_source

    game = check_source(GO_FISH)
    assert [_playout(game, seed).known_at_choice for seed in range(3)] == [13.731768, 12.522646, 13.118834]


def test_a_card_that_leaves_the_view_unnamed_is_no_longer_known() -> None:
    from cardlang.openspiel.infostate import SeatView
    from cardlang.runtime.values import Card

    names = frozenset({"A♠", "2♥"})
    holding = SeatView(player=0, zones=(("hand[0]", (Card("A", "spades"),)),), state=(), obs_log=())
    emptied = SeatView(player=0, zones=(("hand[0]", ()),), state=(), obs_log=())
    seat = author_facts._SeatKnowledge(names)
    assert [seat.known(holding), seat.known(emptied)] == [
        _known_identities(holding, names),
        _known_identities(emptied, names),
    ] == [1, 0]


def test_a_card_named_after_a_choice_is_counted_at_the_next() -> None:
    from cardlang.openspiel.infostate import SeatView
    from cardlang.runtime.observe import MovementEvent

    names = frozenset({"A\u2660", "2\u2665", "5\u2663"})
    log = (
        MovementEvent("hand[1]", 1, "trick", ("5\u2663",)),
        MovementEvent("hand[2]", 2, "trick", ("A\u2660",)),
        MovementEvent("hand[3]", 3, "trick", ("2\u2665",)),
    )
    views = [SeatView(player=0, zones=(), state=(), obs_log=log[:shown]) for shown in (1, 1, 3)]
    seat = author_facts._SeatKnowledge(names)
    assert [seat.known(view) for view in views] == [
        _known_identities(view, names) for view in views
    ] == [1, 1, 3]


#: HighCard refusing at play, once per class of refusal `extract` records:
#: the engine refusing the game's text, and the game's own `error(...)`.
PLAY_REFUSALS = {
    "GameDescriptionError": HIGH_CARD.replace("move chosen 1 card", "move chosen 3 cards"),
    "IllegalMove": HIGH_CARD.replace(
        "    let b = ", '    let c = if a > 99 then 1 else error("a low card was shown")\n    let b = '
    ),
}


def test_every_class_of_play_refusal_has_its_game() -> None:
    recorded = author_facts._as_the_command_line_prints.__annotations__["exc"]
    assert set(recorded.split(" | ")) == set(PLAY_REFUSALS)


@pytest.mark.parametrize("refusal", sorted(PLAY_REFUSALS))
def test_a_play_refusal_reads_as_the_command_line_prints_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, refusal: str
) -> None:
    from cardlang.cli import main

    raised: list[str] = []
    told = author_facts._as_the_command_line_prints

    def telling(path: Path, exc: Any) -> str:
        raised.extend(base.__name__ for base in type(exc).__mro__)
        return told(path, exc)

    monkeypatch.setattr(author_facts, "_as_the_command_line_prints", telling)
    path = _write(tmp_path, "game.cardlang", PLAY_REFUSALS[refusal])
    record = extract(path, playouts=2, seed_start=0)
    assert record.status is FactsStatus.PLAY_REFUSED
    capsys.readouterr()
    assert main(["demo", str(path), "--seed", "0"]) != 0
    printed = capsys.readouterr().err.rstrip("\n")
    assert refusal in raised
    assert f"{path}:" in printed
    assert record.detail == f"seed 0:\n{printed}"


def test_a_refusal_record_prints_under_a_terminal_that_is_not_unicode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import io
    import json
    import sys

    path = _write(tmp_path, "game.cardlang", PLAY_REFUSALS["GameDescriptionError"])
    record = extract(path, playouts=1, seed_start=0)
    assert not record.detail.isascii()
    printed = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(printed, encoding="latin-1"))
    assert author_facts.main([str(path), "--playouts", "1"]) == 0
    sys.stdout.flush()
    told = json.loads(printed.getvalue().decode("latin-1"))
    assert (told["status"], told["detail"]) == (record.status.value, record.detail)
