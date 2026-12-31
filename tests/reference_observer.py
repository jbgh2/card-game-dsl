"""A reference observer: a second derivation of what each seat is told.

The kernel builds a seat's observation log event by event, at the sites that
move cards and ask decisions. This module derives what that log must say a
second way, from outside those sites. A wrapping Chooser photographs the
world at every decision: where every card is, and the public state. Between
two photographs, each seat's log must account for exactly the change that
seat is entitled to see, through the declared zone projections
(`ZONE_PROJECTIONS`) and an ownership rule written here.

What is held, per seat, per pair of consecutive decisions:

  move   every view an event carries is at the level the declaration grants
         that seat on that side, and no event carries nothing; folding the
         seat's events over the earlier photograph gives the later one, by
         card where the seat sees cards and by count where it sees a count
  was    the slots named are exactly the public State Variable slots whose
         rendering changed, each with the rendering it had
  asked  the decider, and no other seat, is asked once, last, for the number
         of picks the Chooser is asked for
  chose  the decider, and no other seat, recalls each pick the Chooser made,
         in order, up to the game's `max_length` picks in all: a call that
         reaches the bound recalls exactly the picks below it, counted here
         from the picks the Chooser has returned

The judgment is of net change between decisions, not of the order of events
inside one step: a card that passes through two zones between decisions is
checked end to end, and the level check is what catches an identity shown in
transit.

Contract:
- Assumes: `ZONE_PROJECTIONS` is the statement of what each zone type shows
  its owner and every other seat; the game's first `Deck` zone holds every
  card before the first movement, as the driver seeds it; `observe.render`
  and `observe.render_state_variable` spell a pick and a State Variable (the
  spelling is not judged here: tests/test_observation_spelling.py pins it).
- Establishes: `judge` returns every disagreement between a run's logs and
  the derivation above, each naming the decision, the seat, the kind and
  what differed. Held by: Derived and Pinned, the planted faults of
  tests/test_reference_observer.py; why not higher: agreement is a fact
  about a run.
- Establishes: every observation kind is judged or named as not judged with
  its reason (`JUDGED`, `NOT_JUDGED`). Held by: Derived and Pinned,
  tests/test_reference_observer.py::test_every_event_kind_is_classified
  against `observe.EVENT_KINDS`.
- Illegal after: reading a movement's source or destination from the code
  that emits it. Held by: Derived and Pinned, the import scrape of
  tests/test_reference_observer.py: this module imports neither
  `cardlang.runtime.execute` nor `cardlang.openspiel`, and takes from
  `cardlang.runtime.observe` the two spellers and `logs_of` alone.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from cardlang.ast import nodes as n
from cardlang.runtime.driver import EndedBy, play_game
from cardlang.runtime.observe import logs_of, render, render_state_variable
from cardlang.runtime.state import RuntimeState
from cardlang.stdlib.zones import ZONE_PROJECTIONS

JUDGED: dict[str, str] = {
    "move": "the fold of a seat's events over two photographs of the zones, and each view's level",
    "was": "the difference of two photographs of the public state",
    "asked": "the decider and the pick count the wrapping Chooser is called with",
    "chose": "the picks the wrapping Chooser returns",
}
NOT_JUDGED: dict[str, str] = {
    "announce": "a photograph holds no record of which decision values are public",
    "reveal": "a reveal moves no card and changes no State Variable, so no photograph shows it",
}

Address = tuple[str, Any]
Slot = tuple[str, str | None]


@dataclass(frozen=True, slots=True)
class Problem:
    decision: int
    seat: int
    kind: str
    detail: str

    def __str__(self) -> str:
        return f"decision {self.decision} seat {self.seat} {self.kind}: {self.detail}"


@dataclass(slots=True)
class Photograph:
    zones: dict[Address, Counter[str]]
    slots: dict[Slot, str]


@dataclass(slots=True)
class Judgment:
    decisions: int = 0
    events: Counter[str] = field(default_factory=Counter)
    problems: list[Problem] = field(default_factory=list)
    ended_by: EndedBy | None = None
    # Chooser calls the length bound cut short: answered at once, admitted in part
    cut: int = 0


def _label(address: Address) -> str:
    return address[0] if address[1] is None else f"{address[0]}[{address[1]}]"


def _owns(rs: RuntimeState, address: Address, seat: int) -> bool:
    name, key = address
    role = rs.zones.zone_index[name]
    if key is None or role is None or role in rs.position_domains:
        return False
    if role == "team":
        return bool(rs.team_of[seat] == key)
    return bool(seat == key)


def _level(rs: RuntimeState, address: Address, seat: int) -> str:
    declared = ZONE_PROJECTIONS[rs.zones.zone_type[address[0]]]
    return declared.owner if _owns(rs, address, seat) else declared.others


def _photograph(rs: RuntimeState) -> Photograph:
    zones: dict[Address, Counter[str]] = {}
    for name, zone in rs.zones.singles.items():
        zones[(name, None)] = Counter(str(card) for card in zone.cards)
    for name, family in rs.zones.families.items():
        for key, zone in family.items():
            zones[(name, key)] = Counter(str(card) for card in zone.cards)
    merged: dict[str, Any] = {}
    for frame in rs.frames:
        merged.update(frame)
    slots: dict[Slot, str] = {}
    for name, value in merged.items():
        if isinstance(value, Mapping):
            for key, item in value.items():
                slots[(name, render_state_variable(key))] = render_state_variable(item)
        else:
            slots[(name, None)] = render_state_variable(value)
    return Photograph(zones, slots)


def _seeded(game: n.Game, first: Photograph) -> Photograph:
    """The world before its first movement: every card in the first Deck zone."""
    deck = next(z.name for z in game.zones if z.type_ref.name == "Deck")
    everything: Counter[str] = Counter()
    for held in first.zones.values():
        everything.update(held)
    zones = {address: Counter[str]() for address in first.zones}
    zones[(deck, None)] = everything
    return Photograph(zones, {})


def _wrong_view(level: str, view: Any) -> bool:
    if level == "identity":
        return not isinstance(view, tuple)
    if level == "count_only":
        return not isinstance(view, int) or isinstance(view, bool)
    return view is not None


def _moves(
    rs: RuntimeState, seat: int, before: Photograph, after: Photograph, moves: list[tuple[Any, ...]]
) -> list[str]:
    by_label = {_label(address): address for address in after.zones}
    # A zone no event names and no photograph shows changed folds to itself.
    touched = {a for a, held in after.zones.items() if before.zones[a] != held}
    touched.update(by_label[e[i]] for e in moves for i in (1, 3) if e[i] in by_label)
    cards = {a: Counter(before.zones[a]) for a in touched}
    counts = {a: sum(before.zones[a].values()) for a in touched}
    found: list[str] = []
    for event in moves:
        _, src_label, src_view, dst_label, dst_view = event
        if src_view is None and dst_view is None:
            found.append(f"{event} carries nothing")
        for label, view, sign in ((src_label, src_view, -1), (dst_label, dst_view, 1)):
            address = by_label.get(label)
            if address is None:
                found.append(f"{event} names {label!r}, which is no zone of this game")
                continue
            level = _level(rs, address, seat)
            if _wrong_view(level, view):
                found.append(f"{event} shows {label} as {view!r}; the declared level is {level}")
                continue
            if level == "identity":
                step = Counter[str](view)
                if sign < 0:
                    cards[address].subtract(step)
                else:
                    cards[address].update(step)
            elif level == "count_only":
                counts[address] += sign * view
    for address in sorted(touched, key=_label):
        held = after.zones[address]
        level = _level(rs, address, seat)
        if level == "identity":
            folded = Counter({c: k for c, k in cards[address].items() if k})
            if folded != held:
                missing = sorted((held - folded).elements())
                extra = sorted(c for c, k in folded.items() for _ in range(k - held[c]) if k > held[c])
                found.append(
                    f"{_label(address)} holds {sorted(held.elements())}; the seat's events "
                    f"leave it unaware of {missing} arriving and {extra} leaving"
                )
        elif level == "count_only" and counts[address] != sum(held.values()):
            found.append(
                f"{_label(address)} holds {sum(held.values())} cards; the seat's events "
                f"count {counts[address]}"
            )
    return found


def judge(game: n.Game, seed: int, policy_seed: int | None = None) -> Judgment:
    """Play one uniform-random line of `game` and judge every seat's log."""
    pick = random.Random(seed * 7919 + 1 if policy_seed is None else policy_seed)
    out = Judgment()
    world: list[RuntimeState] = []
    before: list[Photograph] = []
    read: dict[int, int] = {}
    last: list[tuple[int, list[Any]]] = []
    made = [0]

    def interval(decider: int | None, asked_for: int | None) -> None:
        rs = world[0]
        now = _photograph(rs)
        earlier = before[0] if before else _seeded(game, now)
        changed = {
            (name, key, earlier.slots.get((name, key)))
            for name, key in earlier.slots.keys() | now.slots.keys()
            if earlier.slots.get((name, key)) != now.slots.get((name, key))
        }
        logs = logs_of(rs)
        for seat in rs.seating.players:
            log = logs[seat]
            gained: list[tuple[Any, ...]] = [
                log[i].spelled() for i in range(read.get(seat, 0), len(log))
            ]
            read[seat] = read.get(seat, 0) + len(gained)
            out.events.update(e[0] for e in gained)

            def differ(kind: str, detail: str) -> None:
                out.problems.append(Problem(out.decisions, seat, kind, detail))

            for detail in _moves(rs, seat, earlier, now, [e for e in gained if e[0] == "move"]):
                differ("move", detail)

            told = {e[1:] for e in gained if e[0] == "was"}
            expected = changed if before and decider is not None else set()
            if told != expected:
                differ("was", f"told {sorted(told, key=repr)}, changed {sorted(expected, key=repr)}")

            asked = [e for e in gained if e[0] == "asked"]
            if seat == decider:
                if len(asked) != 1 or gained[-1] != asked[0] or asked[0][3] != asked_for:
                    differ("asked", f"the Chooser is asked for {asked_for}; the seat is told {asked}")
            elif asked:
                differ("asked", f"told {asked} while P{decider} decides")

            chose = [e[1] for e in gained if e[0] == "chose"]
            picks = [render(p) for p in last[0][1]] if last and last[0][0] == seat else []
            if chose != picks:
                differ("chose", f"the Chooser's admitted picks are {picks}; the seat recalls {chose}")
        before[:] = [now]

    def chooser(player: int, candidates: list[Any], count: int) -> list[Any]:
        out.decisions += 1
        interval(player, count)
        taken = pick.sample(candidates, count)
        assert game.max_length is not None
        admitted = taken[: max(game.max_length - made[0], 0)]
        made[0] += len(admitted)
        out.cut += len(admitted) < len(taken)
        last[:] = [(player, admitted)]
        return taken

    result = play_game(
        game, random.Random(seed), chooser=chooser, on_first_decision=world.append, observed=True
    )
    out.ended_by = result.ended_by
    if world:
        out.decisions += 1
        interval(None, None)
        out.decisions -= 1
    return out
