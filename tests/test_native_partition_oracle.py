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
- domain:    `KINDS`, the members of the walker's `Kind`, crossed with
             `MODES`, the walk of every line and the walk of sampled lines;
             then each thing a caller of `sample` may say of a pairing
             (`may_end_alone`, `paid`, `recall`, `movers`, `read`, a deal
             that `follows` another, a deal opened by its own state, a deal
             whose `later` outcomes are read off our state, a deal with an
             `opening`), each
             on a pair built so that saying it changes the verdict.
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
from tests.native_partition_oracle import KINDS, Deal, Kind, sample, walk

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

    def clone(self) -> _State:
        return _State(self.game, self.node)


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


MODES = ("every line", "sampled lines")


def _run(
    ours: Node, native: Node, to_native: dict[str, int] = MAP, mode: str = MODES[0]
) -> npo.Walk:
    if mode == MODES[0]:
        return walk(_Game("ours", ours), _Native("native", native), to_native, DEALS)
    return sample(_Game("ours", ours), _Native("native", native), to_native, DEALS, 8)


def _bend(kind: Kind, mode: str = MODES[0]) -> npo.Walk:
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
    return _run(ours, native, to_native, mode)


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


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("kind", KINDS)
def test_one_bend_is_named_as_itself_and_as_nothing_else(kind: Kind, mode: str) -> None:
    result = _bend(kind, mode)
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


def _sampled(ours: Node, native: Node, deals: Any = DEALS, **said: Any) -> npo.Walk:
    return sample(_Game("ours", ours), _Native("native", native), MAP, deals, 8, **said)


def test_sampled_lines_of_the_unbent_pair_agree_and_are_counted() -> None:
    result = _sampled(*_pair(), forks=1)
    assert result.disagreements == []
    assert len(result.lines) == len(DEALS) * 8 * 2 and set(result.lines) == {1}
    assert (result.decisions, result.terminals) == (2, 4)


def test_a_sibling_line_leaves_its_line_at_one_decision() -> None:
    """With one line a deal, only a sibling reaches the action its line did
    not take."""
    alone = sample(_Game("ours", _pair()[0]), _Native("native", _pair()[1]), MAP, DEALS, 1)
    forked = sample(
        _Game("ours", _pair()[0]), _Native("native", _pair()[1]), MAP, DEALS, 1, forks=1
    )
    assert (alone.terminals, forked.terminals) == (2, 4)


@pytest.mark.parametrize("side", ["ours", "native"])
def test_a_side_allowed_to_end_alone_cuts_the_line(side: str) -> None:
    ours, native = _pair()
    (ours if side == "ours" else native)["chance"][0] = _end(3, -3)
    refused = _sampled(ours, native)
    assert {d.kind for d in refused.disagreements} == {f"{side} ended alone"}
    allowed = _sampled(ours, native, may_end_alone=(side,))
    assert allowed.disagreements == []
    (cut,) = allowed.cuts
    assert (cut.deal.label, cut.ended, cut.returns, cut.line) == ("d0", side, (3, -3), ())
    other = "native" if side == "ours" else "ours"
    assert _sampled(ours, native, may_end_alone=(other,)).disagreements


def test_payoffs_agree_as_the_caller_says() -> None:
    ours, native = _pair()
    native["chance"][0]["moves"][0] = _end(5, -5)
    assert {d.kind for d in _sampled(ours, native).disagreements} == {"returns"}
    same_sign = lambda a, b: [x > 0 for x in a] == [y > 0 for y in b]  # noqa: E731
    assert _sampled(ours, native, paid=same_sign).disagreements == []
    native["chance"][0]["moves"][0] = _end(-5, 5)
    assert {d.kind for d in _sampled(ours, native, paid=same_sign).disagreements} == {"returns"}


