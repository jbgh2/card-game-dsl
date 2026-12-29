"""Hoisting a subexpression into a `let` never changes a Hidden Read verdict.

A second derivation of the Hidden Read check's verdicts, independent of the
grid's expected columns: every cell of tests/test_hidden_reads.py whose
judged expression sits in a statement is re-run with one of its
subexpressions bound by a `let` immediately before that statement, in the
same scope, and the verdict must not move.

Completeness ledger (decisions.md "Closed-domain completeness")
---------------------------------------------------------------
property:        let-abstraction invariance: replacing a subexpression of a
                 judged position with a name bound to it by a `let` in the
                 same acting-seat scope, immediately before the use, leaves
                 the verdict unchanged -- accepted stays accepted, and a
                 refusal names the same zones.
domain:          every cell of the Hidden Read grids (the verdict, relation,
                 route, indirection and misuse-probe cells) whose judged
                 expression is part of a statement that sits in a statement
                 sequence: a chosen movement's amount, source, `where` and
                 destination, and a `choose` in an assignment. Each such
                 statement yields one variant per hoistable subexpression --
                 the whole amount, source and destination, every zone
                 reference inside the four, and every zone reference's index
                 -- mechanically, from the parsed cell and its spans. A
                 subexpression naming a binder the statement introduces
                 (`card`, `cards`) is not hoistable: the `let` would read it
                 outside its scope. Each variant is judged twice, written as
                 text and built on the parsed cell (`_bound_by_lets`), and
                 the two trees are equal but for their spans: the depth
                 chains (tests/test_hidden_reads_depth_invariance.py) are
                 built by the same builder, and this is what holds it to the
                 language's own reading of a hoist. A value bound under
                 another acting seat is the designed exception to invariance
                 and never arises here: the `let` is bound in the use's own
                 scope.
registry:        the cells: tests/test_hidden_reads.py's grids; the
                 positions judged: `cardlang.resolve.HIDDEN_READ_POSITIONS`.
does not prove:  invariance at a position no statement holds -- a move type's
                 `when:`, a rule's clauses, a phase qualifier, a transition
                 trigger -- where no `let` can be written before the use; nor
                 for a route cell that needs a library, which runs under a
                 monkeypatch this module does not repeat.
"""

from __future__ import annotations

import dataclasses
import re
import typing
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import pairwise
from typing import cast

import pytest

import tests.test_hidden_reads as G
from cardlang.ast import nodes as n
from cardlang.diagnostics import DiagnosticError, Span
from cardlang.parse import parse_text
from cardlang.pipeline import _check, check_dsl

_NAME = "hoisted_value"


def _cell_sources() -> Iterator[tuple[str, str]]:
    """(cell id, game source) for every unmarked grid cell."""
    for param in G._VERDICT_CELLS:
        if param.marks:  # type: ignore[attr-defined]
            continue
        label, need, zone_type, relation, _ = param.values  # type: ignore[attr-defined]
        _, _, build = G._POSITIONS[label]
        body, defs = build(need, G._zone_ref(zone_type, relation))
        decl, teams = G._zone_decl(zone_type)
        yield param.id, G._game(body, defs, zone=decl, teams=teams)  # type: ignore[attr-defined]
    for cells in (G._destination_cells(), G._relation_cells(), G._indirection_cells()):
        for param in cells:
            if param.marks:  # type: ignore[attr-defined]
                continue
            body, defs, zone, teams, _ = param.values  # type: ignore[attr-defined]
            yield param.id, G._game(body, defs, zone=zone, teams=teams)  # type: ignore[attr-defined]
    for param in G._route_cells():
        body, defs, primitives, library, _ = param.values  # type: ignore[attr-defined]
        if not library:
            yield param.id, G._game(body, defs, primitives=primitives)  # type: ignore[attr-defined]
    for param in G._probe_cells():
        body, defs, zone, _, _ = param.values  # type: ignore[attr-defined]
        yield param.id, G._game(body, defs, zone=zone)  # type: ignore[attr-defined]


def _in_sequences(node: object) -> Iterator[n.Stmt]:
    """Every statement that sits in a statement sequence, where a `let` may
    be written before it."""
    if not dataclasses.is_dataclass(node) or isinstance(node, type):
        return
    for f in dataclasses.fields(node):
        value = getattr(node, f.name)
        items = value if isinstance(value, tuple) else (value,)
        stmt_tuple = isinstance(value, tuple) and any(
            isinstance(v, typing_stmts()) for v in value
        )
        for item in items:
            if stmt_tuple and isinstance(item, typing_stmts()):
                yield cast(n.Stmt, item)
            yield from _in_sequences(item)


def typing_stmts() -> tuple[type, ...]:
    return typing.get_args(n.Stmt)


