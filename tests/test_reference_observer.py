"""Every corpus game is played with the reference observer beside the kernel.

`tests/reference_observer.py` derives what each seat's log must say from
photographs of the world at every decision. Here it judges one uniform-random
line of every corpus game per seed, and is itself judged by faults planted in
the kernel's emission path.

Completeness ledger:
- property:  along the line played, every seat's log accounts for exactly the
             change of the zones and the public state that seat is entitled
             to see between consecutive decisions, and holds its own asks
             and picks and no other seat's.
- domain:    the corpus (`GAMES`) crossed with `SEEDS`; the observation kinds
             (`observe.EVENT_KINDS`); `PLANTS` for the faults.
- registry:  `cardlang.openspiel.registry.GAMES`; `observe.EVENT_KINDS`,
             which `JUDGED` and `NOT_JUDGED` partition
             (`test_every_event_kind_is_classified`).
- held by:   Derived and Pinned.
- does not prove: the order of events inside one step, or a card's path
             between two decisions beyond its two ends; `announce` and
             `reveal`, for the reasons `NOT_JUDGED` gives; an `asked`
             event's phase, construct or destination; any spelling
             (tests/test_observation_spelling.py); a line the uniform policy
             does not play; a shape no corpus game writes (issue #273).
- red under: each member of `PLANTS`, run by `test_a_planted_fault_reddens`,
             each named for the kind it must be reported as.
- measured:  2026-12-29, this module's corpus cells at three seeds:
             207,728 decisions judged, no disagreement.
"""

from __future__ import annotations

import ast
import dataclasses
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from cardlang.ast import nodes as n
from cardlang.openspiel.registry import GAMES
from cardlang.pipeline import check_source
from cardlang.runtime import chooser, execute, observe
from cardlang.runtime.driver import EndedBy
from cardlang.runtime.state import Ctx, RuntimeState
from cardlang.stdlib.zones import ProjectionLevel

from tests import reference_observer as ro
from tests.reference_observer import JUDGED, NOT_JUDGED, judge

GAMES_DIR = Path(__file__).resolve().parent.parent / "docs" / "games"
SEEDS = (0, 1, 2)


@cache
def _game(name: str) -> n.Game:
    return check_source(GAMES_DIR / GAMES[name])


def _cells() -> list[Any]:
    return [
        pytest.param(name, seed, id=f"{name}-{seed}", marks=() if seed == SEEDS[0] else pytest.mark.slow)
        for name in sorted(GAMES)
        for seed in SEEDS
    ]


@pytest.mark.parametrize(("name", "seed"), _cells())
def test_every_seat_is_told_what_the_world_shows_it(name: str, seed: int) -> None:
    judged = judge(_game(name), seed)
    assert judged.decisions, f"{name} seed {seed}: no decision was judged"
    assert not judged.problems, (
        f"{name} seed {seed}: {judged.problems[0]} ({len(judged.problems)} problems over "
        f"{judged.decisions} decisions)"
    )


def test_every_event_kind_is_classified() -> None:
    assert set(JUDGED) | set(NOT_JUDGED) == set(observe.EVENT_KINDS)
    assert not set(JUDGED) & set(NOT_JUDGED)
    assert all(reason.strip() for reason in (JUDGED | NOT_JUDGED).values())


WITNESS = "cardlang_go_fish"


def test_the_witness_line_delivers_every_judged_kind() -> None:
    seen = judge(_game(WITNESS), 0).events
    assert all(seen[kind] for kind in JUDGED), dict(seen)


def test_a_call_cut_by_the_length_bound_recalls_the_picks_recorded() -> None:
    """`chooser.decide` records the picks below `max_length` of a call the
    Chooser answers at once, and discards the rest (its Contract)."""
    judged = judge(_game("cardlang_pinochle"), 1)
    assert judged.ended_by is EndedBy.LENGTH and judged.cut == 1
    assert not judged.problems, judged.problems[0]


Deliver = Callable[[Ctx, int, observe.ObservationEvent], None]


