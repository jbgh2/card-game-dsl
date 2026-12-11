"""A name a round slot does not take is refused naming what the slot does take.

property:        a trick round whose `winner` or `early` names a word the
                 language does not have is refused at the round, with the
                 slot's code, and the refusal names exactly the members the
                 slot takes, each with a parenthetical saying what it is for;
                 the Near Misses of a slip stay offered beside the list.
                 Every word a purpose backticks is a name its owner knows,
                 and a winner written with the forms its purpose gives,
                 where they go, reaches a game that checks. A climbing
                 round's `combinations` or `follows` naming a word the
                 language does not have is refused at the round, with the
                 slot's code, and a `follows` beside a registered engine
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
                 Each trick slot is crossed with its author as well: the
                 round written in a move type a family library defines
                 (the library host of tests/test_library_round_slot_primitives.py)
                 is told the same list, at the library's span. That list
                 speaks to a game's author, and what a library's author
                 should be told instead is issue #1166; the cell holds the
                 list as delivered. The purposes' words cross with their
                 owners: a backticked bare name, a backticked form, and
                 each winner's forms written into the issue's witness and
                 into Hearts, the hosts with no Trick Order.
registry:        slots: `cardlang.resolve._ROUND_QUERY_REGISTRIES`; Trick
                 Order presence: `cardlang.kernel_contracts.has_trick_order`;
                 the names a purpose may backtick: the Kernel Definition
                 Contracts (`cardlang.kernel_contracts.KERNEL_CONTRACT_NAMES`),
                 the round slots' members, and the keywords of the compiled
                 grammar's `round_stmt` (`cardlang.parse._parser`);
                 climb engines: `cardlang.builtins.functions.PRIMITIVE_CLIMB_ENGINES`;
                 hosts: `docs/games/*.cardlang`, one table keyed by slot and
                 pinned to the slot axis.
held by:         Unrepresentable for a member's purpose: a trick slot's
                 names derive from its table of purposes
                 (`cardlang.builtins.functions.TRICK_WINNER_PURPOSES`,
                 `cardlang.builtins.functions.PRIMITIVE_EARLY_PREDICATE_PURPOSES`),
                 so no member exists without one, and the tables are
                 read-only mappings (`Mapping` to the type checker, a
                 `MappingProxyType` at runtime), so no code after import
                 adds a purpose the name sets lack, or drops one they hold,
                 in place; rebinding the module attribute is not covered. A single
                 owner for the Trick Order remedy: the purpose and the
                 refusals read one wording
                 (`cardlang.kernel_contracts.ANSWER_IS_TRUMP`). Derived and
                 Pinned for the list: the refusal builds it from those
                 tables, and each cell parses the names it lists and
                 compares them with the registry the resolver checks the
                 slot against, so a list written by hand, a list built from
                 another slot's table, or a member reaching the registry by
                 another route, reddens its cell. Pinned for the purposes'
                 words, by the name pin and by executing every form.
red under:       each born-green pin carries its witness in its own
                 docstring; every witness there was planted in the code and
                 replayed on the final tree of PR #1164 (2026-12-11). The
                 read-only tables: an item assigned into
                 `TRICK_WINNER_PURPOSES` is refused by strict mypy and
                 raises `TypeError` at runtime.
does not prove:  that a purpose is true of its member's runtime behaviour;
                 the purposes are prose, read by review against the
                 winners' bodies (tests/test_trump_slot_class.py executes
                 those). Nor the prose outside a purpose's backticks. Nor
                 where a form goes: `_written` puts a round clause after the
                 winner and a function after the game's closing brace,
                 which the Trick Order purpose says in words the grid does
                 not read. Nor every value a placeholder stands for: each is
                 written once (`_PLACEHOLDERS`), and of two forms defining
                 one function only the first is written. Nor a remedy in a
                 game that has a Trick Order, nor in a library (issue #1166).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from cardlang import kernel_contracts as K
from cardlang import pipeline
from cardlang.ast import nodes as n
from cardlang.builtins.functions import (
    PRIMITIVE_CLIMB_ENGINES,
    PRIMITIVE_EARLY_PREDICATE_PURPOSES,
    TRICK_WINNER_PURPOSES,
)
from cardlang.diagnostic_codes import Code
from cardlang.diagnostics import Diagnostic, DiagnosticError
from cardlang.parse import _parser, parse_text
from cardlang.pipeline import check_dsl
from cardlang.resolve import _ROUND_QUERY_REGISTRIES
from tests.test_library_round_slot_primitives import _LIBRARY_FILE, _TRICK, _patch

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

# What each host's slot holds in its corpus file. Belote's round has no
# `early`, so its early host writes one onto the round it has.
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
_PURPOSES: dict[_Key, Mapping[str, str]] = {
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


def _listed(message: str) -> list[str]:
    """The names a slot refusal lists, read off its sentence: each item is a
    backticked name and a parenthetical, the parenthetical closing at the
    first `)` outside a backticked span."""
    rest = message.split(" names ", 1)[1]
    names: list[str] = []
    while True:
        item = re.match(r"`([^`]+)` \(", rest)
        assert item is not None, rest
        names.append(item.group(1))
        i, depth, quoted = item.end(), 1, False
        while depth:
            c = rest[i]
            quoted = quoted != (c == "`")
            if not quoted:
                depth += {"(": 1, ")": -1}.get(c, 0)
            i += 1
        rest = rest[i:]
        if not rest:
            return names
        sep = re.match(r", | or ", rest)
        assert sep is not None, rest
        rest = rest[sep.end():]


def _told(message: str, key: _Key, member: str) -> bool:
    """Whether `message` names `member` with its purpose."""
    purpose = _PURPOSES[key].get(member)
    return purpose is not None and f"`{member}` ({purpose})" in message


def _lists_the_slot(message: str, key: _Key) -> None:
    """The refusal lists exactly the names the resolver checks the slot
    against, each with its purpose."""
    assert sorted(_listed(message)) == sorted(_ROUND_QUERY_REGISTRIES[key]), message
    for member in _ROUND_QUERY_REGISTRIES[key]:
        assert _told(message, key, member), (member, message)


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
    """red under (the trick cells): the winners listed by hand in the refusal,
    then a winner added with its purpose to `BUILTIN_TRICK_WINNER_PURPOSES`;
    a name joined to `TRICK_WINNER_NAMES` outside the tables; or the winner
    refusal's list built from the winners' and the early predicates'
    purposes together.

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
        _lists_the_slot(first.message, key)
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
    _lists_the_slot(first.message, _WINNER)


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
# The library author: the list, told at the library's span.
# --------------------------------------------------------------------------