def _zone_refs(expr: object, zones: set[str]) -> Iterator[n.Expr]:
    """Every zone reference inside `expr`, and every such reference's index."""
    if isinstance(expr, n.Subscript) and isinstance(expr.obj, n.NameRef) and expr.obj.name in zones:
        yield expr
        yield expr.index
        yield from _zone_refs(expr.index, zones)
        return
    if isinstance(expr, n.NameRef) and expr.name in zones:
        yield expr
        return
    if dataclasses.is_dataclass(expr) and not isinstance(expr, type):
        for f in dataclasses.fields(expr):
            value = getattr(expr, f.name)
            for item in value if isinstance(value, tuple) else (value,):
                yield from _zone_refs(item, zones)


def _names(expr: object) -> set[str]:
    out: set[str] = set()
    if isinstance(expr, n.NameRef):
        out.add(expr.name)
    if dataclasses.is_dataclass(expr) and not isinstance(expr, type):
        for f in dataclasses.fields(expr):
            value = getattr(expr, f.name)
            for item in value if isinstance(value, tuple) else (value,):
                out |= _names(item)
    return out


def _hoistable(stmt: n.Stmt, zones: set[str]) -> Iterator[n.Expr]:
    positions: list[object] = []
    whole: list[object] = []
    if isinstance(stmt, n.Transfer) and stmt.selection_mode == "chosen":
        # A `to each` destination is a bare family name by its own guard.
        dest = () if stmt.dest_each else (stmt.dest,)
        whole = [p for p in (stmt.amount, stmt.source, *dest) if not isinstance(p, str)]
        positions = whole + [stmt.where]
    elif isinstance(stmt, n.AssignStmt) and any(
        isinstance(x, n.Choose) for x in _walk(stmt.value)
    ):
        positions = [stmt.value]
    seen: set[tuple[int, int]] = set()
    for expr in [*whole, *(r for p in positions for r in _zone_refs(p, zones))]:
        assert isinstance(expr, (n.NameRef, n.Subscript, n.IntLit, n.Call, n.BinOp,
                                 n.CardQuery, n.IfExpr, n.Member, n.Comprehension,
                                 n.IsCheck, n.Not, n.Quantifier, n.PlayerQuery,
                                 n.DomainQuery, n.SubsetQuery, n.Choose, n.ListLit,
                                 n.StrLit, n.CardLiteral, n.AllPlayers))
        span = expr.span
        if span is None or (span.start, span.end) in seen:
            continue
        if _names(expr) & {"card", "cards", "piece", "pieces"}:
            continue
        seen.add((span.start, span.end))
        yield expr


def _walk(node: object) -> Iterator[object]:
    yield node
    if dataclasses.is_dataclass(node) and not isinstance(node, type):
        for f in dataclasses.fields(node):
            value = getattr(node, f.name)
            for item in value if isinstance(value, tuple) else (value,):
                yield from _walk(item)


@dataclass(frozen=True, eq=False)
class _Hoist:
    """One hoist: the cell it is taken from, its one-`let` variant as text,
    and where in the parsed cell the hoisted expression stands."""

    id: str
    source: str
    variant: str
    game: n.Game
    stmt: n.Stmt
    expr: n.Expr


def _hoists() -> list[_Hoist]:
    out: list[_Hoist] = []
    for cell_id, source in _cell_sources():
        game = parse_text(source, "cell.cardlang")
        zones = {z.name for z in game.zones}
        for stmt in _in_sequences(game):
            if stmt.span is None:
                continue
            for expr in _hoistable(stmt, zones):
                assert expr.span is not None
                start, end = expr.span.start, expr.span.end
                at = stmt.span.start
                text = source[start:end]
                variant = (
                    source[:at] + f"let {_NAME} = {text}  " + source[at:start]
                    + _NAME + source[end:]
                )
                out.append(_Hoist(f"{cell_id}@{text}", source, variant, game, stmt, expr))
    return out


# --- the same hoist, built on the parsed tree --------------------------------


class _Splice:
    """Rewrites a tree by node identity: `lets` go in immediately before
    `stmt` in its sequence, and `use` stands where `expr` stood."""

    def __init__(
        self, stmt: n.Stmt, lets: tuple[n.LetStmt, ...], expr: n.Expr, use: n.Expr
    ) -> None:
        self.stmt, self.lets, self.expr, self.use = stmt, lets, expr, use
        self.bound = self.used = 0

    def rewrite(self, node: object) -> object:
        if node is self.expr:
            self.used += 1
            return self.use
        if isinstance(node, tuple):
            items: list[object] = []
            for item in node:
                if item is self.stmt:
                    self.bound += 1
                    items.extend(self.lets)
                items.append(self.rewrite(item))
            same = len(items) == len(node) and all(a is b for a, b in zip(items, node))
            return node if same else tuple(items)
        if not dataclasses.is_dataclass(node) or isinstance(node, (type, Span)):
            return node
        changes: dict[str, object] = {}
        for f in dataclasses.fields(node):
            value = getattr(node, f.name)
            rewritten = self.rewrite(value)
            if rewritten is not value:
                changes[f.name] = rewritten
        return dataclasses.replace(node, **changes) if changes else node