def test_the_last_pick_below_the_length_bound_must_be_recalled() -> None:
    """red under: the pick that brings the count to `max_length` is recorded
    in no log, on the run whose last call the bound cuts."""

    def bend(real: Deliver) -> Deliver:
        def observe_(ctx: Ctx, player: int, event: observe.ObservationEvent) -> None:
            last = ctx.rs.decisions_made in (ctx.rs.max_length - 1, ctx.rs.max_length)
            if not (isinstance(event, observe.ChoseEvent) and last):
                real(ctx, player, event)

        return observe_

    with _delivery(bend):
        judged = judge(_game("cardlang_pinochle"), 1)
    assert {p.kind for p in judged.problems} == {"chose"}, judged.problems[:3]


@contextmanager
def _projection(zone_type: str, level: ProjectionLevel) -> Iterator[None]:
    real = observe.projection_for

    def bent(
        rs: RuntimeState, zone_name: str, key: int | str | None, observer: int
    ) -> ProjectionLevel:
        if rs.zones.zone_type[zone_name] == zone_type:
            return level
        return real(rs, zone_name, key, observer)

    observe.projection_for = bent
    try:
        yield
    finally:
        observe.projection_for = real


@contextmanager
def _every_fifth_movement_dropped() -> Iterator[None]:
    real, calls = observe.movement, [0]

    def bent(ctx: Ctx, src: Any, dst: Any, cards: Any) -> None:
        calls[0] += 1
        if calls[0] % 5:
            real(ctx, src, dst, cards)

    observe.movement = bent
    try:
        yield
    finally:
        observe.movement = real


@contextmanager
def _source_seat_shifted() -> Iterator[None]:
    real = execute.deposit

    def bent(ctx: Ctx, dest: Any, cards: Any, actor: Any, src: Any) -> None:
        if isinstance(src[1], int):
            src = (src[0], (src[1] + 1) % len(ctx.rs.seating.players))
        real(ctx, dest, cards, actor, src)

    execute.deposit = bent
    try:
        yield
    finally:
        execute.deposit = real


@contextmanager
def _state_delta_dropped() -> Iterator[None]:
    real = getattr(chooser, "state_delta")
    setattr(chooser, "state_delta", lambda ctx: None)
    try:
        yield
    finally:
        setattr(chooser, "state_delta", real)


@contextmanager
def _delivery(bent: Callable[[Deliver], Deliver]) -> Iterator[None]:
    real = Ctx.observe
    setattr(Ctx, "observe", bent(real))
    try:
        yield
    finally:
        setattr(Ctx, "observe", real)


def _to_the_next_seat(kind: str) -> Callable[[Deliver], Deliver]:
    def bend(real: Deliver) -> Deliver:
        def observe_(ctx: Ctx, player: int, event: observe.ObservationEvent) -> None:
            if event.spelled()[0] == kind:
                player = (player + 1) % len(ctx.rs.seating.players)
            real(ctx, player, event)

        return observe_

    return bend


def _never(kind: str) -> Callable[[Deliver], Deliver]:
    def bend(real: Deliver) -> Deliver:
        def observe_(ctx: Ctx, player: int, event: observe.ObservationEvent) -> None:
            if event.spelled()[0] != kind:
                real(ctx, player, event)

        return observe_

    return bend


def _one_more_pick_asked(real: Deliver) -> Deliver:
    def observe_(ctx: Ctx, player: int, event: observe.ObservationEvent) -> None:
        if isinstance(event, observe.AskedEvent):
            count = dataclasses.fields(event)[2].name
            event = dataclasses.replace(event, **{count: getattr(event, count) + 1})
        real(ctx, player, event)

    return observe_


def _movements_respelled(**fields: Any) -> Callable[[Deliver], Deliver]:
    def bend(real: Deliver) -> Deliver:
        def observe_(ctx: Ctx, player: int, event: observe.ObservationEvent) -> None:
            if isinstance(event, observe.MovementEvent):
                event = dataclasses.replace(event, **fields)
            real(ctx, player, event)

        return observe_

    return bend


