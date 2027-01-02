"""What a sampled native differential builds on our side of the pairing:
deals no seed gives, and games bent by one rule.

Our registered OpenSpiel game deals by its seed alone, so two deals a seat
cannot tell apart are never both a seed's. `exchanged` builds the second one:
the seed's own shuffle with two cards exchanged, held as a Draw Script
(`cardlang.runtime.chance.ScriptedRandom`), which is how a world that no seed
deals exists in the adapter. `arranged` exchanges any number, which deals a
hand that uniform play needs and no small seed gives. `bent_game` registers a
corpus game with one edit to its text, the planted rule fault a pairing
proves its walk reddens under.

Contract:
- Assumes: the game's first draw is the shuffle that orders its whole deck.
- Establishes: `world` reads where every card lies at the first decision of a
  `(seed, script)`, and `world_at` at the decision a state waits on;
  `arranged` returns a Draw Script whose deal is the one it was given with
  the named cards replaced, and no card moved but those and the ones they
  displace, and refuses any other result; `exchanged` is its two-card form.
  Held by: Derived and Pinned, the assertion in `arranged`, which reads the
  deal it built.
- Establishes: `bent_game` registers a game whose text differs from the
  corpus game's by the one edit named. Held by: Derived and Pinned, its
  assertion that the text to replace occurs exactly once.
- Illegal after: handing the walker a state whose deal was not read back,
  held by Derived and Pinned: `opened` is the one constructor and takes the
  script `arranged` checked.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from itertools import combinations
from pathlib import Path
import random
from typing import Any

from cardlang.openspiel.game import register_game_file
from cardlang.openspiel.replay import DecisionNode, Drawn, Moment, TerminalNode, run
from cardlang.runtime.chance import Outcome

Place = tuple[str, int | str | None]
World = dict[Place, tuple[str, ...]]


def world(path: str, seed: int, script: tuple[Outcome, ...] = ()) -> World:
    """Every zone's cards, in order, at the first decision of the deal."""
    return _cards(run(path, seed, (), script=script))


def world_at(state: Any) -> World:
    """Every zone's cards, in order, at the decision a state of our
    registered game waits on; none of a game that has ended."""
    return _cards(state._run())


def _cards(node: DecisionNode | TerminalNode) -> World:
    if isinstance(node, TerminalNode):
        return {}
    zones = node.rs.zones
    found: World = {
        (name, None): tuple(str(card) for card in zone.cards)
        for name, zone in zones.singles.items()
    }
    for family, members in zones.families.items():
        for key, zone in members.items():
            found[(family, key)] = tuple(str(card) for card in zone.cards)
    return found


def shuffled(
    path: str, seed: int, script: tuple[Outcome, ...] = ()
) -> tuple[tuple[str, ...], Outcome]:
    """The deck as the deal's first shuffle met it, and the permutation the
    shuffle made of it."""
    draws: list[Any] = []

    def listen(moment: Moment) -> None:
        if isinstance(moment, Drawn):
            draws.append(moment.draw)

    run(path, seed, (), listen=listen, script=script)
    first = draws[0]
    assert first.kind == "shuffle", f"{path} draws a {first.kind} first"
    before = tuple(str(card) for card in first.before)
    after = [str(card) for card in first.after]
    assert len(set(before)) == len(before), f"{path} shuffles two cards of one name"
    return before, tuple(before.index(card) for card in after)


def exchanged(
    path: str, seed: int, one: str, other: str, script: tuple[Outcome, ...] = ()
) -> tuple[Outcome, ...]:
    """The Draw Script that deals the deal `(seed, script)` with `one` and
    `other` exchanged and every other card where that deal puts it."""
    return arranged(path, seed, {one: other, other: one}, script)


def arranged(
    path: str, seed: int, wanted: Mapping[str, str], script: tuple[Outcome, ...] = ()
) -> tuple[Outcome, ...]:
    """The Draw Script that deals the deal `(seed, script)` with each card of
    `wanted` replaced by the card it names, the cards so displaced taking the
    places left open, and every other card where that deal puts it."""
    assert len(set(wanted.values())) == len(wanted), f"{wanted} wants one card twice"
    displaced = sorted(set(wanted.values()) - set(wanted))
    opened_up = sorted(set(wanted) - set(wanted.values()))
    trade = {**wanted, **dict(zip(displaced, opened_up, strict=True))}
    before, outcome = shuffled(path, seed, script)
    swap = {before.index(card): before.index(new) for card, new in trade.items()}
    dealt = (tuple(swap.get(position, position) for position in outcome),)
    want = {
        place: tuple(trade.get(card, card) for card in cards)
        for place, cards in world(path, seed, script).items()
    }
    got = world(path, seed, dealt)
    assert got == want, f"exchanging {trade} under seed {seed} dealt {got}"
    return dealt


def opened(game: Any, seed: int, script: tuple[Outcome, ...]) -> Any:
    """A state of our registered game at the deal `(seed, script)` names."""
    state = game.new_initial_state()
    state.apply_action(seed)
    state._script = script
    return state


def alike(
    path: str,
    seed: int,
    hidden: Collection[Place],
    chooser: random.Random,
    unlike: Callable[[str, str], bool] = lambda one, other: True,
    script: tuple[Outcome, ...] = (),
) -> tuple[Outcome, ...]:
    """A Draw Script for the deal `(seed, script)` with two cards exchanged
    between two of the `hidden` places, both chosen by `chooser` among the
    pairs `unlike` admits: a deal that a seat who sees none of those places
    cannot tell from it."""
    held = world(path, seed, script)
    pairs = [
        (one, other)
        for first, second in combinations(sorted(hidden, key=str), 2)
        for one in held[first]
        for other in held[second]
        if unlike(one, other)
    ]
    return exchanged(path, seed, *chooser.choice(pairs), script)


def bent_game(folder: Path, path: str, stem: str, old: str, new: str) -> str:
    """Register the game at `path` with `old` replaced by `new`, as `stem`;
    the short name it loads under."""
    text = Path(path).read_text()
    assert text.count(old) == 1, f"{old!r} occurs {text.count(old)} times in {path}"
    bent = folder / f"{stem}.cardlang"
    bent.write_text(text.replace(old, new))
    return register_game_file(bent)
