"""How many by-value bindings a value passes through never changes a Hidden
Read verdict.

A second derivation of the Hidden Read check's following of names, beside
tests/test_hidden_reads_let_invariance.py (one `let`): every hoist that
module derives is re-run through a chain of `let`s, each bound to the one
before, and every grid cell whose value reaches its decision as a phase
outcome's payload is re-run with the payload forwarded through further
outcome phases.

Completeness ledger (decisions.md "Closed-domain completeness")
---------------------------------------------------------------
property:        binding-depth invariance: a value reaching a judged position
                 through a chain of `let`s of any length keeps the verdict it
                 has through one; a payload forwarded through k phase
                 outcomes keeps the verdict it has at k = 0, where the
                 language can write the forwarding at all.
domain:          the `let` chains: every variant of the one-`let` hoists, at
                 chain lengths that cross any bound a follower could carry
                 (`_DEPTHS`), built on the parsed cell. One hoist for each
                 statement sequence a hoist stands in is also written as text
                 at every one of those lengths, and the text parses to the
                 built tree. The shortest chain is built like the longest:
                 the hoist itself is proven in text for every variant by the
                 one-`let` module, and each further link is the same text in
                 every cell, so what the parser adds to a chain is the length
                 of the run and the sequence holding it, which are the axes
                 of the written cells. The outcome chains: every grid cell whose
                 judged value is an outcome payload, forwarded through k = 1
                 to 4 phases, each consuming the previous outcome in a
                 `produces:` arm and producing its own, placed before the
                 consumer and, for the `after_each` consumer, after it. The
                 language refuses every such forwarding -- a `produce` may
                 not stand in a `produces:` arm, and a procedure may not
                 produce -- so a chain whose depth-0 cell is accepted must be
                 refused by that rule, and a chain whose depth-0 cell the
                 Hidden Read check refuses must be refused by that check,
                 naming the same zones, at every depth: the check runs before
                 the arm rule, so it is what a designer reads.
registry:        the cells and the hoists: tests/test_hidden_reads_let_invariance.py
                 (`_cell_sources`, `_hoists`); the chain's builder, held to
                 the parser's reading there: `_bound_by_lets`; the written
                 cells: `_sequence`, read off the hoists; the outcome cells:
                 tests/test_hidden_reads.py's `_INDIRECTIONS`.
does not prove:  invariance for a chain mixing binding kinds (a `let` of a
                 payload of a parameter): each kind's chain is run alone.
                 That a chain written as text parses to the built tree at
                 every cell: the written cells show it once for each
                 statement sequence, so a parser that misread a long run
                 only beside some hoisted expression would pass here. Where
                 a refusal of a built chain points: the built `let`s carry
                 no span, and the verdict drops locations.
"""

from __future__ import annotations

import dataclasses
import re

import pytest

import tests.test_hidden_reads as G
from cardlang.ast import nodes as n
from cardlang.diagnostics import DiagnosticError
from cardlang.parse import parse_text
from cardlang.pipeline import check_dsl
from tests.test_hidden_reads_let_invariance import (
    _HOISTS,
    _NAME,
    _bound_by_lets,
    _Hoist,
    _tree_verdict,
    _unspanned,
    _verdict,
    _walk,
)

# Chain lengths: short, and past any small bound a follower might carry.
_DEPTHS = (2, 12, 40)


def _chained(variant: str, depth: int) -> str:
    """`variant`'s one `let` followed by `depth - 1` more, each bound to the
    one before, and the use reading the last."""
    head, sep, tail = variant.partition(f"let {_NAME} = ")
    assert sep, "a hoist variant binds the hoisted name"
    init, _, rest = tail.partition("  ")
    chain = f"let {_NAME}0 = {init}  " + "".join(
        f"let {_NAME}{i} = {_NAME}{i - 1}  " for i in range(1, depth)
    )
    use = re.sub(rf"\b{_NAME}\b", f"{_NAME}{depth - 1}", rest)
    return head + chain + use


def _built(hoist: _Hoist, depth: int) -> n.Game:
    """The chain `_chained` writes, built on the parsed cell."""
    return _bound_by_lets(hoist, tuple(f"{_NAME}{i}" for i in range(depth)))


@pytest.mark.parametrize(
    "hoist,depth",
    [
        pytest.param(hoist, depth, id=f"{hoist.id}@depth{depth}")
        for hoist in _HOISTS
        for depth in _DEPTHS
    ],
)
def test_a_let_chain_keeps_the_verdict(hoist: _Hoist, depth: int) -> None:
    """A value bound through a chain of `let`s is judged as written in place.

    red under: `_HiddenReads.reads_of` returning nothing past a number of
    `let`s between two of `_DEPTHS`; `_HiddenReads._spellings` stopping at
    one."""
    assert _tree_verdict(_built(hoist, depth)) == _verdict(hoist.source)


