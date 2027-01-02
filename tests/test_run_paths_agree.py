"""The path a game is run by does not change the game.

One line of every corpus game is played directly and unobserved, and every
other way the package runs a game (`RunPath`) is given the same deal and the
same picks. Each must ask the same seats, over the same offers, and end the
same way.

Completeness ledger (decisions.md "Closed-domain completeness"):

property:        on one line, every `RunPath` makes the decisions the direct
                 unobserved run makes, each the same decider, the same offered
                 action ids and the same pick, and ends with the same returns
                 by the same kind of ending; a path that hands back the
                 driver's `GameResult` hands back an equal one.
domain:          every corpus game at each seed of `SEEDS`, under its
                 reference policy or else a uniform draw, and one line its
                 `max_length` cuts inside a call for several picks
                 (`CUT_LINE`), crossed with every `RunPath`. The direct
                 unobserved run is the hub: two paths agree because each
                 equals it on the same line. The paths in `ONE_GENERATOR` draw
                 picks and deals from one generator, so their hub is the
                 direct run that does the same, and they meet the other paths
                 at no line. A path that answers from part of a history is
                 compared at the picks `_compared` names, and at the end.
                 For a Chance-Free Game the Draw Script is empty, as it is in
                 every world resampled from one.
registry:        games: `cardlang.openspiel.registry.GAMES`; policies:
                 `tests.playout_policy.REFERENCE_POLICIES`; paths: `RunPath`,
                 and the sites in `cardlang/` that start a run, `SITES`;
                 what each seat is told along a line:
                 `tests/test_route_agreement.py`, `tests/test_paused_runs.py`,
                 `tests/test_live_line.py`; the climbing engine's memo switch:
                 `tests/test_declared_engine.py`.
held by:         Unrepresentable for a path with no runner: `_trace` matches
                 `RunPath` to `assert_never`. Derived and Pinned for a new site
                 that starts a run: the engine has no defining site for the set
                 of run paths, so the sites are scraped from its text.
                 Born-Green Pin for the agreement, a fact about runs.
does not prove:  that the decisions are right, since a fault in the interpreter
                 moves every path alike; that `RunPath` is the whole set: a
                 caller outside `cardlang/`, a new argument of an existing
                 entry, or a switch inside the interpreter reaches no scrape
                 here; agreement in what a seat is shown, which the modules
                 under `registry:` hold at the positions they sample; anything
                 about a line no cell plays.

red under: each fault below, planted in the code under guard, fails cells of
exactly the paths it names.
  `observe.state_delta` adding one to a score of an observed run: `OBSERVED`,
    `LISTENED`, `DEMO` and every path through `replay`.
  `driver.play_game` counting one more hand when `observed` is set: `OBSERVED`
    and `DEMO`, by the `GameResult`.
  The `on_first_decision` hook handing the Chooser its candidates reversed:
    `LISTENED` and `DEMO`.
  `driver.play_game` building its default Chooser on a generator of its own:
    `DEFAULT`.
  `cli._demo` walking a call's picks in reverse: `DEMO`.
  `chooser.sequential_decisions` handing `decide` the pool without its last
    candidate: every path that walks a call.
  `chooser.sequential_decisions` asking before it admits the pick: every
    path that walks a call, on `CUT_LINE`, which `DEMO` does not play.
  `replay.ReplayChooser` recording an offer without its last action id:
    `REPLAYED` and `SCRIPTED`, by the offer.
  `replay.run` paying seat 0 one more, or reporting every end as the rules':
    every path through `replay.run`, the second on `CUT_LINE`.
  `ScriptedRandom.shuffle` reading a scripted outcome backwards: `SCRIPTED`,
    `CONSTRUCTED` and `PAUSED_SCRIPTED`.
  `ScriptedRandom.outcome_for` ignoring `construct`: `CONSTRUCTED`.
  `LiveLine.play` dealing from the next seed: `LIVE` and `RESUMED`.
  `ReplayChooser` keeping no decider for a recorded pick: `RESUMED`.
  `ReplayedRun.resume` dropping its pick: `PAUSED_REPLAYED`.
  `ThreadedRun` naming the next seat: `PAUSED_SCRIPTED` and `ADAPTER`.
  `CardlangState.current_player` naming the next seat: `ADAPTER`.
  A function in `cardlang/play/session.py` making a `LiveLine`:
    `test_every_site_that_starts_a_run_has_a_path`.
  `paused.IMPLEMENTATION` set to `ReplayedRun`:
    `test_every_paused_run_implementation_has_a_path`.
  Pinochle's `max_length` three higher: `test_the_cut_line_is_cut_inside_a_call`.
"""

