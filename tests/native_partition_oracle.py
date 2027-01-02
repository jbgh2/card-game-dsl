"""Native-oracle differential for games with hidden information and chance.

The hidden-information sibling of `tests/native_oracle.py`. It walks one of
our registered OpenSpiel games and an OpenSpiel NATIVE game side by side over
the deals a caller names, every line of each (`walk`) or seeded lines of
each for a game too large to walk whole (`sample`), and compares two things: the tree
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
  deals, on every line, the cards its native chance outcomes name, those
  `later` reads off our state among them. Our game has one chance node, its
  root, whose outcome is the seed. `to_native` maps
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
- Establishes: `sample` returns the same disagreements over the lines it
  played, which are a function of the deals' labels and the counts asked
  for; `Walk.lines` holds each line's length, `Walk.cuts` each line a side
  the caller named ended alone, and `Walk.shared` how many of a seat's
  paired nodes the native game cannot tell from another, which is all a
  sampled partition can fail on as `ours finer`. Held by: Derived and
  Pinned, the sampled cells of `tests/test_native_partition_oracle.py`.
- Illegal after: comparing a game with itself, held by Derived and Pinned:
  `walk` refuses two games of one short name or one Python type before it
  walks. Reading a subtree below a tree disagreement, held by Derived and
  Pinned: the walk stops descending there, and no node below it joins a
  partition. Importing the code under judgment, held by Derived and Pinned:
  the import scrape in `tests/test_native_partition_oracle.py`.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import random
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
    chance outcomes that deal it in the native game, in the order asked.

    `ours` is a state of our game opened at the deal, for a deal no seed
    gives; the walk clones it and leaves `seed` unread. `follows` names an
    earlier deal whose sampled lines this one replays by action string: two
    deals a seat cannot tell apart, played alike, are where that seat meets
    nodes the native game gives one string.

    `later` answers a native chance node past `native_chance`: the outcomes
    our state, which has already drawn them, shows for the nodes from there
    to the native game's next decision. A game that deals again deals cards
    that depend on the line, so no tuple fixed at the root names them.
    `opening` is the action strings every sampled line of the deal begins
    with, for a part of the game uniform play does not reach."""

    label: str
    seed: int
    native_chance: tuple[int, ...]
    ours: Any = None
    follows: str = ""
    later: Callable[[Any], Sequence[int]] | None = None
    opening: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Disagreement:
    kind: Kind
    where: str
    detail: str
    seat: int | None = None

    def __str__(self) -> str:
        seat = "" if self.seat is None else f" seat {self.seat}"
        return f"{self.kind}{seat} at {self.where}: {self.detail}"


Side = Literal["ours", "native"]


@dataclass(frozen=True, slots=True)
class Cut:
    """A sampled line one game ended and the other did not, where the caller
    said that side may end alone: the line as our action ids and strings, and
    what the game that ended pays."""

    deal: Deal
    actions: tuple[int, ...]
    line: tuple[str, ...]
    ended: Side
    returns: tuple[float, ...]


@dataclass(slots=True)
class Walk:
    decisions: int = 0
    terminals: int = 0
    disagreements: list[Disagreement] = field(default_factory=list)
    # per seat: (our string, native string, where) at every paired decision
    seen: dict[int, list[tuple[str, str, str]]] = field(default_factory=dict)
    # sampled walks only: the decisions each line made, and the lines cut
    lines: list[int] = field(default_factory=list)
    cuts: list[Cut] = field(default_factory=list)

    def shared(self, seat: int) -> int:
        """How many paired nodes the native game gives the seat a string it
        also gives another node: the nodes a partition comparison can fail
        on as `ours finer`."""
        count: dict[str, int] = {}
        for _, native, _ in self.seen.get(seat, []):
            count[native] = count.get(native, 0) + 1
        return sum(n for n in count.values() if n > 1)

    def classes(self, seat: int) -> tuple[int, int]:
        """How many information states the seat has in ours and in native."""
        rows = self.seen.get(seat, [])
        return len({ours for ours, _, _ in rows}), len({native for _, native, _ in rows})


def walk(
    ours: Any, native: Any, to_native: Mapping[str, int], deals: Iterable[Deal]
) -> Walk:
    """Walk every line of every deal in both games and return what disagreed."""
    seats = _two_games(ours, native)
    out = Walk(seen={q: [] for q in range(seats)})
    walked = 0
    for deal in deals:
        assert not deal.opening, f"{deal.label} opens a line, and a walk plays every line"
        walked += 1
        _visit(ours, native, to_native, deal, [], [], out)
    assert walked, "no deal was handed over, so the walk compares nothing"
    out.disagreements.extend(_partition(out))
    return out