def _bound_by_lets(hoist: _Hoist, names: tuple[str, ...]) -> n.Game:
    """The hoist's cell with the expression bound to `names[0]`, each further
    name bound to the one before, and the last read where the expression
    stood.

    The new nodes carry no span: the resolver and the type checker key what
    they record by span and node class (`n.node_key`), so a name given the
    span of the name it replaces would share that name's record."""
    lets = (
        n.LetStmt(names[0], None, hoist.expr),
        *(n.LetStmt(name, None, n.NameRef(before)) for before, name in pairwise(names)),
    )
    splice = _Splice(hoist.stmt, lets, hoist.expr, n.NameRef(names[-1]))
    game = cast(n.Game, splice.rewrite(hoist.game))
    assert (splice.bound, splice.used) == (1, 1), (hoist.id, splice.bound, splice.used)
    return game


def _unspanned(node: object) -> object:
    """`node` with every span removed: what a tree says, not where."""
    if isinstance(node, Span):
        return None
    if isinstance(node, tuple):
        return tuple(_unspanned(item) for item in node)
    if not dataclasses.is_dataclass(node) or isinstance(node, type):
        return node
    return dataclasses.replace(
        node, **{f.name: _unspanned(getattr(node, f.name)) for f in dataclasses.fields(node)}
    )


_ZONE = re.compile(
    r"reads (?:whether |how many cards |the cards in |the order of the cards in )?"
    r"(?:every )?`(\w+)"
)


_Verdict = tuple[bool, tuple[str, ...], tuple[str, ...]]


def _judged(check: Callable[[], object]) -> _Verdict:
    """Accepted or not, the zones each Hidden Read refusal names, and every
    other refusal's text -- location stripped."""
    try:
        check()
    except DiagnosticError as err:
        lines = [str(err).split(": error: ", 1)[-1]]
        for note in getattr(err, "__notes__", []):
            lines = [line.split(": error: ", 1)[-1] for line in note.splitlines()]
        zones = sorted(m.group(1) for line in lines if (m := _ZONE.search(line)))
        others = sorted(line for line in lines if not _ZONE.search(line))
        return False, tuple(zones), tuple(others)
    return True, (), ()


def _verdict(source: str) -> _Verdict:
    """The verdict on a game text."""
    return _judged(lambda: check_dsl(source, "cell.cardlang"))


def _tree_verdict(game: n.Game) -> _Verdict:
    """The verdict on a parsed game no text stands behind."""
    return _judged(lambda: _check(game, None))


_HOISTS = _hoists()


@pytest.mark.parametrize("hoist", [pytest.param(h, id=h.id) for h in _HOISTS])
def test_hoisting_into_a_let_keeps_the_verdict(hoist: _Hoist) -> None:
    """The variant binds one subexpression by a `let` just before its
    statement; the verdict is the original's. The same hoist built on the
    parsed cell is the tree the variant's text parses to, spans aside, and
    draws the same verdict.

    The trees are compared as well as the verdicts because the verdict is
    invariant under the hoist: a builder that changes nothing, or binds the
    `let` and leaves the expression in place, draws the right verdict too.

    red under: `_Splice.rewrite` putting the `let`s after the statement;
    `_Splice.rewrite` returning `self.expr` where it returns `self.use`."""
    written = _verdict(hoist.variant)
    assert written == _verdict(hoist.source)
    built = _bound_by_lets(hoist, (_NAME,))
    same = _unspanned(built) == _unspanned(parse_text(hoist.variant, "cell.cardlang"))
    assert same, "the built hoist is not the tree the written one parses to"
    assert _tree_verdict(built) == written


def test_the_hoists_reach_every_statement_position() -> None:
    """The variants hoist from every statement position the Hidden Read check
    judges, so a green here is not a green over a narrower set.

    red under: return no subexpression for a `Transfer` from `_hoistable`."""
    variants = [h.variant for h in _HOISTS]
    hoisted = " ".join(variants)
    for spelling in ("to hoisted_value", "from hoisted_value", "chosen (hoisted_value)"):
        assert spelling in hoisted, spelling
    assert any(
        "choose integer" in v and f"let {_NAME} = " in v.split("choose integer")[0]
        for v in variants
    )
