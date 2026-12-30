"""The hidden-information native walker's own grid.

`tests/native_partition_oracle.py` is judged here on hand-built games small
enough to read: two deals, one decision, two seats. Each cell bends one side
of that pair in one way and requires the walker to name exactly that
disagreement, so a green walk of a real game is known to be able to fail in
every way the walker can report.

Completeness ledger:
- property:  every kind of disagreement the walker reports is produced by a
             pair of games built to disagree that way and no other, and the
             unbent pair reports none.
- domain:    `KINDS`, the members of the walker's `Kind`.
- registry:  `tests/native_partition_oracle.py::Kind`; `CASES` below is keyed
             by it and `test_every_kind_has_a_cell` holds the two equal.
- held by:   Derived and Pinned. The grid's parameters are `KINDS` itself.
- does not prove: that a real pairing's action map or deals are right (each
             pairing's own module plants faults for that); anything about
             information states at terminal nodes, which the walker does not
             read; that two games agreeing over the deals walked agree on a
             deal nobody handed over.
"""

from __future__ import annotations

import ast
import copy
from pathlib import Path
from typing import Any

import pytest

from tests import native_partition_oracle as npo
from tests.native_partition_oracle import KINDS, Deal, Kind, walk

Node = dict[str, Any]


class _State:
    def __init__(self, game: _Game, node: Node) -> None:
        self.game, self.node = game, node

    def is_chance_node(self) -> bool:
        return "chance" in self.node

    def is_terminal(self) -> bool:
        return "returns" in self.node

    def returns(self) -> list[float]:
        return list(self.node["returns"])

    def current_player(self) -> int:
        return int(self.node["p"])

    def legal_actions(self) -> list[int]:
        return sorted(self.node["moves"])

    def action_to_string(self, player: int, action: int) -> str:
        return self.game.names[action]

    def information_state_string(self, seat: int) -> str:
        return str(self.node["info"][seat])

    def apply_action(self, action: int) -> None:
        self.node = self.node["chance" if "chance" in self.node else "moves"][action]


class _Type:
    def __init__(self, short_name: str) -> None:
        self.short_name = short_name


class _Game:
    names = {0: "go", 1: "stop", 2: "extra"}

    def __init__(self, short_name: str, root: Node, seats: int = 2) -> None:
        self.short_name, self.root, self.seats = short_name, root, seats

    def get_type(self) -> _Type:
        return _Type(self.short_name)

    def num_players(self) -> int:
        return self.seats

    def new_initial_state(self) -> _State:
        return _State(self, self.root)


class _Native(_Game):
    pass


def _end(*returns: float) -> Node:
    return {"returns": list(returns)}


def _tree(tag: str) -> Node:
    """Two deals, seat 0 to move knowing the deal, seat 1 not knowing it."""
    return {
        "chance": {
            0: {"p": 0, "info": (f"{tag}0", f"{tag}h"), "moves": {0: _end(1, -1), 1: _end(0, 0)}},
            1: {"p": 0, "info": (f"{tag}1", f"{tag}h"), "moves": {0: _end(-1, 1), 1: _end(0, 0)}},
        }
    }


MAP = {"go": 0, "stop": 1}
DEALS = (Deal("d0", 0, (0,)), Deal("d1", 1, (1,)))


def _pair() -> tuple[Node, Node]:
    return _tree("c"), _tree("n")


def _run(ours: Node, native: Node, to_native: dict[str, int] = MAP) -> npo.Walk:
    return walk(_Game("ours", ours), _Native("native", native), to_native, DEALS)