from __future__ import annotations

import ast
import enum
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, assert_never

import pytest

import cardlang
from cardlang import cli
from cardlang.openspiel import paused, replay
from cardlang.openspiel.infostate import SeatView
from cardlang.openspiel.registry import _GAMES_DIR, GAMES
from cardlang.runtime import driver
from cardlang.runtime.chance import Outcome
from cardlang.runtime.chooser import random_chooser, sequential_decisions
from cardlang.runtime.driver import EndedBy, GameResult, play_game
from cardlang.runtime.state import Chooser
from tests.playout_policy import reference_policy_for

SEEDS = (0, 1)

# Under the uniform draw `_policy` gives it, this line reaches its bound partway
# through a call for several picks (`test_the_cut_line_is_cut_inside_a_call`).
CUT_LINE = ("cardlang_pinochle", 1)


class RunPath(enum.Enum):
    """Every way the package runs a game, beside the hub."""

    OBSERVED = "played directly, observed"
    LISTENED = "played directly, every listener attached"
    WALKED = "played directly, each call walked one pick at a time"
    DEFAULT = "played directly, no Chooser given"
    DEMO = "played by the demo command"
    REPLAYED = "replayed from a history"
    SCRIPTED = "replayed under a Draw Script"
    CONSTRUCTED = "every draw and pick answered as it comes"
    LIVE = "played live by Seat Policies"
    RESUMED = "played live from a recorded history"
    PAUSED_REPLAYED = "a Paused Run held as its history"
    PAUSED_SCRIPTED = "a Paused Run held on its thread, under a Draw Script"
    ADAPTER = "driven through the OpenSpiel adapter"


ONE_GENERATOR = frozenset({RunPath.DEFAULT, RunPath.DEMO})


@dataclass(frozen=True)
class Decision:
    decider: int
    offered: tuple[int, ...]  # action ids, ascending
    pick: int


@dataclass(frozen=True)
class Trace:
    """What one run did: its decisions by pick index, and its end."""

    decisions: Mapping[int, Decision]
    returns: list[float]
    ended_by: EndedBy
    result: GameResult | None  # None where the path hands no `GameResult` back


@dataclass(frozen=True)
class Line:
    path: str
    seed: int
    policy: Callable[[], Chooser]
    hub: Trace
    history: tuple[int, ...]
    straddled: bool  # the bound fell inside a call for several picks

    def at(self, index: int, decider: int) -> int:
        """The line's pick at `index`, for a path that asks as it goes."""
        assert index < len(self.history), (
            f"the run still asks P{decider} after the line's last pick"
        )
        return self.history[index]


def _at_once(path: str, policy: Chooser, made: list[Decision]) -> Chooser:
    """`policy`, recording each call as single picks. The reading is this
    module's own, from the candidates and the answer, so the hub does not lean
    on `chooser.sequential_decisions`, which the walking paths read."""
    _, space = replay.load(path)

    def choose(player: int, candidates: list[Any], count: int) -> list[Any]:
        taken = policy(player, candidates, count)
        pool = [space.encode(c) for c in candidates]
        for pick in taken:
            aid = space.encode(pick)
            made.append(Decision(player, tuple(sorted(set(pool))), aid))
            pool.remove(aid)
        return taken

    return choose


def _one_by_one(
    path: str, decide: Callable[[int, list[Any]], Any], made: list[Decision]
) -> Callable[[int, list[Any]], Any]:
    """`decide`, recording each pick it makes."""
    _, space = replay.load(path)

    def recorded(actor: int, pool: list[Any]) -> Any:
        offered = tuple(sorted({space.encode(c) for c in pool}))
        pick = decide(actor, pool)
        made.append(Decision(actor, offered, space.encode(pick)))
        return pick

    return recorded