def _two_turns(tag: str, forgets: bool) -> Node:
    """Seat 0 moves twice in one deal; a forgetful game gives its second
    turn one string whatever it did at its first."""
    def second(first: str) -> Node:
        info = f"{tag}-second" if forgets else f"{tag}-second-after-{first}"
        return {"p": 0, "info": (info, f"{tag}h"), "moves": {0: _end(0, 0), 1: _end(0, 0)}}

    first = {"p": 0, "info": (f"{tag}-first", f"{tag}h"), "moves": {0: second("go"), 1: second("stop")}}
    return {"chance": {0: first, 1: copy.deepcopy(first)}}


def test_recall_refines_a_native_string_that_forgets_the_seats_own_turns() -> None:
    ours, native = _two_turns("c", forgets=False), _two_turns("n", forgets=True)
    one = (DEALS[0],)
    forgetful = _sampled(ours, native, one, forks=2)
    assert {(d.kind, d.seat) for d in forgetful.disagreements} == {("ours finer", 0)}
    assert _sampled(ours, native, one, forks=2, recall=True).disagreements == []
    leaking = _two_turns("c", forgets=False)
    leaking["chance"][0]["moves"][1]["info"] = ("c-second-after-stop", "c-seat-1-saw-stop")
    found = _sampled(leaking, native, one, forks=2, recall=True).disagreements
    assert {(d.kind, d.seat) for d in found} == {("ours finer", 1)}


def test_recall_keeps_what_the_native_game_showed_the_seat_before() -> None:
    """A native string that shows the deal at a seat's first turn and forgets
    it at the second is refined by the first string, not by the action alone."""
    ours, native = _two_turns("c", forgets=False), _two_turns("n", forgets=True)
    for game in (ours, native):
        for deal in (0, 1):
            first = game["chance"][deal]
            first["info"] = (f"{first['info'][0]}-deal-{deal}", first["info"][1])
    for deal in (0, 1):
        for second in ours["chance"][deal]["moves"].values():
            second["info"] = (f"{second['info'][0]}-deal-{deal}", second["info"][1])
    assert _sampled(ours, native, forks=2, recall=True).disagreements == []
    assert {(d.kind, d.seat) for d in _sampled(ours, native, forks=2).disagreements} == {
        ("ours finer", 0)
    }


def test_shared_counts_the_nodes_the_native_game_cannot_tell_apart() -> None:
    result = _run(*_pair())
    assert (result.shared(0), result.shared(1)) == (0, 2)


def test_movers_compares_a_seat_only_where_it_moves() -> None:
    ours, native = _pair()
    ours["chance"][1]["info"] = ("c1", "c-seat-1-sees-the-deal")
    assert {d.seat for d in _sampled(ours, native).disagreements} == {1}
    quiet = _sampled(ours, native, movers=True)
    assert quiet.disagreements == [] and quiet.seen[1] == []
    ours["chance"][1]["info"] = ("c0", "ch")
    assert {(d.kind, d.seat) for d in _sampled(ours, native, movers=True).disagreements} == {
        ("ours coarser", 0)
    }


def test_read_is_applied_to_every_native_string() -> None:
    ours, native = _pair()
    native["chance"][1]["info"] = ("n1", "nh-and-more")
    assert {(d.kind, d.seat) for d in _sampled(ours, native).disagreements} == {("ours coarser", 1)}
    assert _sampled(ours, native, read=lambda shown: shown[:2]).disagreements == []


def test_a_deal_that_follows_another_replays_its_lines() -> None:
    ours, native = _two_turns("c", forgets=False), _two_turns("n", forgets=False)
    first = Deal("d0", 0, (0,))
    follower = Deal("d1", 1, (1,), follows="d0")
    result = sample(_Game("ours", ours), _Native("native", native), MAP, (first, follower), 1)
    lines = sorted(where.split(" ")[1] for _, _, where in result.seen[0] if "-" not in where and where.split(" ")[1] != "root")
    assert len(lines) == 2 and lines[0] == lines[1], result.seen[0]
    with pytest.raises(AssertionError, match="no earlier deal"):
        sample(_Game("ours", ours), _Native("native", native), MAP, (follower,), 1)
    with pytest.raises(AssertionError, match="two deals are labelled"):
        sample(_Game("ours", ours), _Native("native", native), MAP, (first, first), 1)


