"""What a sampled native differential builds on our side of the pairing:
deals no seed gives, and games bent by one rule.

Our registered OpenSpiel game deals by its seed alone, so two deals a seat
cannot tell apart are never both a seed's. `exchanged` builds the second one:
the seed's own shuffle with two cards exchanged, held as a Draw Script
(`cardlang.runtime.chance.ScriptedRandom`), which is how a world that no seed
deals exists in the adapter. `bent_game` registers a corpus game with one
edit to its text, the planted rule fault a pairing proves its walk reddens
under.

Contract:
- Assumes: the game's first draw is the shuffle that orders its whole deck.
- Establishes: `world` reads where every card lies at the first decision of a
  `(seed, script)`; `exchanged` returns a Draw Script whose deal is the
  seed's with exactly the two named cards exchanged, and refuses any other
  result. Held by: Derived and Pinned, the assertion in `exchanged`, which
  reads the deal it built.
- Establishes: `bent_game` registers a game whose text differs from the
  corpus game's by the one edit named. Held by: Derived and Pinned, its
  assertion that the text to replace occurs exactly once.
- Illegal after: handing the walker a state whose deal was not read back,
  held by Derived and Pinned: `opened` is the one constructor and takes the
  script `exchanged` checked.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from itertools import combinations
from pathlib import Path
import random
from typing import Any

from cardlang.openspiel.game import register_game_file
from cardlang.openspiel.replay import DecisionNode, Drawn, Moment, run
from cardlang.runtime.chance import Outcome

Place = tuple[str, int | str | None]
World = dict[Place, tuple[str, ...]]


def world(path: str, seed: int, script: tuple[Outcome, ...] = ()) -> World:
    """Every zone's cards, in order, at the first decision of the deal."""
    root = run(path, seed, (), script=script)
    assert isinstance(root, DecisionNode)
    zones = root.rs.zones
    found: World = {
        (name, None): tuple(str(card) for card in zone.cards)
        for name, zone in zones.singles.items()
    }
    for family, members in zones.families.items():
        for key, zone in members.items():
            found[(family, key)] = tuple(str(card) for card in zone.cards)
    return found


def shuffled(path: str, seed: int) -> tuple[tuple[str, ...], Outcome]:
    """The deck as the seed's first shuffle met it, and the permutation the
    shuffle made of it."""
    draws: list[Any] = []

    def listen(moment: Moment) -> None:
        if isinstance(moment, Drawn):
            draws.append(moment.draw)

    run(path, seed, (), listen=listen)
    first = draws[0]
    assert first.kind == "shuffle", f"{path} draws a {first.kind} first"
    before = tuple(str(card) for card in first.before)
    after = [str(card) for card in first.after]
    assert len(set(before)) == len(before), f"{path} shuffles two cards of one name"
    return before, tuple(before.index(card) for card in after)


def exchanged(path: str, seed: int, one: str, other: str) -> tuple[Outcome, ...]:
    """The Draw Script that deals `seed`'s deal with `one` and `other`
    exchanged and every other card where the seed puts it."""
    before, outcome = shuffled(path, seed)
    swap = {before.index(one): before.index(other), before.index(other): before.index(one)}
    script = (tuple(swap.get(position, position) for position in outcome),)
    trade = {one: other, other: one}
    want = {
        place: tuple(trade.get(card, card) for card in cards)
        for place, cards in world(path, seed).items()
    }
    got = world(path, seed, script)
    assert got == want, f"exchanging {one} and {other} under seed {seed} dealt {got}"
    return script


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
) -> tuple[Outcome, ...]:
    """A Draw Script for `seed`'s deal with two cards exchanged between two of
    the `hidden` places, both chosen by `chooser` among the pairs `unlike`
    admits: a deal that a seat who sees none of those places cannot tell from
    the seed's."""
    held = world(path, seed)
    pairs = [
        (one, other)
        for first, second in combinations(sorted(hidden, key=str), 2)
        for one in held[first]
        for other in held[second]
        if unlike(one, other)
    ]
    return exchanged(path, seed, *chooser.choice(pairs))


def bent_game(folder: Path, path: str, stem: str, old: str, new: str) -> str:
    """Register the game at `path` with `old` replaced by `new`, as `stem`;
    the short name it loads under."""
    text = Path(path).read_text()
    assert text.count(old) == 1, f"{old!r} occurs {text.count(old)} times in {path}"
    bent = folder / f"{stem}.cardlang"
    bent.write_text(text.replace(old, new))
    return register_game_file(bent)