def _direct_trace(path: str, made: Sequence[Decision], result: GameResult) -> Trace:
    game, _ = replay.load(path)
    return Trace(
        dict(enumerate(made)),
        replay.returns_for(game, result),
        result.ended_by,
        result,
    )


def _played(path: str, rng: random.Random, policy: Chooser, **arguments: Any) -> tuple[Trace, bool]:
    """`play_game` under a Chooser answering each call at once, and whether
    the bound fell inside a call. Of a call the bound cuts short, the picks
    past the bound are discarded (`chooser.decide`'s Contract); a path that
    walks its calls is never asked for them."""
    game, _ = replay.load(path)
    assert game.max_length is not None
    made: list[Decision] = []
    result = play_game(game, rng, chooser=_at_once(path, policy, made), **arguments)
    trace = _direct_trace(path, made[: game.max_length], result)
    return trace, len(made) > game.max_length


def _policy(short_name: str, seed: int, uniform: bool) -> Chooser:
    """A fresh policy on a generator of its own, so its draws deal nothing."""
    if uniform:
        return random_chooser(random.Random(seed * 7919 + 1))
    rng = random.Random(f"run-paths:{seed}")
    reference: Chooser | None = reference_policy_for(Path(GAMES[short_name]).stem, rng)
    return reference or random_chooser(rng)


def _picks(trace: Trace) -> tuple[int, ...]:
    return tuple(trace.decisions[i].pick for i in range(len(trace.decisions)))


@cache
def _line(short_name: str, seed: int, uniform: bool) -> Line:
    path = str(_GAMES_DIR / GAMES[short_name])

    def policy() -> Chooser:
        return _policy(short_name, seed, uniform)

    hub, straddled = _played(path, random.Random(seed), policy())
    return Line(path, seed, policy, hub, _picks(hub), straddled)


@cache
def _one_generator_line(short_name: str, seed: int) -> Line:
    path = str(_GAMES_DIR / GAMES[short_name])
    rng = random.Random(seed)
    hub, straddled = _played(path, rng, random_chooser(rng))
    return Line(path, seed, lambda: random_chooser(rng), hub, _picks(hub), straddled)


@cache
def _script(path: str, seed: int, history: tuple[int, ...]) -> tuple[Outcome, ...]:
    """The outcome of every draw the line makes, as positions in its input."""
    script: list[Outcome] = []

    def listen(moment: replay.Moment) -> None:
        if isinstance(moment, replay.Drawn):
            free = list(enumerate(moment.draw.before))
            outcome: list[int] = []
            for item in moment.draw.after:
                at = next(k for k, (_, held) in enumerate(free) if held == item)
                outcome.append(free.pop(at)[0])
            script.append(tuple(outcome))

    replay.run(path, seed, history, listen=listen)
    return tuple(script)


# ---------------------------------------------------------------------------
# One runner per path.
# ---------------------------------------------------------------------------


def _ended(decisions: Mapping[int, Decision], end: paused.Node | replay.LiveEnd) -> Trace:
    assert not isinstance(end, replay.DecisionNode), (
        f"the run still asks P{end.player} after the line's last pick"
    )
    return Trace(decisions, end.returns, end.ended_by, None)


def _walked(line: Line) -> Trace:
    game, _ = replay.load(line.path)
    policy, made = line.policy(), list[Decision]()

    def choose(player: int, candidates: list[Any], count: int) -> list[Any]:
        taken = iter(policy(player, candidates, count))
        decide = _one_by_one(line.path, lambda _actor, _pool: next(taken), made)
        return sequential_decisions(player, candidates, count, decide)

    return _direct_trace(line.path, made, play_game(game, random.Random(line.seed), chooser=choose))


def _default(line: Line) -> Trace:
    """The Chooser `play_game` builds for itself, recorded where it is built."""
    game, _ = replay.load(line.path)
    made: list[Decision] = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            driver, "random_chooser", lambda rng: _at_once(line.path, random_chooser(rng), made)
        )
        result = play_game(game, random.Random(line.seed))
    return _direct_trace(line.path, made[: game.max_length], result)