def test_a_deal_opened_by_its_own_state_is_walked_from_that_state() -> None:
    ours, native = _pair()
    game = _Game("ours", ours)
    at_second = game.new_initial_state()
    at_second.apply_action(1)
    wrong_seed = Deal("d1", 0, (1,), ours=at_second)
    for result in (
        sample(game, _Native("native", native), MAP, (wrong_seed,), 4),
        walk(game, _Native("native", native), MAP, (wrong_seed,)),
    ):
        assert result.disagreements == [] and result.terminals == 2
    unopened = Deal("d1", 0, (1,))
    assert sample(game, _Native("native", native), MAP, (unopened,), 4).disagreements


def _deals_again(tag: str) -> tuple[Node, Node]:
    """A line that deals again at its first action: our state shows the card
    at once, and the native game asks a chance node for it."""
    def second(card: int) -> Node:
        info = (f"{tag}-holds-{card}", f"{tag}h")
        return {"p": 0, "info": info, "moves": {0: _end(card, -card), 1: _end(0, 0)}}

    def first(after: Node) -> Node:
        return {"chance": {0: {"p": 0, "info": (tag, f"{tag}h"), "moves": {0: after, 1: after}}}}

    return first(second(5)), first({"chance": {card: second(card) for card in (4, 5)}})


@pytest.mark.parametrize("mode", MODES)
def test_later_outcomes_are_read_off_our_state(mode: str) -> None:
    ours, native = _deals_again("c")[0], _deals_again("n")[1]

    def run(later: Any) -> npo.Walk:
        deals = (Deal("d0", 0, (0,), later=later),)
        games = (_Game("ours", ours), _Native("native", native), MAP, deals)
        return walk(*games) if mode == MODES[0] else sample(*games, 8)

    def held(state: _State) -> list[int]:
        return [int(state.information_state_string(0).rsplit("-", 1)[1])]

    agreed = run(held)
    assert agreed.disagreements == [] and agreed.terminals == 4
    assert {d.kind for d in run(None).disagreements} == {"native chance past the deal"}
    assert {d.kind for d in run(lambda state: []).disagreements} == {"native chance past the deal"}
    assert "returns" in {d.kind for d in run(lambda state: [4]).disagreements}


def test_an_opening_begins_every_line_of_its_deal() -> None:
    ours, native = _two_turns("c", forgets=False), _two_turns("n", forgets=False)
    result = _sampled(ours, native, (Deal("d0", 0, (0,), opening=("stop",)),))
    assert {where for _, _, where in result.seen[0]} == {"d0 root", "d0 stop"}
    forked = _sampled(ours, native, (Deal("d0", 0, (0,), opening=("stop",)),), forks=2)
    assert {where for _, _, where in forked.seen[0]} == {"d0 root", "d0 stop"}
    with pytest.raises(AssertionError, match="does not offer"):
        _sampled(ours, native, (Deal("d0", 0, (0,), opening=("jump",)),))
    with pytest.raises(AssertionError, match="a walk plays every line"):
        walk(
            _Game("ours", ours), _Native("native", native), MAP,
            (Deal("d0", 0, (0,), opening=("stop",)),),
        )


def test_a_sample_of_no_line_is_refused() -> None:
    with pytest.raises(AssertionError, match="sample nothing"):
        sample(_Game("ours", _pair()[0]), _Native("native", _pair()[1]), MAP, DEALS, 0)
    with pytest.raises(AssertionError, match="compares nothing"):
        sample(_Game("ours", _pair()[0]), _Native("native", _pair()[1]), MAP, (), 1)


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
