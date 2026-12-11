"""A name a round slot does not take is refused naming what the slot does take.

property:        a trick round whose `winner` or `early` names a word the
                 language does not have is refused at the round, with the
                 slot's code, and the refusal names every member the slot
                 takes, each with a parenthetical saying what it is for;
                 the Near Misses of a slip stay offered beside the list. A
                 climbing round's `combinations` or `follows` naming a word
                 the language does not have is refused at the round, with
                 the slot's code, and a `follows` beside a registered engine
                 names the engine's own follows query.
domain:          every (round node, field) key of `_ROUND_QUERY_REGISTRIES`,
                 each crossed with the presence of a Trick Order where the
                 key is a trick round's (the slot's members are told whole
                 on both sides of the presence partition, though only one
                 side's members check there), and with the climb engine's
                 two kinds where it is a climbing round's. A slip is a word
                 far from every member, and the probes below are the
                 plausible wrong words: a near miss, a Trick Order function,
                 another slot's member. A climbing round's `combinations`
                 takes the game's own Combination Catalogues beside the
                 registered engines, and its `follows` a function of the
                 game beside a catalogue, so those slots are held to a loud,
                 coded, located refusal and not to a list; which words that
                 refusal should name is issue #1163. The move type a round
                 form runs is told by its own refusal
                 (tests/test_construct_combination_validity.py::test_rejects_a_trick_round_naming_another_move_type).
registry:        slots: `cardlang.resolve._ROUND_QUERY_REGISTRIES`; Trick
                 Order presence: `cardlang.kernel_contracts.has_trick_order`;
                 climb engines: `cardlang.builtins.functions.PRIMITIVE_CLIMB_ENGINES`;
                 hosts: `docs/games/*.cardlang`, one table keyed by slot and
                 pinned to the slot axis.
held by:         Unrepresentable for a member's purpose: a trick slot's
                 names derive from its table of purposes
                 (`cardlang.builtins.functions.TRICK_WINNER_PURPOSES`,
                 `cardlang.builtins.functions.PRIMITIVE_EARLY_PREDICATE_PURPOSES`),
                 so no member exists without one. Derived and Pinned for the
                 list: the refusal builds it from those tables, and each cell
                 reads the members from the registry the resolver checks the
                 slot against, so a list written by hand, or a member
                 reaching the registry by another route, reddens its cell.
does not prove:  that a purpose is true of its member's runtime behaviour;
                 the purposes are prose, read by review against the
                 winners' bodies (tests/test_trump_slot_class.py executes
                 those).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from cardlang import kernel_contracts as K
from cardlang.ast import nodes as n
from cardlang.builtins.functions import (
    PRIMITIVE_CLIMB_ENGINES,
    PRIMITIVE_EARLY_PREDICATE_PURPOSES,
    TRICK_WINNER_PURPOSES,
)
from cardlang.diagnostic_codes import Code
from cardlang.diagnostics import Diagnostic, DiagnosticError
from cardlang.parse import parse_text
from cardlang.pipeline import check_dsl
from cardlang.resolve import _ROUND_QUERY_REGISTRIES

_ROOT = Path(__file__).resolve().parent.parent

#: A word far from every member of every slot.
_FAR = "highest_card_by"

_Key = tuple[type, str]


@dataclass(frozen=True)
class Host:
    """A corpus game, and the slot text a probe replaces in it (`{name}` the
    slot's word)."""

    game: str
    slot_text: str

    def source(self, name: str) -> str:
        text = (_ROOT / self.game).read_text()
        current = self.slot_text.format(name=self.current)
        assert current in text, (self.game, current)
        return text.replace(current, self.slot_text.format(name=name), 1)

    @property
    def current(self) -> str:
        return _CURRENT[(self.game, self.slot_text)]


# The hosts of each slot, by context: a trick slot's by Trick Order presence,
# a climb slot's by engine kind.
_HOSTS: dict[_Key, dict[str, Host]] = {
    (n.TrickRound, "winner_fn"): {
        "no Trick Order": Host("docs/games/hearts.cardlang", "winner {name}"),
        "Trick Order": Host("docs/games/belote.cardlang", "winner {name}"),
    },
    (n.TrickRound, "early_termination"): {
        "no Trick Order": Host(
            "docs/games/getaway.cardlang", "winner highest_of_led_suit early {name}"
        ),
        "Trick Order": Host(
            "docs/games/belote.cardlang", "winner highest_by_trick_order early {name}"
        ),
    },
    (n.ClimbRound, "combos_fn"): {
        "catalogue": Host("docs/games/big-two.cardlang", "combinations {name} follows"),
        "registered engine": Host("docs/games/tichu.cardlang", "combinations {name} follows"),
    },
    (n.ClimbRound, "follows_fn"): {
        "catalogue": Host("docs/games/big-two.cardlang", "follows {name}"),
        "registered engine": Host("docs/games/tichu.cardlang", "follows {name}"),
    },
}

# What each host's slot holds today. Belote's round has no `early`, so its
# early host writes one onto the round it has.
_CURRENT: dict[tuple[str, str], str] = {
    ("docs/games/hearts.cardlang", "winner {name}"): "highest_of_led_suit",
    ("docs/games/belote.cardlang", "winner {name}"): "highest_by_trick_order",
    (
        "docs/games/getaway.cardlang",
        "winner highest_of_led_suit early {name}",
    ): "on_play_off_led_suit",
    ("docs/games/big-two.cardlang", "combinations {name} follows"): "big_two",
    ("docs/games/tichu.cardlang", "combinations {name} follows"): "tichu_lead_options",
    ("docs/games/big-two.cardlang", "follows {name}"): "big_two_follows",
    ("docs/games/tichu.cardlang", "follows {name}"): "tichu_follows",
}


def _belote_early_source(name: str) -> str:
    text = (_ROOT / "docs/games/belote.cardlang").read_text()
    old = "winner highest_by_trick_order"
    assert old in text
    return text.replace(old, f"{old} early {name}", 1)


def _probe_source(key: _Key, context: str, name: str) -> str:
    host = _HOSTS[key][context]
    if host.game == "docs/games/belote.cardlang" and key[1] == "early_termination":
        return _belote_early_source(name)
    return host.source(name)


def _refusals(source: str, name: str) -> list[Diagnostic]:
    """Every refusal the probe draws, and of them the ones telling `name`."""
    with pytest.raises(DiagnosticError) as raised:
        check_dsl(source, source_name="probe.cardlang")
    told = [t.diagnostic for t in raised.value.told]
    return [d for d in told if f"'{name}'" in d.message]


_CODES: dict[_Key, Code] = {
    (n.TrickRound, "winner_fn"): Code.UNKNOWN_TRICK_ROUND_FUNCTION,
    (n.TrickRound, "early_termination"): Code.UNKNOWN_TRICK_ROUND_FUNCTION,
    (n.ClimbRound, "combos_fn"): Code.CLIMB_ROUND_LEAD_AND_FOLLOWS_MISMATCH,
}


def _code(key: _Key, context: str) -> Code:
    if key == (n.ClimbRound, "follows_fn"):
        # Beside a catalogue, `follows` names a function of the game.
        return (
            Code.UNKNOWN_FUNCTION
            if context == "catalogue"
            else Code.CLIMB_ROUND_LEAD_AND_FOLLOWS_MISMATCH
        )
    return _CODES[key]


#: Each listed slot's purposes, as its registry entries state them.
_PURPOSES: dict[_Key, dict[str, str]] = {
    (n.TrickRound, "winner_fn"): TRICK_WINNER_PURPOSES,
    (n.TrickRound, "early_termination"): PRIMITIVE_EARLY_PREDICATE_PURPOSES,
}

_CELLS = [
    pytest.param(
        key,
        context,
        id=f"{key[0].__name__}.{key[1]}-{context.replace(' ', '_')}",
    )
    for key in sorted(_ROUND_QUERY_REGISTRIES, key=lambda k: (k[0].__name__, k[1]))
    for context in _HOSTS.get(key, {"(no host)": Host("", "")})
]


def _told(message: str, key: _Key, member: str) -> bool:
    """Whether `message` names `member` with its purpose."""
    purpose = _PURPOSES[key].get(member)
    return purpose is not None and f"`{member}` ({purpose})" in message


def test_every_slot_has_hosts() -> None:
    """The host table covers the slot axis exactly, and each trick host sits
    on the side of the Trick Order partition its label says.

    red under: a fifth key in `_ROUND_QUERY_REGISTRIES`.
    """
    assert set(_HOSTS) == set(_ROUND_QUERY_REGISTRIES)
    for key in _PURPOSES:
        for context, host in _HOSTS[key].items():
            game = parse_text((_ROOT / host.game).read_text(), host.game)
            assert K.has_trick_order(game) == (context == "Trick Order"), (key, context)


@pytest.mark.parametrize(("key", "context"), _CELLS)
def test_a_far_word_is_refused_naming_what_the_slot_takes(key: _Key, context: str) -> None:
    """red under (the trick cells): the winner refusal's list written out by
    hand as today's winners, then a fourth winner planted in
    `BUILTIN_TRICK_WINNER_PURPOSES`; or a name joined to `TRICK_WINNER_NAMES`
    outside the tables.

    red under (the climb cells): drop `; '{lead}' follows with '{own}'`
    from the registered engine's `follows` refusal in
    `_resolve_climb_engines`; and pass `None` for the span of its
    `combinations` refusal.
    """
    refusals = _refusals(_probe_source(key, context, _FAR), _FAR)
    assert refusals, f"no refusal names '{_FAR}'"
    first = refusals[0]
    assert first.code is _code(key, context)
    assert first.span is not None
    if key in _PURPOSES:
        for member in sorted(_ROUND_QUERY_REGISTRIES[key]):
            assert _told(first.message, key, member), (member, first.message)
    elif key == (n.ClimbRound, "follows_fn") and context == "registered engine":
        for lead, own in PRIMITIVE_CLIMB_ENGINES.items():
            assert f"'{own}'" in first.message, (lead, first.message)


# --------------------------------------------------------------------------
# Misuse probes: the plausible wrong words in the winner slot.
# --------------------------------------------------------------------------

_WINNER: _Key = (n.TrickRound, "winner_fn")

_PROBES = [
    # A slip one edit from the member that checks in the host.
    pytest.param("Trick Order", "highest_by_trick_ordr", ("highest_by_trick_order",), id="near-trick-order"),
    pytest.param("no Trick Order", "highest_of_lead_suit", ("highest_of_led_suit",), id="near-led-suit"),
    # A Trick Order function named as the winner itself.
    pytest.param("Trick Order", "card_strength", (), id="trick-order-function"),
    # Another slot's member.
    pytest.param("no Trick Order", "tichu_lead_options", (), id="climb-query"),
    pytest.param("no Trick Order", "on_play_off_led_suit", ("highest_of_led_suit",), id="early-predicate"),
]


@pytest.mark.parametrize(("context", "word", "offered"), _PROBES)
def test_a_wrong_winner_is_told_the_winners_and_its_near_misses(
    context: str, word: str, offered: tuple[str, ...]
) -> None:
    refusals = _refusals(_probe_source(_WINNER, context, word), word)
    assert refusals, f"no refusal names '{word}'"
    first = refusals[0]
    assert first.code is Code.UNKNOWN_TRICK_ROUND_FUNCTION
    assert first.near_misses == offered
    for member in sorted(_ROUND_QUERY_REGISTRIES[_WINNER]):
        assert _told(first.message, _WINNER, member), (member, first.message)


def test_a_near_miss_of_a_winner_the_game_refuses_is_not_offered() -> None:
    """A game with no Trick Order is not offered the Trick Order's winner as a
    Near Miss, since it would be refused there; the list still names it, with
    what it needs.

    red under: drop the `_winner_refusals` filter from the winner slot's
    Near Miss pool in `_validate_refs`.
    """
    word = "highest_by_trick_ordr"
    refusals = _refusals(_probe_source(_WINNER, "no Trick Order", word), word)
    assert refusals[0].near_misses == ()


# --------------------------------------------------------------------------
# Each winner's purpose is a remedy: following it checks.
# --------------------------------------------------------------------------

# The issue's witness: a trick round whose winner names a trump.
_WINNER_SLOT = """game WinnerSlot {
  players: 4
  max_length: 100
  cards: standard52
  ranking: aces high
  zones {
    deck         : Deck
    hand[player] : Hand<player>
    trick_pile   : TrickPile
  }
  state { tricks[player] : Integer = 0 }
  phase play {
    shuffle deck
    deal 5 cards from deck to each hand
    legal_moves: [play_to_trick]
    repeat until (all players where hand[player] is empty) {
      round play_to_trick from 0 over all players source hand into trick_pile
            winner highest_card_by trump spades
      move all cards from trick_pile to deck
      tricks[winner] += 1
    }
  }
  winner: highest tricks
}
"""

# What each winner's purpose tells a designer to write: the winner, whether
# the round must name a trump suit, and what the game adds.
_PURPOSE_STEPS: dict[str, tuple[bool, str]] = {
    "highest_of_led_suit": (False, ""),
    "highest_trump_or_led_suit": (True, ""),
    "highest_by_trick_order": (False, "\nfunction is_trump(card : Card) = card.suit is spades\n"),
}

# Each host with no Trick Order: its round's winner text, and whether the
# round already names a trump suit after it.
_REMEDY_HOSTS: dict[str, tuple[str, str, bool]] = {
    "witness": (_WINNER_SLOT, "winner highest_card_by", True),
    "hearts": (
        (_ROOT / "docs/games/hearts.cardlang").read_text(),
        "winner highest_of_led_suit",
        False,
    ),
}


def test_every_winner_has_a_remedy_step() -> None:
    """red under: a fourth winner planted in `BUILTIN_TRICK_WINNER_PURPOSES`."""
    assert set(_PURPOSE_STEPS) == set(TRICK_WINNER_PURPOSES)


@pytest.mark.parametrize("member", sorted(_PURPOSE_STEPS))
@pytest.mark.parametrize("host", sorted(_REMEDY_HOSTS))
def test_following_a_winners_purpose_checks(host: str, member: str) -> None:
    """A designer told the winners, writing the one they need as its purpose
    says, reaches a game that checks: at once, or after the one refusal a
    `trump` clause the winner does not take draws, which names dropping it.

    red under: the refusal of a round `trump` clause beside `is_trump`
    (`_check_trick_order_partition`) no longer saying `drop the clause`.
    """
    source, current, has_trump = _REMEDY_HOSTS[host]
    needs_trump, added = _PURPOSE_STEPS[member]
    assert current in source
    winner = f"winner {member}"
    written = source.replace(
        current, winner + (" trump spades" if needs_trump and not has_trump else ""), 1
    ) + added
    try:
        check_dsl(written, source_name="remedy.cardlang")
        return
    except DiagnosticError as raised:
        told = [t.diagnostic.message for t in raised.told]
    assert len(told) == 1 and "`trump` clause" in told[0] and "drop" in told[0], told
    dropped = written.replace(f"{winner} trump spades", winner, 1)
    assert dropped != written
    check_dsl(dropped, source_name="remedy.cardlang")