def _demo(line: Line) -> Trace:
    """The command itself, its own walk recorded at the one call it makes of
    `sequential_decisions` and its result where `play_game` returns it."""
    made: list[Decision] = []
    results: list[GameResult] = []

    def walk(player: int, candidates: list[Any], count: int, decide: Any) -> list[Any]:
        return sequential_decisions(player, candidates, count, _one_by_one(line.path, decide, made))

    def play(*args: Any, **kwargs: Any) -> GameResult:
        results.append(play_game(*args, **kwargs))
        return results[-1]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cli, "sequential_decisions", walk)
        patch.setattr(cli, "play_game", play)
        status = cli.main(["demo", line.path, "--seed", str(line.seed)])
    assert len(results) == 1, f"demo exited {status} having finished {len(results)} games"
    return _direct_trace(line.path, made, results[0])


def _replayed(line: Line, seed: int, script: tuple[Outcome, ...]) -> Trace:
    picks: list[replay.RecordedPick] = []
    end = replay.run(line.path, seed, line.history, picks=picks, script=script)
    asked = zip(picks, line.history, strict=True)
    return _ended(
        {i: Decision(p.decider, p.legal, aid) for i, (p, aid) in enumerate(asked)}, end
    )


def _constructed(line: Line) -> Trace:
    script = _script(line.path, line.seed, line.history)
    made: list[Decision] = []

    def beyond(decider: int, legal: list[int]) -> int:
        made.append(Decision(decider, tuple(legal), line.at(len(made), decider)))
        return made[-1].pick

    end = replay.run(
        line.path,
        line.seed + 1,
        (),
        listen=lambda _moment: None,
        construct=(lambda index, _kind, _items: script[index]) if script else None,
        beyond=beyond,
    )
    return _ended(dict(enumerate(made)), end)


def _live(line: Line, recorded: int) -> Trace:
    """A Live Line holding the first `recorded` picks, the rest asked of Seat
    Policies that answer as the line did."""
    live = replay.LiveLine(line.path, line.seed, line.history[:recorded])
    decisions: dict[int, Decision] = {}

    def seated(seat: int) -> Callable[[SeatView, Sequence[int]], int]:
        def answer(_view: SeatView, legal: Sequence[int]) -> int:
            at = len(live.history)
            decisions[at] = Decision(seat, tuple(legal), line.at(at, seat))
            return decisions[at].pick

        return answer

    game, _ = replay.load(line.path)
    end = live.play({seat: seated(seat) for seat in range(game.players.count)})
    hub = line.hub.decisions
    assert live.deciders == [hub[i].decider for i in range(len(hub))]
    return _ended(decisions, end)


def _asked(node: paused.Node, pick: int) -> Decision:
    assert isinstance(node, replay.DecisionNode), f"the run ended where the line picks {pick}"
    return Decision(node.player, tuple(node.legal), pick)


def _paused_replayed(line: Line) -> Trace:
    """Held at each cut and resumed by one pick: the last cut reaches the end."""
    decisions: dict[int, Decision] = {}
    node: paused.Node | None = None
    for cut in _cuts(len(line.history)):
        run = paused.ReplayedRun((line.path, line.seed, ()), line.history[:cut])
        decisions[cut] = _asked(run.start(), line.history[cut])
        node = run.resume(line.history[cut])
        if cut + 1 < len(line.history):
            decisions[cut + 1] = _asked(node, line.history[cut + 1])
    assert node is not None
    return _ended(decisions, node)


def _paused_scripted(line: Line) -> Trace:
    script = _script(line.path, line.seed, line.history)
    run = paused.ThreadedRun((line.path, line.seed + 1, script), ())
    decisions: dict[int, Decision] = {}
    try:
        node = run.start()
        for at, pick in enumerate(line.history):
            decisions[at] = _asked(node, pick)
            node = run.resume(pick)
    finally:
        run.close()
    return _ended(decisions, node)


