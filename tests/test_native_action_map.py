"""The Action Map's own grid (`tests/native_action_map.py`).

`Mapped` is judged here on a native game small enough to read, whose every
action needs the map to do something: a pair said in two strings, a pair of
unseen choices asked in the other order, a seat with nothing to do, an
action our game does not offer, an end before native's. Then the string it
gives a seat is judged on the two native games that have both an observation
string and an information-state string.

Completeness ledger:
- property:  a map's every field changes what `Mapped` asks and answers as its
             Contract says, and every map that says two things at once is
             refused; the string `Mapped` builds from observations splits the
             decision nodes of a game exactly as the game's own
             information-state string does.
- domain:    the fields of `ActionMap`, each with a cell in `FIELDS`; the
             refusals of the module's Contract; for the string, every
             decision node of `BOTH_STRINGS`, crossed with every seat.
- registry:  `dataclasses.fields(ActionMap)`, which
             `test_every_field_has_a_cell` holds `FIELDS` to.
- held by:   Derived and Pinned.
- does not prove: that a pairing's own map is right (each pairing plants a
             wrong one); that Gin Rummy's observation string shows a seat all
             its rules show it, since that game has no second string to
             compare with.
- red under: the last observation alone in place of the sequence, run by
             `test_the_last_observation_alone_is_coarser`; what a chance node
             shows recalled with the rest; a seat's own strings left out of
             what it recalls, and told to the other seat; the check that a
             silent action stands alone removed.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

import pytest

pyspiel = pytest.importorskip("pyspiel")

from tests import native_action_map as nam
from tests.native_action_map import SILENT, UNOFFERED, ActionMap, Mapped, MappedState, Said


class _State:
    """Each of two seats puts two of its three cards away unseen, seat 0
    first. Then seat 1 must say `wait`, and seat 0 says `yes`, `no` or
    `maybe`, which ends the game."""

    PAIRS = {0: "ab", 1: "bc", 2: "ac", 10: "xy", 11: "yz", 12: "xz"}
    WORDS = {20: "wait", 30: "yes", 31: "no", 32: "maybe"}
    TURNS = (0, 1, 1, 0)

    def __init__(self, past: tuple[int, ...] = ()) -> None:
        self.past = past

    def clone(self) -> _State:
        return _State(self.past)

    def is_chance_node(self) -> bool:
        return False

    def is_terminal(self) -> bool:
        return len(self.past) == len(self.TURNS)

    def current_player(self) -> int:
        return self.TURNS[len(self.past)]

    def legal_actions(self) -> list[int]:
        return [[0, 1, 2], [10, 11, 12], [20], [30, 31, 32]][len(self.past)]

    def apply_action(self, action: int) -> None:
        assert action in self.legal_actions()
        self.past += (action,)

    def returns(self) -> list[float]:
        return [1.0, -1.0]

    def information_state_string(self, seat: int) -> str:
        return f"seat {seat} after {len(self.past)}"

    observation_string = information_state_string


class _Type:
    short_name = "putting_away"
    provides_information_state_string = True


class _Game:
    def get_type(self) -> _Type:
        return _Type()

    def num_players(self) -> int:
        return 2

    def new_initial_state(self) -> _State:
        return _State()


def _says(state: Any, action: int) -> tuple[Said, ...]:
    if action in _State.PAIRS:
        one, other = tuple(_State.PAIRS[action])
        return ((one, other), (other, one))
    if action == 20:
        return SILENT
    return ((_State.WORDS[action],),) if action != 32 else UNOFFERED


PLAIN = ActionMap(names=(*"abcxyz", "yes", "no"), seats=(0, 1), says=_says)


def _start(action_map: ActionMap = PLAIN) -> MappedState:
    return Mapped(_Game(), action_map).new_initial_state()


def _offers(state: MappedState) -> set[str]:
    return {state.game.map.names[action] for action in state.legal_actions()}


def _say(state: MappedState, *names: str) -> None:
    for name in names:
        state.apply_action(state.game.ids[name])


def _names_cell() -> None:
    with pytest.raises(AssertionError, match="outside the map's vocabulary"):
        _start(replace(PLAIN, names=(*"abxyz", "yes", "no"))).legal_actions()
    with pytest.raises(AssertionError, match="repeats"):
        Mapped(_Game(), replace(PLAIN, names=("a", "a")))


def _seats_cell() -> None:
    state = _start(replace(PLAIN, seats=(1, 0)))
    assert state.current_player() == 1 and state.returns() == [-1.0, 1.0]
    assert "seat 1 after 0" in state.information_state_string(0)
    with pytest.raises(AssertionError, match="does not seat"):
        Mapped(_Game(), replace(PLAIN, seats=(0, 0)))


def _says_cell() -> None:
    state = _start()
    assert _offers(state) == {"a", "b", "c"}
    _say(state, "b")
    assert (state.current_player(), _offers(state)) == (0, {"a", "c"})
    assert state.native.past == ()
    _say(state, "a")
    assert state.native.past == (0,) and state.current_player() == 1
    _say(state, "x", "z")
    assert state.native.past == (0, 12, 20), "the silent action is played unasked"
    assert _offers(state) == {"yes", "no"}, "the action nothing says is not offered"
    _say(state, "no")
    assert state.is_terminal()


def _reorders_cell() -> None:
    state = _start(replace(PLAIN, reorders=lambda native: native.past == ()))
    assert state.current_player() == 1 and _offers(state) == {"x", "y", "z"}
    _say(state, "y", "z")
    assert state.native.past == () and state.current_player() == 0
    _say(state, "c", "a")
    assert state.native.past == (2, 11, 20)
    alone = _start(replace(PLAIN, reorders=lambda native: len(native.past) == 1))
    _say(alone, "a", "b")
    with pytest.raises(AssertionError, match="no second seat"):
        alone.current_player()


def _over_cell() -> None:
    state = _start(replace(PLAIN, over=lambda native: len(native.past) == 2))
    _say(state, "a", "b", "x", "y")
    assert state.is_terminal() and not state.is_chance_node()
    assert state.native.past == (0, 10), "nothing is played past the end"


def _shows_cell() -> None:
    state = _start(replace(PLAIN, shows=lambda native, seat: f"also {seat}"))
    assert "also 1" in state.information_state_string(1)
    assert "also" not in _start().information_state_string(1)


FIELDS: dict[str, Callable[[], None]] = {
    "names": _names_cell,
    "seats": _seats_cell,
    "says": _says_cell,
    "reorders": _reorders_cell,
    "over": _over_cell,
    "shows": _shows_cell,
}


def test_every_field_has_a_cell() -> None:
    assert set(FIELDS) == {field.name for field in fields(ActionMap)}


@pytest.mark.parametrize("field", FIELDS)
def test_a_field_does_what_the_contract_says(field: str) -> None:
    FIELDS[field]()


def _bent(action: int, said: tuple[Said, ...]) -> ActionMap:
    return replace(PLAIN, says=lambda state, a: said if a == action else _says(state, a))


def test_two_actions_of_one_saying_are_refused() -> None:
    with pytest.raises(AssertionError, match="two native actions are said by"):
        _start(_bent(1, (("a", "b"),))).legal_actions()


def test_an_action_that_starts_another_is_refused() -> None:
    with pytest.raises(AssertionError, match="the start of another"):
        _say(_start(_bent(1, (("a",),))), "a")


def test_a_silent_action_beside_another_is_refused() -> None:
    with pytest.raises(AssertionError, match="asks nobody where native offers"):
        _say(_start(_bent(30, SILENT)), "a", "b", "x", "y")


def test_a_string_that_says_nothing_is_refused() -> None:
    with pytest.raises(AssertionError, match="no native action is said by"):
        _say(_start(), "x")


def test_a_seat_recalls_what_it_said_and_no_other_seat_does() -> None:
    one, other = _start(), _start()
    _say(one, "a")
    _say(other, "b")
    assert one.information_state_string(0) != other.information_state_string(0)
    assert one.information_state_string(1) == other.information_state_string(1)
    _say(one, "b")
    _say(other, "a")
    assert one.native.past == other.native.past
    assert one.information_state_string(0) != other.information_state_string(0)
    assert one.information_state_string(1) == other.information_state_string(1)


BOTH_STRINGS = {"kuhn_poker": ("Pass", "Bet"), "leduc_poker": ("Fold", "Call", "Raise")}
# What `native_partition_oracle.Walk.classes` counts for each native game.
INFORMATION_STATES = {"kuhn_poker": 12, "leduc_poker": 936}


def _partitions(
    name: str, read: Callable[[MappedState, int], str]
) -> list[set[tuple[str, str]]]:
    """Per seat, the pairs (`read`, native information state) over every
    decision node of the native game."""
    native = pyspiel.load_game(name)
    plain = ActionMap(
        names=BOTH_STRINGS[name],
        seats=(0, 1),
        says=lambda state, a: ((state.action_to_string(state.current_player(), a),),),
    )
    found: list[set[tuple[str, str]]] = [set(), set()]

    def visit(past: tuple[int, ...]) -> None:
        state = Mapped(native, plain, observes=True).new_initial_state()
        for action in past:
            state.apply_action(action)
        if state.is_terminal():
            return
        if state.is_chance_node():
            following = [action for action, _ in state.native.chance_outcomes()]
        else:
            following = state.legal_actions()
            for seat in range(2):
                found[seat].add((read(state, seat), state.native.information_state_string(seat)))
        for action in following:
            visit((*past, action))

    visit(())
    return found


def _classes(pairs: set[tuple[str, str]]) -> tuple[int, int, int]:
    return len({ours for ours, _ in pairs}), len(pairs), len({theirs for _, theirs in pairs})


@pytest.mark.parametrize("name", BOTH_STRINGS)
def test_a_sequence_of_observations_is_an_information_state(name: str) -> None:
    for pairs in _partitions(name, MappedState.information_state_string):
        ours, both, theirs = _classes(pairs)
        assert ours == both == theirs == INFORMATION_STATES[name]


def test_the_last_observation_alone_is_coarser() -> None:
    """red under: a seat's string made of what it is shown now and no more."""
    def now(state: MappedState, seat: int) -> str:
        return str(state.native.observation_string(seat))

    for pairs in _partitions("leduc_poker", now):
        ours, _, theirs = _classes(pairs)
        assert ours < theirs


def test_the_order_a_hand_was_dealt_in_is_not_recalled() -> None:
    """Gin Rummy's native game shows a seat its hand growing card by card."""
    unsaid = ActionMap(names=(), seats=(0, 1), says=lambda state, a: UNOFFERED)
    shown = []
    for dealt in (range(21), (1, 0, *range(2, 21)), (20, *range(1, 20), 0)):
        state = Mapped(pyspiel.load_game("gin_rummy"), unsaid).new_initial_state()
        for card in dealt:
            state.apply_action(card)
        assert not state.is_chance_node()
        shown.append(state.information_state_string(0))
    assert shown[0] == shown[1] != shown[2]


def test_a_map_imports_nothing_it_judges() -> None:
    source = Path(nam.__file__).read_text()
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.add(("." * node.level) + (node.module or ""))
    assert found and not {name for name in found if name.split(".")[0] in {"cardlang", "tests", ""}}