def _two_games(ours: Any, native: Any) -> int:
    """Refuse a game compared with itself; the seat count the two share."""
    our_name = ours.get_type().short_name
    native_name = native.get_type().short_name
    assert our_name != native_name and type(ours) is not type(native), (
        f"the two sides are one implementation ({our_name!r}, {type(ours).__name__} "
        f"against {native_name!r}, {type(native).__name__}); a game is judged by "
        f"an implementation that is not its own"
    )
    seats: int = ours.num_players()
    assert seats == native.num_players(), (
        f"{our_name} seats {seats}, {native_name} seats {native.num_players()}"
    )
    return seats


def _open(ours: Any, deal: Deal) -> Any:
    if deal.ours is not None:
        return deal.ours.clone()
    state = ours.new_initial_state()
    state.apply_action(deal.seed)
    return state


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

    state = _open(ours, deal)
    twin = native.new_initial_state()
    pending = list(deal.native_chance)

    def follow() -> bool:
        while twin.is_chance_node():
            if not pending and deal.later is not None:
                pending.extend(deal.later(state))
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
    for action, name in _meet(state, twin, to_native, where, out):
        _visit(ours, native, to_native, deal, history + [action], names + [name], out)


Paid = Callable[[Sequence[float], Sequence[float]], bool]


def _equal(ours: Sequence[float], native: Sequence[float]) -> bool:
    return list(ours) == list(native)


def _meet(
    state: Any,
    twin: Any,
    to_native: Mapping[str, int],
    where: str,
    out: Walk,
    paid: Paid = _equal,
    own: Mapping[int, list[str]] | None = None,
    movers: bool = False,
    read: Callable[[str], str] = str,
) -> list[tuple[int, str]]:
    """Compare one paired node and record it; the actions to descend on, which
    are none at a terminal node and none below a disagreement."""

    def differ(kind: Kind, detail: str) -> list[tuple[int, str]]:
        out.disagreements.append(Disagreement(kind, where, detail))
        return []

    if state.is_chance_node():
        return differ("our chance node", "our game asks for a chance outcome past its root")
    if state.is_terminal():
        out.terminals += 1
        if not twin.is_terminal():
            return differ("ours ended alone", f"ours pays {list(state.returns())}")
        if not paid(list(state.returns()), list(twin.returns())):
            return differ("returns", f"ours {list(state.returns())} native {list(twin.returns())}")
        return []
    out.decisions += 1
    if twin.is_terminal():
        return differ("native ended alone", f"native pays {list(twin.returns())}")
    player = state.current_player()
    if player != twin.current_player():
        return differ("player to move", f"ours P{player} native P{twin.current_player()}")
    legal = list(state.legal_actions())
    offered = [state.action_to_string(player, a) for a in legal]
    unmapped = [name for name in offered if name not in to_native]
    if unmapped:
        return differ("action with no native id", f"{unmapped}")
    mapped = [to_native[name] for name in offered]
    if len(set(mapped)) != len(mapped):
        return differ("two actions on one native id", f"ours {offered} map to {mapped}")
    if sorted(mapped) != sorted(twin.legal_actions()):
        return differ(
            "legal actions",
            f"ours {offered} as {sorted(mapped)} native {sorted(twin.legal_actions())}",
        )
    for seat, rows in out.seen.items():
        if movers and seat != player:
            continue
        theirs = read(twin.information_state_string(seat))
        if own is not None:
            theirs = "\n".join([*own[seat], theirs])
        rows.append((state.information_state_string(seat), theirs, where))
    return list(zip(legal, offered))