def _bend(kind: Kind) -> npo.Walk:
    ours, native = _pair()
    first, native_first = ours["chance"][0], native["chance"][0]
    to_native = dict(MAP)
    if kind == "ours ended alone":
        ours["chance"][0] = _end(1, -1)
    elif kind == "native ended alone":
        native["chance"][0] = _end(1, -1)
    elif kind == "returns":
        native_first["moves"][0] = _end(2, -2)
    elif kind == "player to move":
        native_first["p"] = 1
    elif kind == "legal actions":
        native_first["moves"][2] = _end(0, 0)
    elif kind == "action with no native id":
        del to_native["stop"]
    elif kind == "two actions on one native id":
        to_native["stop"] = 0
    elif kind == "our chance node":
        ours["chance"][0] = {"chance": {0: copy.deepcopy(first)}}
    elif kind == "native chance past the deal":
        native["chance"][0] = {"chance": {0: copy.deepcopy(native_first)}}
    elif kind == "ours finer":
        ours["chance"][1]["info"] = ("c1", "c-seat-1-sees-the-deal")
    elif kind == "ours coarser":
        ours["chance"][1]["info"] = ("c0", "ch")
    return _run(ours, native, to_native)


CASES: dict[Kind, int | None] = {
    "ours ended alone": None,
    "native ended alone": None,
    "returns": None,
    "player to move": None,
    "legal actions": None,
    "action with no native id": None,
    "two actions on one native id": None,
    "our chance node": None,
    "native chance past the deal": None,
    "ours finer": 1,
    "ours coarser": 0,
}


def test_every_kind_has_a_cell() -> None:
    assert set(CASES) == set(KINDS)


def test_the_unbent_pair_agrees() -> None:
    result = _run(*_pair())
    assert result.disagreements == []
    assert (result.decisions, result.terminals) == (2, 4)
    assert result.classes(0) == (2, 2) and result.classes(1) == (1, 1)
    npo.assert_agrees(result)


@pytest.mark.parametrize("kind", KINDS)
def test_one_bend_is_named_as_itself_and_as_nothing_else(kind: Kind) -> None:
    result = _bend(kind)
    assert {d.kind for d in result.disagreements} == {kind}, result.disagreements
    assert {d.seat for d in result.disagreements} == {CASES[kind]}
    with pytest.raises(AssertionError, match=kind):
        npo.assert_agrees(result)


def test_a_partition_disagreement_names_two_witness_nodes() -> None:
    (found,) = _bend("ours finer").disagreements
    assert found.where == "d0 root and d1 root"
    assert "'nh'" in found.detail and "c-seat-1-sees-the-deal" in found.detail


def test_nothing_below_a_tree_disagreement_joins_a_partition() -> None:
    result = _bend("player to move")
    assert [where for _, _, where in result.seen[0]] == ["d1 root"]


@pytest.mark.parametrize("native_class, native_name", [(_Native, "ours"), (_Game, "native")])
def test_a_game_is_never_compared_with_itself(native_class: type[_Game], native_name: str) -> None:
    ours, native = _pair()
    with pytest.raises(AssertionError, match="one implementation"):
        walk(_Game("ours", ours), native_class(native_name, native), MAP, DEALS)


def test_a_walk_of_no_deal_is_refused() -> None:
    ours, native = _pair()
    with pytest.raises(AssertionError, match="compares nothing"):
        walk(_Game("ours", ours), _Native("native", native), MAP, ())


def test_seat_counts_must_match() -> None:
    ours, native = _pair()
    with pytest.raises(AssertionError, match="seats"):
        walk(_Game("ours", ours), _Native("native", native, seats=3), MAP, DEALS)


def _imports(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.add(("." * node.level) + (node.module or ""))
    return found


def _judged(imports: set[str]) -> set[str]:
    """The imports that reach our own implementation: the walker reads both
    games through the objects it is handed and nothing else."""
    return {name for name in imports if name.split(".")[0] in {"cardlang", "pyspiel", "tests", ""}}


def test_the_walker_imports_nothing_it_judges() -> None:
    source = Path(npo.__file__).read_text()
    assert _judged(_imports(source)) == set()
    planted = source + "\nfrom cardlang.runtime.observe import view_of\nimport pyspiel\n"
    assert _judged(_imports(planted)) == {"cardlang.runtime.observe", "pyspiel"}