# fault -> (the plant, the kind it is reported as, words of the check that must report it)
PLANTS: dict[str, tuple[Callable[[], Any], str, tuple[str, ...]]] = {
    "a movement names a zone the game does not have": (
        lambda: _delivery(_movements_respelled(source="nowhere")), "move", ("is no zone of this game",)),
    "a movement shows neither side": (
        lambda: _delivery(_movements_respelled(source_view=None, destination_view=None)),
        "move", ("carries nothing",)),
    "a hand is shown to every seat": (
        lambda: _projection("Hand", "identity"), "move", ("the declared level is count_only",)),
    "a hand is hidden from its owner": (
        lambda: _projection("Hand", "count_only"), "move", ("the declared level is identity",)),
    "every fifth movement is told to no seat": (
        _every_fifth_movement_dropped, "move", ("the seat's events count", "leave it unaware of")),
    "a movement names the next seat's zone as its source": (
        _source_seat_shifted, "move", ("the seat's events count", "leave it unaware of")),
    "no State Delta is delivered": (_state_delta_dropped, "was", ("told [], changed",)),
    "a State Delta reaches no seat": (lambda: _delivery(_never("was")), "was", ("told [], changed",)),
    "an ask reaches the next seat": (
        lambda: _delivery(_to_the_next_seat("asked")), "asked", ("while P", "the seat is told []")),
    "an ask is never delivered": (
        lambda: _delivery(_never("asked")), "asked", ("the seat is told []",)),
    "an ask counts one pick too many": (
        lambda: _delivery(_one_more_pick_asked), "asked", ("the Chooser is asked for 1; the seat is told [(",)),
    "a pick is recalled by the next seat": (
        lambda: _delivery(_to_the_next_seat("chose")), "chose", ("picks are []", "the seat recalls []")),
    "a pick is never recalled": (
        lambda: _delivery(_never("chose")), "chose", ("the seat recalls []",)),
}


def test_every_judged_kind_has_a_planted_fault() -> None:
    assert {kind for _, kind, _ in PLANTS.values()} == set(JUDGED)


@pytest.mark.parametrize("fault", PLANTS)
def test_a_planted_fault_reddens(fault: str) -> None:
    plant, kind, words = PLANTS[fault]
    with plant():
        judged = judge(_game(WITNESS), 0)
    assert {p.kind for p in judged.problems} == {kind}, (fault, judged.problems[:3])
    for check in words:
        assert any(check in p.detail for p in judged.problems), (fault, check, judged.problems[:3])


def _imports(source: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.setdefault(alias.name, set()).add("*")
        elif isinstance(node, ast.ImportFrom):
            found.setdefault(node.module or "", set()).update(a.name for a in node.names)
    return found


def _judged_code(imports: dict[str, set[str]]) -> dict[str, set[str]]:
    """The imports that reach the code under judgment."""
    allowed = {"cardlang.runtime.observe": {"logs_of", "render", "render_state_variable"}}
    out: dict[str, set[str]] = {}
    for module, names in imports.items():
        judged = module.startswith(("cardlang.runtime.execute", "cardlang.openspiel")) or (
            module in allowed or module == "cardlang.runtime"
        )
        extra = names - allowed.get(module, set())
        if judged and extra:
            out[module] = extra
    return out


def test_the_reference_imports_nothing_it_judges() -> None:
    source = Path(ro.__file__).read_text()
    assert _judged_code(_imports(source)) == {}
    planted = source + (
        "\nfrom cardlang.runtime.observe import view_of, render\n"
        "from cardlang.runtime import execute\nimport cardlang.openspiel.infostate\n"
    )
    assert _judged_code(_imports(planted)) == {
        "cardlang.runtime.observe": {"view_of"},
        "cardlang.runtime": {"execute"},
        "cardlang.openspiel.infostate": {"*"},
    }
