"""A native game read at our game's grain: the declared Action Map of a
pairing whose two sides spell one move with different actions.

`tests/native_partition_oracle.py` pairs two games action for action. Where
the native game says in one action what ours says in two, asks the two seats
of a hidden simultaneous choice in the other order, seats the dealer
elsewhere, or asks a seat that has no choice, a pairing declares an
`ActionMap` and hands the walker `Mapped`, which is the native game asked and
answered in our action strings. The walker is unchanged by it and knows
nothing of it: every comparison it makes, it makes of `Mapped`.

The map is data about the native game. `says` gives, for one legal native
action, every sequence of our action strings that is that action. From that
alone follow the legal strings at each of our steps (the next string of every
sequence that continues what has been said) and the native action a finished
sequence plays. Two readings of `says` are special and both are declared by
the pairing, never inferred: a native action said by the empty sequence is
one ours plays without asking anybody, and a native action no sequence says
is one ours does not offer, which a pairing names as a difference.

Contract:
- Assumes: `says` is a function of the native state and the action. Where
  `reorders` holds, the next two native decisions are made by two seats
  neither of whom is shown the other's.
- Establishes: a string is legal exactly when it continues a sequence of a
  legal native action; a finished sequence plays the one native action it
  says, and a sequence two native actions share, one that is the start of
  another, or a string outside `names`, is refused. Held by: Derived and
  Pinned, `tests/test_native_action_map.py`.
- Establishes: a native action our game does not ask for is played only where
  the native game offers nothing else. Held by: Derived and Pinned, the
  assertion in `_settle`.
- Establishes: a seat's information-state string is what the native game
  shows it now, over a digest of what the native game showed it at every
  decision the line passed through and of every string the seat itself said. It
  is a seat's with perfect recall, so a pairing asks the walker for no
  `recall`. What is shown is the native information-state string where the
  native game has one and its observation string where it has none; that the
  two give one partition is held by Derived and Pinned, on the native games
  that have both (`tests/test_native_action_map.py`).
- Illegal after: reaching our implementation from a map, held by Derived and
  Pinned: the import scrape in `tests/test_native_action_map.py`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Literal

Said = tuple[str, ...]
SILENT: tuple[Said, ...] = ((),)
UNOFFERED: tuple[Said, ...] = ()


def _never(state: Any) -> bool:
    return False


def _nothing(state: Any, seat: int) -> str:
    return ""


@dataclass(frozen=True, slots=True)
class Difference:
    """One place the two sides of a pairing are known to differ: what each
    does, which of them plays the rules source as our game's twin states it,
    how the pairing treats it, and the test that fails once it is gone."""

    ours: str
    native: str
    by_the_rules: Literal["ours", "native", "either"]
    treated: str
    witness: str


@dataclass(frozen=True, slots=True)
class ActionMap:
    """How one native game's actions are said in our action strings.

    `names` is our whole vocabulary over the part of the game compared;
    `seats[q]` is the native seat of our seat `q`. `reorders` holds at a
    native decision our game asks after the one that follows it. `over` holds
    at a native state past which the two games are not compared: `Mapped`
    reads it as the end of the line. `shows` is what our game has shown a
    native seat at a state and the native game shows it only later."""

    names: tuple[str, ...]
    seats: tuple[int, ...]
    says: Callable[[Any, int], tuple[Said, ...]]
    reorders: Callable[[Any], bool] = _never
    over: Callable[[Any], bool] = _never
    shows: Callable[[Any, int], str] = _nothing

    def ids(self) -> dict[str, int]:
        """The walker's map from our action strings to `Mapped`'s ids."""
        assert len(set(self.names)) == len(self.names), "the vocabulary repeats a string"
        return {name: number for number, name in enumerate(self.names)}


class Mapped:
    """A native game asked and answered through an `ActionMap`."""

    def __init__(self, native: Any, action_map: ActionMap, observes: bool = False) -> None:
        self.native, self.map = native, action_map
        # `observes` reads the observation string of a game that has both
        self.observes = observes or not native.get_type().provides_information_state_string
        assert sorted(action_map.seats) == list(range(native.num_players())), (
            f"{action_map.seats} does not seat {native.num_players()} players"
        )
        self.ids = action_map.ids()

    def get_type(self) -> Any:
        return self.native.get_type()

    def num_players(self) -> int:
        return int(self.native.num_players())

    def new_initial_state(self) -> MappedState:
        return MappedState(self, self.native.new_initial_state())


@dataclass(slots=True)
class MappedState:
    game: Mapped
    native: Any
    # what the seat to move has said of the native action it is choosing
    said: Said = ()
    # a decision already made, which the native game asks for after this one
    ahead: int | None = None
    # per native seat, the digest of all it was shown and said before now
    before: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.before = [""] * self.game.num_players()

    def _shown(self, state: Any, seat: int) -> str:
        if self.game.observes:
            return str(state.observation_string(seat))
        return str(state.information_state_string(seat))

    def _recall(self, seat: int, text: str) -> None:
        self.before[seat] = sha256(f"{self.before[seat]}\n{text}".encode()).hexdigest()

    def _play(self, action: int) -> None:
        # A chance node is between two of a deal's cards, and the order a hand
        # was dealt in is no part of what its holder is asked to know.
        if not self.native.is_chance_node():
            for seat in range(self.game.num_players()):
                self._recall(seat, self._shown(self.native, seat))
        self.native.apply_action(action)

    def _asked(self) -> Any:
        """The native state at which the decision our game now asks for is
        made. Where the native game asks the other seat first, that is the
        state after any decision of the other seat's: by `reorders`, this
        seat is shown nothing of which."""
        if self.ahead is not None or not self.game.map.reorders(self.native):
            return self.native
        first = self.native.current_player()
        later = self.native.clone()
        later.apply_action(min(later.legal_actions()))
        assert not later.is_chance_node() and later.current_player() != first, (
            f"no second seat decides after native seat {first}"
        )
        return later

    def _open(self) -> dict[Said, int]:
        """Each sequence that continues what has been said, and its action."""
        state = self._asked()
        found: dict[Said, int] = {}
        for action in state.legal_actions():
            for said in self.game.map.says(state, action):
                if said[: len(self.said)] == self.said:
                    assert said not in found, f"two native actions are said by {said}"
                    found[said] = action
        return found

    def is_chance_node(self) -> bool:
        return bool(self.native.is_chance_node()) and not self.game.map.over(self.native)

    def is_terminal(self) -> bool:
        return bool(self.native.is_terminal()) or self.game.map.over(self.native)

    def returns(self) -> list[float]:
        paid = self.native.returns()
        return [paid[seat] for seat in self.game.map.seats]

    def current_player(self) -> int:
        return self.game.map.seats.index(self._asked().current_player())

    def legal_actions(self) -> list[int]:
        following = {said[len(self.said)] for said in self._open()}
        unknown = following - set(self.game.ids)
        assert not unknown, f"{sorted(unknown)} are outside the map's vocabulary"
        return sorted(self.game.ids[name] for name in following)

    def information_state_string(self, seat: int) -> str:
        theirs = self.game.map.seats[seat]
        state = self._asked()
        own = self.said if theirs == state.current_player() else ()
        shows = self.game.map.shows(state, theirs)
        return "\n".join([self.before[theirs], self._shown(state, theirs), shows, *own])

    def apply_action(self, action: int) -> None:
        if self.native.is_chance_node():
            self._play(action)
        else:
            said = (*self.said, self.game.map.names[action])
            self.said = said
            still = self._open()
            assert still, f"no native action is said by {said}"
            if said not in still:
                return
            assert len(still) == 1, f"{said} is a native action and the start of another"
            self._decide(still[said])
        self._settle()

    def _decide(self, action: int) -> None:
        early = self.ahead is None and self.game.map.reorders(self.native)
        self._recall(self._asked().current_player(), f"said {self.said}")
        self.said = ()
        if early:
            self.ahead = action
            return
        self._play(action)
        if self.ahead is not None:
            held, self.ahead = self.ahead, None
            assert held in self.native.legal_actions(), f"the held action {held} is not legal"
            self._play(held)

    def _settle(self) -> None:
        """Play every native action our game makes without asking a seat."""
        while not (self.is_chance_node() or self.is_terminal()) and self.ahead is None:
            legal = self.native.legal_actions()
            silent = [a for a in legal if () in self.game.map.says(self.native, a)]
            if not silent:
                return
            assert legal == silent and len(silent) == 1, (
                f"our game asks nobody where native offers {legal}"
            )
            self._play(silent[0])