def _adapter(line: Line) -> Trace:
    pyspiel = pytest.importorskip("pyspiel")
    from cardlang.openspiel.game import register_game_file

    state = pyspiel.load_game(register_game_file(line.path)).new_initial_state()
    decisions: dict[int, Decision] = {}
    try:
        if state.is_chance_node():
            state.apply_action(line.seed)
        for at, pick in enumerate(line.history):
            assert not state.is_terminal(), f"the state ended where the line makes pick {at}"
            decisions[at] = Decision(state.current_player(), tuple(state.legal_actions()), pick)
            state.apply_action(pick)
        assert state.is_terminal(), "the state still asks after the line's last pick"
        return Trace(decisions, state.returns(), EndedBy(state.ended_by()), None)
    finally:
        paused.clear()


def _trace(path: RunPath, line: Line) -> Trace:
    match path:
        case RunPath.OBSERVED:
            return _played(line.path, random.Random(line.seed), line.policy(), observed=True)[0]
        case RunPath.LISTENED:
            return _played(
                line.path,
                random.Random(line.seed),
                line.policy(),
                tracer=lambda _event, _data: None,
                observer=lambda _seat, _event: None,
                on_first_decision=lambda _world: None,
            )[0]
        case RunPath.WALKED:
            return _walked(line)
        case RunPath.DEFAULT:
            return _default(line)
        case RunPath.DEMO:
            return _demo(line)
        case RunPath.REPLAYED:
            return _replayed(line, line.seed, ())
        case RunPath.SCRIPTED:
            # Another seed, so only the Draw Script can deal the line.
            return _replayed(line, line.seed + 1, _script(line.path, line.seed, line.history))
        case RunPath.CONSTRUCTED:
            return _constructed(line)
        case RunPath.LIVE:
            return _live(line, 0)
        case RunPath.RESUMED:
            return _live(line, len(line.history) // 2)
        case RunPath.PAUSED_REPLAYED:
            return _paused_replayed(line)
        case RunPath.PAUSED_SCRIPTED:
            return _paused_scripted(line)
        case RunPath.ADAPTER:
            return _adapter(line)
        case _ as unreachable:
            assert_never(unreachable)


def _cuts(picks: int) -> list[int]:
    return sorted({0, picks // 2, picks - 1})


def _compared(path: RunPath, picks: int) -> set[int]:
    """The picks a path's trace must hold: all of them, except where the path
    replays its history at every resume, or takes part of it as recorded."""
    if path is RunPath.PAUSED_REPLAYED:
        return {at for cut in _cuts(picks) for at in (cut, cut + 1) if at < picks}
    if path is RunPath.RESUMED:
        return set(range(picks // 2, picks))
    return set(range(picks))


# ---------------------------------------------------------------------------
# The grid.
# ---------------------------------------------------------------------------


def _check(path: RunPath, line: Line) -> None:
    where = f"{Path(line.path).stem} seed {line.seed}, {path.value}"
    hub, trace = line.hub, _trace(path, line)
    assert hub.decisions, f"{where}: the line makes no decision, so it compares none"
    for at in sorted(trace.decisions):
        assert trace.decisions[at] == hub.decisions.get(at), (
            f"{where}: pick {at} is {trace.decisions[at]}, "
            f"played directly {hub.decisions.get(at)}"
        )
    missing = _compared(path, len(hub.decisions)) - set(trace.decisions)
    assert not missing, f"{where}: {len(missing)} picks never asked, the first {min(missing)}"
    assert (trace.returns, trace.ended_by) == (hub.returns, hub.ended_by), f"{where}: the end"
    if trace.result is not None:
        assert trace.result == hub.result, f"{where}: the GameResult"


# The path varies fastest, so the cells of one line sit together and a worker
# plays its hub once.
@pytest.mark.parametrize("path", RunPath, ids=lambda p: p.name)
@pytest.mark.parametrize(
    "seed", [SEEDS[0], *(pytest.param(s, marks=pytest.mark.slow) for s in SEEDS[1:])]
)
@pytest.mark.parametrize("short_name", sorted(GAMES))
def test_every_path_plays_the_game_the_direct_run_plays(
    path: RunPath, short_name: str, seed: int
) -> None:
    _check(
        path,
        _one_generator_line(short_name, seed)
        if path in ONE_GENERATOR
        else _line(short_name, seed, uniform=False),
    )


@pytest.mark.parametrize(
    "path", [p for p in RunPath if p not in ONE_GENERATOR], ids=lambda p: p.name
)
def test_every_path_stops_where_the_bound_cuts_a_call(path: RunPath) -> None:
    _check(path, _line(*CUT_LINE, uniform=True))


def test_the_cut_line_is_cut_inside_a_call() -> None:
    line = _line(*CUT_LINE, uniform=True)
    assert line.hub.ended_by is EndedBy.LENGTH and line.straddled


# ---------------------------------------------------------------------------
# The path axis against the sites that start a run.
# ---------------------------------------------------------------------------

# What starts or drives a run, by the module that defines it.
ENTRIES: dict[str, frozenset[str]] = {
    "cardlang.runtime.driver": frozenset({"play_game"}),
    "cardlang.openspiel.replay": frozenset({"run", "LiveLine"}),
    "cardlang.openspiel.paused": frozenset({"node", "ReplayedRun", "ThreadedRun", "IMPLEMENTATION"}),
}

# Every site in `cardlang/` that calls one, and the paths that run through it.
_LIVE = frozenset({RunPath.LIVE, RunPath.RESUMED})
SITES: dict[tuple[str, str], frozenset[RunPath]] = {
    ("cardlang.cli._demo", "play_game"): frozenset({RunPath.DEMO}),
    ("cardlang.openspiel.replay.run", "play_game"): frozenset({RunPath.REPLAYED}),
    ("cardlang.openspiel.replay.LiveLine.play", "play_game"): _LIVE,
    ("cardlang.play.session.Session.__init__", "LiveLine"): _LIVE,
    ("cardlang.play.session.Session.run", "LiveLine"): _LIVE,
    ("cardlang.openspiel.resample.entitlement", "run"): frozenset({RunPath.SCRIPTED}),
    ("cardlang.openspiel.resample._evaluate", "run"): frozenset({RunPath.CONSTRUCTED}),
    ("cardlang.openspiel.paused._replay", "run"): frozenset({RunPath.PAUSED_REPLAYED}),
    ("cardlang.openspiel.paused.ThreadedRun.start.body", "run"): frozenset(
        {RunPath.PAUSED_SCRIPTED, RunPath.ADAPTER}
    ),
    ("cardlang.openspiel.paused.RunPool.node", "IMPLEMENTATION"): frozenset({RunPath.ADAPTER}),
    ("cardlang.openspiel.game.CardlangState._run", "node"): frozenset({RunPath.ADAPTER}),
}


def _calls(source: str, module: str) -> set[tuple[str, str]]:
    """(`module.qualname`, entry) for each call of a run entry in `source`."""
    tree = ast.parse(source)
    names = {entry: f"{module}.{entry}" for entry in ENTRIES.get(module, ())}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names[alias.asname or alias.name] = alias.name
    entries = {f"{home}.{name}" for home, held in ENTRIES.items() for name in held}
    found: set[tuple[str, str]] = set()

    def visit(node: ast.AST, scope: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = f"{scope}.{node.name}"
        if isinstance(node, ast.Call):
            head, _, rest = ast.unparse(node.func).partition(".")
            target = names.get(head, head) + (f".{rest}" if rest else "")
            if target in entries:
                found.add((scope, target.rpartition(".")[2]))
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree, module)
    return found


def _sites() -> set[tuple[str, str]]:
    package = Path(cardlang.__file__).parent
    found: set[tuple[str, str]] = set()
    for file in sorted(package.rglob("*.py")):
        module = ".".join(file.relative_to(package.parent).with_suffix("").parts)
        found |= _calls(file.read_text(), module)
    return found


def test_every_site_that_starts_a_run_has_a_path() -> None:
    assert _sites() == set(SITES)
    # The direct paths are a caller's own, and no site in the package is one.
    direct = {RunPath.OBSERVED, RunPath.LISTENED, RunPath.WALKED, RunPath.DEFAULT}
    assert set[RunPath]().union(*SITES.values()) == set(RunPath) - direct


def test_every_paused_run_implementation_has_a_path() -> None:
    assert set(paused.IMPLEMENTATIONS) == {paused.ReplayedRun, paused.ThreadedRun}
    assert paused.IMPLEMENTATION is paused.ThreadedRun, "the adapter's path runs on a thread"
