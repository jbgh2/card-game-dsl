"""Native-oracle differential for games with hidden information and chance.

The hidden-information sibling of `tests/native_oracle.py`. It walks one of
our registered OpenSpiel games and an OpenSpiel NATIVE game side by side over
every line of every deal a caller names, and compares two things: the tree
(who moves, what is legal, how each line pays) and, per seat, the PARTITION
the two games' information-state strings induce over the paired decision
nodes. The strings themselves never compare: the two games spell a seat's
knowledge differently, and what must agree is which nodes a seat can tell
apart.

  ours finer   = our strings separate nodes the native game gives one string:
                 a seat learns something the game hides from it (a leak)
  ours coarser = our strings give one string to nodes the native game
                 separates: a seat is denied something the game shows it

Both games are read through `pyspiel` alone. This module imports nothing from
`cardlang`: the caller loads both games, so the walker cannot reach the
derivation it judges. A native chance node is driven to follow our realized
deal: a caller's `Deal` carries the native chance outcomes in the order the
native game asks for them, beside the seed that deals the same cards in ours.

Contract:
- Assumes: every `Deal` a caller hands over is true of our game: its seed
  deals, on every line, the cards its native chance outcomes name. Our game
  has one chance node, its root, whose outcome is the seed. `to_native` maps
  the string our game gives an action to the native id of the same move.
- Establishes: `walk` returns every paired node's disagreement; an empty
  `Walk.disagreements` says the two games agree, over the deals walked, on
  the player to move, the legal actions under the map, the returns, and each
  seat's partition of the decision nodes. Held by: Derived and Pinned, the
  grid of `tests/test_native_partition_oracle.py`, one cell per member of
  `KINDS`; why not higher: agreement is a fact about two implementations'
  runs, which no type carries.
- Establishes: a disagreement names its kind, the deal, the line as our
  action strings and, for a partition disagreement, the seat and two witness
  nodes. Held by: Unrepresentable, the fields of `Disagreement`.
- Illegal after: comparing a game with itself, held by Derived and Pinned:
  `walk` refuses two games of one short name or one Python type before it
  walks. Reading a subtree below a tree disagreement, held by Derived and
  Pinned: the walk stops descending there, and no node below it joins a
  partition. Importing the code under judgment, held by Derived and Pinned:
  the import scrape in `tests/test_native_partition_oracle.py`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

Kind = Literal[
    "ours ended alone",
    "native ended alone",
    "returns",
    "player to move",
    "legal actions",
    "action with no native id",
    "two actions on one native id",
    "our chance node",
    "native chance past the deal",
    "ours finer",
    "ours coarser",
]
KINDS: tuple[Kind, ...] = get_args(Kind)


@dataclass(frozen=True, slots=True)
class Deal:
    """One deal of both games: the seed that deals it in ours, and the native
    chance outcomes that deal it in the native game, in the order asked."""

    label: str
    seed: int
    native_chance: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Disagreement:
    kind: Kind
    where: str
    detail: str
    seat: int | None = None

    def __str__(self) -> str:
        seat = "" if self.seat is None else f" seat {self.seat}"
        return f"{self.kind}{seat} at {self.where}: {self.detail}"


@dataclass(slots=True)
class Walk:
    decisions: int = 0
    terminals: int = 0
    disagreements: list[Disagreement] = field(default_factory=list)
    # per seat: (our string, native string, where) at every paired decision
    seen: dict[int, list[tuple[str, str, str]]] = field(default_factory=dict)

    def classes(self, seat: int) -> tuple[int, int]:
        """How many information states the seat has in ours and in native."""
        rows = self.seen.get(seat, [])
        return len({ours for ours, _, _ in rows}), len({native for _, native, _ in rows})


def walk(
    ours: Any, native: Any, to_native: Mapping[str, int], deals: Iterable[Deal]
) -> Walk:
    """Walk every line of every deal in both games and return what disagreed."""
    our_name = ours.get_type().short_name
    native_name = native.get_type().short_name
    assert our_name != native_name and type(ours) is not type(native), (
        f"the two sides are one implementation ({our_name!r}, {type(ours).__name__} "
        f"against {native_name!r}, {type(native).__name__}); a game is judged by "
        f"an implementation that is not its own"
    )
    seats = ours.num_players()
    assert seats == native.num_players(), (
        f"{our_name} seats {seats}, {native_name} seats {native.num_players()}"
    )
    out = Walk(seen={q: [] for q in range(seats)})
    walked = 0
    for deal in deals:
        walked += 1
        _visit(ours, native, to_native, deal, [], [], out)
    assert walked, "no deal was handed over, so the walk compares nothing"
    out.disagreements.extend(_partition(out))
    return out


def _visit(
    ours: Any,
    native: Any,
    to_native: Mapping[str, int],
    deal: Deal,
    history: list[int],
    names: list[str],
    out: Walk,
) -> None:
    where = f"{deal.label} {'-'.join(names) or 'root'}"

    def differ(kind: Kind, detail: str) -> None:
        out.disagreements.append(Disagreement(kind, where, detail))

    state = ours.new_initial_state()
    state.apply_action(deal.seed)
    twin = native.new_initial_state()
    pending = list(deal.native_chance)

    def follow() -> bool:
        while twin.is_chance_node():
            if not pending:
                differ("native chance past the deal", f"after {len(deal.native_chance)} outcomes")
                return False
            twin.apply_action(pending.pop(0))
        return True

    if not follow():
        return
    for action, name in zip(history, names):
        state.apply_action(action)
        twin.apply_action(to_native[name])
        if not follow():
            return
    if state.is_chance_node():
        differ("our chance node", "our game asks for a chance outcome past its root")
        return
    if state.is_terminal():
        out.terminals += 1
        if not twin.is_terminal():
            differ("ours ended alone", f"ours pays {list(state.returns())}")
        elif list(state.returns()) != list(twin.returns()):
            differ("returns", f"ours {list(state.returns())} native {list(twin.returns())}")
        return
    out.decisions += 1
    if twin.is_terminal():
        differ("native ended alone", f"native pays {list(twin.returns())}")
        return
    player = state.current_player()
    if player != twin.current_player():
        differ("player to move", f"ours P{player} native P{twin.current_player()}")
        return
    legal = list(state.legal_actions())
    offered = [state.action_to_string(player, a) for a in legal]
    unmapped = [name for name in offered if name not in to_native]
    if unmapped:
        differ("action with no native id", f"{unmapped}")
        return
    mapped = [to_native[name] for name in offered]
    if len(set(mapped)) != len(mapped):
        differ("two actions on one native id", f"ours {offered} map to {mapped}")
        return
    if sorted(mapped) != sorted(twin.legal_actions()):
        differ("legal actions", f"ours {offered} as {sorted(mapped)} native {sorted(twin.legal_actions())}")
        return
    for seat, rows in out.seen.items():
        rows.append(
            (state.information_state_string(seat), twin.information_state_string(seat), where)
        )
    for action, name in zip(legal, offered):
        _visit(ours, native, to_native, deal, history + [action], names + [name], out)


def _partition(out: Walk) -> list[Disagreement]:
    """Per seat, the first node pair each side's strings split that the other
    side's strings hold together."""
    found: list[Disagreement] = []
    for seat, rows in out.seen.items():
        by_ours: dict[str, tuple[str, str]] = {}
        by_native: dict[str, tuple[str, str]] = {}
        finer = coarser = None
        for ours, native, where in rows:
            held, first = by_native.setdefault(native, (ours, where))
            if held != ours and finer is None:
                finer = Disagreement(
                    "ours finer", f"{first} and {where}",
                    f"native gives both {native!r}; ours gives {held!r} and {ours!r}", seat,
                )
            held, first = by_ours.setdefault(ours, (native, where))
            if held != native and coarser is None:
                coarser = Disagreement(
                    "ours coarser", f"{first} and {where}",
                    f"ours gives both {ours!r}; native gives {held!r} and {native!r}", seat,
                )
        found.extend(d for d in (finer, coarser) if d is not None)
    return found


def assert_agrees(result: Walk) -> None:
    """Fail on the first disagreement, counting the rest."""
    if result.disagreements:
        first = result.disagreements[0]
        raise AssertionError(
            f"{first} ({len(result.disagreements)} disagreements over "
            f"{result.decisions} decision and {result.terminals} terminal nodes)"
        )