def _sequence(hoist: _Hoist) -> str:
    """The statement sequence the hoist's `let`s are written into, by the node
    class and field that hold it."""
    (held,) = {
        f"{type(node).__name__}.{f.name}"
        for node in _walk(hoist.game)
        if dataclasses.is_dataclass(node)
        for f in dataclasses.fields(node)
        if isinstance(value := getattr(node, f.name), tuple)
        and any(item is hoist.stmt for item in value)
    }
    return held


def _written_cells() -> list[object]:
    """The first hoist into each statement sequence, at every chain length."""
    first: dict[str, _Hoist] = {}
    for hoist in _HOISTS:
        first.setdefault(_sequence(hoist), hoist)
    return [
        pytest.param(hoist, depth, id=f"{sequence}@depth{depth}")
        for sequence, hoist in first.items()
        for depth in _DEPTHS
    ]


@pytest.mark.parametrize("hoist,depth", _written_cells())
def test_a_written_chain_is_the_built_one(hoist: _Hoist, depth: int) -> None:
    """The parser reads a run of `let`s as that many `let`s: the chain written
    as text parses to the tree built for it, spans aside, and draws the same
    verdict.

    red under: `_built` one `let` short; the parser dropping the statements
    of a long sequence past a bound."""
    text = _chained(hoist.variant, depth)
    built = _built(hoist, depth)
    same = _unspanned(parse_text(text, "cell.cardlang")) == _unspanned(built)
    assert same, "the written chain does not parse to the built one"
    assert _verdict(text) == _tree_verdict(built) == _verdict(hoist.source)


_OUTCOME = re.compile(
    r"phase (?P<phase>\w+) -> outcome \{ (?P<tag>\w+)\((?P<type>\w+)\) \}"
)


def _forwarded(source: str, depth: int) -> str:
    """The cell with its payload forwarded through `depth` more outcome
    phases, declared immediately before the phase whose `produces:` arm
    consumes it (or after it, for a consumer in an `after_each`)."""
    m = _OUTCOME.search(source)
    assert m is not None
    phase, tag, type_ = m.group("phase"), m.group("tag"), m.group("type")
    forwards = ""
    for i in range(1, depth + 1):
        prev_phase, prev_tag = (phase, tag) if i == 1 else (f"fwd{i - 1}", f"t{i - 1}")
        forwards += (
            f"phase fwd{i} -> outcome {{ t{i}({type_}) }} "
            f"{{ {prev_phase} produces: {prev_tag}(v) {{ produce t{i}(v) }} }} "
        )
    last_phase, last_tag = f"fwd{depth}", f"t{depth}"
    consumer = f"{phase} produces: {tag}("
    assert consumer in source
    forwarded = source.replace(consumer, f"{last_phase} produces: {last_tag}(")
    if "after_each" in forwarded.split(consumer.split(" ")[0])[0]:
        at = forwarded.index(m.group(0))
        return forwarded[:at] + forwards + forwarded[at:]
    at = forwarded.index(f"{last_phase} produces:")
    enclosing = forwarded.rindex("phase ", 0, at)
    return forwarded[:enclosing] + forwards + forwarded[enclosing:]


def _outcome_cells() -> list[object]:
    out: list[object] = []
    for cell_id, (body, defs, zone, teams, _) in G._INDIRECTIONS.items():
        if "-> outcome" not in body:
            continue
        source = G._game(body, defs, zone=zone, teams=teams)
        for depth in range(1, 5):
            variant_id = f"{cell_id}@forward{depth}"
            out.append(
                pytest.param(
                    source, _forwarded(source, depth), id=variant_id
                )
            )
    return out


_ARM_RULE = "'produce' may not appear in a produces: arm"


@pytest.mark.parametrize("source,variant", _outcome_cells())
def test_a_forwarded_payload_keeps_the_verdict(source: str, variant: str) -> None:
    """A payload forwarded through k outcome phases: refused by the Hidden
    Read check naming the depth-0 zones where depth 0 is refused, and by the
    language's forwarding rule where depth 0 is accepted."""
    accepted, zones, _ = _verdict(source)
    if accepted:
        with pytest.raises(DiagnosticError) as exc:
            check_dsl(variant, "forward.cardlang")
        text = "\n".join([str(exc.value), *getattr(exc.value, "__notes__", [])])
        assert _ARM_RULE in text, text
        return
    forwarded, forwarded_zones, _ = _verdict(variant)
    assert (forwarded, forwarded_zones) == (False, zones)


def test_the_outcome_chains_reach_every_outcome_cell() -> None:
    """Every outcome cell is forwarded, the `after_each` consumer among them.

    red under: return no cell from `_outcome_cells`."""
    ids = " ".join(p.id for p in _outcome_cells())  # type: ignore[attr-defined]
    for cell_id, (body, _, _, _, _) in G._INDIRECTIONS.items():
        if "-> outcome" in body:
            assert f"{cell_id}@forward4" in ids
    assert "after-each" in ids