_LIBRARY_FILLS: dict[_Key, dict[str, str | None]] = {
    (n.TrickRound, "winner_fn"): {"winner_fn": _FAR, "early_termination": None},
    (n.TrickRound, "early_termination"): {
        "winner_fn": "highest_of_led_suit",
        "early_termination": _FAR,
    },
}


@pytest.mark.parametrize("key", [pytest.param(k, id=k[1]) for k in _PURPOSES])
def test_a_library_round_is_told_the_list_at_the_librarys_span(
    key: _Key, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The author axis, from the sibling's library host
    (tests/test_library_round_slot_primitives.py): the same round written in
    a move type a family library defines.

    red under: the winner and early refusals told with no span.
    """
    assert set(_LIBRARY_FILLS) == set(_PURPOSES)
    _patch(monkeypatch, _TRICK.library_text(_TRICK.round(_LIBRARY_FILLS[key])))
    pipeline._check.cache_clear()
    refusals = _refusals(_TRICK.game_text(uses=True, game_local_round=None), _FAR)
    assert refusals, f"no refusal names '{_FAR}'"
    first = refusals[0]
    assert first.code is Code.UNKNOWN_TRICK_ROUND_FUNCTION
    assert first.span is not None and first.span.source_name == _LIBRARY_FILE
    _lists_the_slot(first.message, key)


# --------------------------------------------------------------------------
# Every word a purpose backticks is one its owner knows, and every form it
# gives a designer to type is accepted.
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



#: The keywords of the round statement's own production, read from the
#: compiled grammar.
_ROUND_KEYWORDS: frozenset[str] = frozenset(
    match.group(1)
    for rule in _parser().rules
    if rule.origin.name == "round_stmt"
    for symbol in rule.expansion
    for terminal in _parser().terminals
    if terminal.name == symbol.name and symbol.name.endswith("_KW")
    if (match := re.match(r"([a-z_]+)\(\?!", terminal.pattern.value))
)

#: The names a purpose may backtick, each from its owner.
_KNOWN_NAMES: frozenset[str] = (
    K.KERNEL_CONTRACT_NAMES
    | frozenset().union(*_ROUND_QUERY_REGISTRIES.values())
    | _ROUND_KEYWORDS
)

#: The placeholders a typed form may carry, and what stands for each when the
#: form is written out.
_PLACEHOLDERS: dict[str, str] = {"…": "false", "<suit>": "spades"}

_SPAN = re.compile(r"`([^`]+)`")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _forms(purpose: str) -> list[str]:
    """The forms `purpose` gives a designer to type -- every backticked span
    that is not a bare name -- with each placeholder written out."""
    out: list[str] = []
    for span in _SPAN.findall(purpose):
        if _IDENTIFIER.fullmatch(span):
            continue
        for placeholder, written in _PLACEHOLDERS.items():
            span = span.replace(placeholder, written)
        if span not in out:
            out.append(span)
    return out


def _winner_round(member: str) -> str:
    """The witness, its round naming `member` and no clause of its own."""
    old = "winner highest_card_by trump spades"
    assert old in _WINNER_SLOT
    return _WINNER_SLOT.replace(old, f"winner {member}", 1)


def _written(source: str, winner: str, forms: list[str]) -> str:
    """`source` with each form written where it goes: a round clause after
    `winner` unless the round already holds that clause, a function after the
    game's closing brace. Two forms defining one function are alternatives,
    and the first is written."""
    defined: set[str] = set()
    for form in forms:
        first = form.split()[0]
        if first == "function":
            name = form.split("(")[0].split()[-1]
            if name not in defined:
                defined.add(name)
                source += f"\n{form}\n"
        elif first in _ROUND_KEYWORDS:
            if f"{winner} {first} " not in source:
                source = source.replace(winner, f"{winner} {form}", 1)
        else:
            raise AssertionError(f"`{form}` is neither a round clause nor a function")
    return source


_TABLES = [
    pytest.param(member, purpose, id=f"{key[1]}-{member}")
    for key, table in _PURPOSES.items()
    for member, purpose in table.items()
]


@pytest.mark.parametrize(("member", "purpose"), _TABLES)
def test_every_word_a_purpose_backticks_is_a_name_its_owner_knows(
    member: str, purpose: str
) -> None:
    """A backticked bare name is a Kernel Definition Contract, a member of a
    round slot or a keyword of the round's own production; a backticked form
    opens with a keyword of the round's production or with `function`, and
    carries no placeholder `_PLACEHOLDERS` does not fill.

    red under: a misspelled name in a purpose (`card_strenght`, or
    `is_trumps` bare or as the name a `function` form defines), or a
    misspelled keyword (`trumps <suit>`).
    """
    for span in _SPAN.findall(purpose):
        if _IDENTIFIER.fullmatch(span):
            assert span in _KNOWN_NAMES, (member, span)
            continue
        first = span.split()[0]
        assert first == "function" or first in _ROUND_KEYWORDS, (member, span)
        if first == "function":
            defined = re.match(r"function (\w+)\(", span)
            assert defined is not None and defined.group(1) in K.KERNEL_CONTRACT_NAMES, (member, span)
        written = span
        for placeholder, value in _PLACEHOLDERS.items():
            written = written.replace(placeholder, value)
        assert not re.search(r"<[^>]*>|…", written), (member, span)


@pytest.mark.parametrize(
    ("member", "purpose"), [pytest.param(m, p, id=m) for m, p in TRICK_WINNER_PURPOSES.items()]
)
def test_every_form_a_winners_purpose_gives_is_accepted(member: str, purpose: str) -> None:
    """Each form typed as the purpose gives it, where it goes, beside the
    round naming its winner, checks clean.

    red under: the Trick Order winner's purpose giving `function is_trump`
    with no parameter list.
    """
    winner = f"winner {member}"
    for form in _forms(purpose):
        check_dsl(_written(_winner_round(member), winner, [form]), source_name="form.cardlang")


# --------------------------------------------------------------------------
# Each winner, written as its purpose's forms say, reaches a file that checks.
# --------------------------------------------------------------------------

# Each host with no Trick Order, and its round's winner text up to the
# winner's own name.
_REMEDY_HOSTS: dict[str, tuple[str, str]] = {
    "witness": (_WINNER_SLOT, "winner highest_card_by"),
    "hearts": ((_ROOT / "docs/games/hearts.cardlang").read_text(), "winner highest_of_led_suit"),
}


@pytest.mark.parametrize("member", [pytest.param(m, id=m) for m in TRICK_WINNER_PURPOSES])
@pytest.mark.parametrize("host", sorted(_REMEDY_HOSTS))
def test_a_winner_written_as_its_purpose_says_checks(host: str, member: str) -> None:
    """The host's winner replaced by `member`, and the forms its purpose gives
    written where they go, checks: at once, or after the one refusal a
    `trump` clause the host already held draws, which names dropping it.

    red under: `drop the clause` cut from the refusal of a round `trump`
    clause beside `is_trump` (`_check_trick_order_partition`; the witness
    host's Trick Order cell); `drop it, or` cut from the refusal of a `trump`
    clause on a winner that reads none (`_validate_refs`, `HAS_NO_EFFECT`;
    the witness host's `highest_of_led_suit` cell); or `trump <suit>`
    misspelled in the trump winner's purpose (both hosts' trump cells).
    """
    source, current = _REMEDY_HOSTS[host]
    assert current in source
    winner = f"winner {member}"
    written = _written(
        source.replace(current, winner, 1), winner, _forms(TRICK_WINNER_PURPOSES[member])
    )
    try:
        check_dsl(written, source_name="remedy.cardlang")
        return
    except DiagnosticError as raised:
        told = [t.diagnostic.message for t in raised.told]
    assert len(told) == 1 and "`trump` clause" in told[0] and "drop" in told[0], told
    dropped = written.replace(f"{winner} trump spades", winner, 1)
    assert dropped != written
    check_dsl(dropped, source_name="remedy.cardlang")