def sample(
    ours: Any,
    native: Any,
    to_native: Mapping[str, int],
    deals: Iterable[Deal],
    lines: int,
    forks: int = 0,
    may_end_alone: Collection[Side] = (),
    paid: Paid = _equal,
    recall: bool = False,
    movers: bool = False,
    read: Callable[[str], str] = str,
) -> Walk:
    """Walk `lines` seeded lines of every deal, and `forks` siblings of each.

    A line picks uniformly among the actions our game offers, by a generator
    seeded with the deal's label and the line's number. A sibling replays its
    line by action string, takes a different action at one seeded decision
    past the deal's `opening`, and keeps to the line's strings after it
    wherever they are still offered:
    the two lines differ by one choice, so a seat that choice is hidden from
    meets nodes the native game gives one string. Where a side named in
    `may_end_alone` ends and the other does not, the line is a `Cut` and no
    disagreement. `paid` says whether two payoffs agree, for a native game
    that pays in another form than ours; the default is equality.

    `recall` joins to the string the native game gives a seat every string it
    gave that seat at the seat's own earlier decisions on the line, each with
    the action the seat then took: the partition ours is held to is then the
    native one refined by what a seat with perfect recall still knows, which
    a native string that forgets the order of a seat's own picks, or the
    asks made before its last turn, needs. `movers` compares a seat's
    strings only at the nodes where it moves. `read` is applied to every
    native string before it is compared: a caller's reading of a native
    string that shows a seat something the game's rules do not.
    """
    seats = _two_games(ours, native)
    assert lines > 0 and forks >= 0, f"{lines} lines and {forks} siblings sample nothing"
    out = Walk(seen={q: [] for q in range(seats)})
    met: dict[str, bool] = {}
    told = _Told(may_end_alone, paid, recall, movers, read)
    played: dict[str, list[tuple[str, ...]]] = {}
    for deal in deals:
        assert deal.label not in played, f"two deals are labelled {deal.label!r}"
        mine = played[deal.label] = []
        if deal.follows:
            assert deal.follows in played, (
                f"{deal.label} follows {deal.follows!r}, which no earlier deal is"
            )
            for number, base in enumerate(played[deal.follows]):
                chooser = random.Random(f"{deal.label}/{number}")
                mine.append(_line(ours, native, to_native, deal, chooser, base, None, told, met, out))
            continue
        for number in range(lines):
            chooser = random.Random(f"{deal.label}/{number}")
            base = _line(
                ours, native, to_native, deal, chooser, deal.opening, None, told, met, out
            )
            assert base[: len(deal.opening)] == deal.opening or out.disagreements, (
                f"{deal.label} opens {deal.opening}, which our game does not offer: {base}"
            )
            mine.append(base)
            for sibling in range(forks):
                chooser = random.Random(f"{deal.label}/{number}/{sibling}")
                kept = len(deal.opening)
                turn = kept + chooser.randrange(len(base) - kept) if len(base) > kept else None
                mine.append(
                    _line(ours, native, to_native, deal, chooser, base, turn, told, met, out)
                )
    assert played, "no deal was handed over, so the walk compares nothing"
    out.disagreements.extend(_partition(out))
    return out


@dataclass(frozen=True, slots=True)
class _Told:
    """What a caller of `sample` said of the pairing."""

    may_end_alone: Collection[Side]
    paid: Paid
    recall: bool
    movers: bool
    read: Callable[[str], str]


def _line(
    ours: Any,
    native: Any,
    to_native: Mapping[str, int],
    deal: Deal,
    chooser: random.Random,
    base: tuple[str, ...],
    turn: int | None,
    told: _Told,
    met: dict[str, bool],
    out: Walk,
) -> tuple[str, ...]:
    """Play one line of one deal in both games; the action strings it took.
    `base` is the line it follows and `turn` the decision it leaves it at."""
    state = _open(ours, deal)
    twin = native.new_initial_state()
    pending = list(deal.native_chance)
    actions: list[int] = []
    names: list[str] = []
    own: dict[int, list[str]] = {seat: [] for seat in out.seen}
    while True:
        where = f"{deal.label} {'-'.join(names) or 'root'}"
        while twin.is_chance_node():
            if not pending and deal.later is not None:
                pending.extend(deal.later(state))
            if not pending:
                if where not in met:
                    out.disagreements.append(
                        Disagreement(
                            "native chance past the deal", where,
                            f"after {len(deal.native_chance)} outcomes",
                        )
                    )
                met[where] = False
                break
            twin.apply_action(pending.pop(0))
        if twin.is_chance_node():
            break
        ended: Side | None = None
        if not state.is_chance_node() and state.is_terminal() != twin.is_terminal():
            ended = "ours" if state.is_terminal() else "native"
        if ended is not None and ended in told.may_end_alone:
            if where not in met:
                paid = state.returns() if ended == "ours" else twin.returns()
                out.cuts.append(Cut(deal, tuple(actions), tuple(names), ended, tuple(paid)))
            met[where] = False
            break
        if where not in met:
            met[where] = bool(
                _meet(
                    state, twin, to_native, where, out, told.paid,
                    own if told.recall else None, told.movers, told.read,
                )
            )
        if not met[where]:
            break
        player = state.current_player()
        offered = sorted(
            (state.action_to_string(player, action), action) for action in state.legal_actions()
        )
        at = len(names)
        wanted = base[at] if at < len(base) else None
        if at == turn and len(offered) > 1:
            name, action = chooser.choice([pair for pair in offered if pair[0] != wanted])
        else:
            kept = [pair for pair in offered if pair[0] == wanted]
            name, action = kept[0] if kept else chooser.choice(offered)
        shown = told.read(twin.information_state_string(player))
        own[player].append(f"{shown}\n> {to_native[name]}")
        state.apply_action(action)
        twin.apply_action(to_native[name])
        actions.append(action)
        names.append(name)
    out.lines.append(len(names))
    return tuple(names)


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
