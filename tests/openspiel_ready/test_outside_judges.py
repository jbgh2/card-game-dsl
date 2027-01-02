"""What judges each game from outside: the Outside Judge every `GameSpec`
declares, held to OpenSpiel's registry and to the test modules that compare.

Completeness ledger:
- property:  every corpus game says what judges it from outside, and what it
             says is checked: a compared game is walked against the native
             game it names, an uncompared one names its native game, the
             difference and an issue, and a game OpenSpiel also plays cannot
             say that no native game does.
- domain:    the corpus games crossed with the games compiled into OpenSpiel,
             both ways: each corpus game to its arm, and each native game to
             the corpus game that declares it or to a row of `NO_COUNTERPART`.
             A pairing is a `tests/test_differential_*.py`, so the rules
             differentials of Skat and Tichu are outside: each compares a game
             with a second implementation in this repo, and loads no native
             game. Games OpenSpiel registers from Python are outside too:
             which of them exist depends on what a process has imported.
- registry:  the corpus is `REGISTERED_GAMES`; the native games are
             `pyspiel.registered_games()` in a fresh interpreter, because this
             process registers the corpus beside them; the pairings are the
             glob, and the native game of each is read from its syntax tree.
             One spec per game:
             tests/openspiel_ready/test_coverage.py::test_every_registered_game_has_a_proof_module
- held by:   Unrepresentable for the choice: `GameSpec.outside_judge` is a
             closed union with no default. Derived and Pinned for what an arm
             names, since a native game, a test module and an issue are facts
             outside the type checker's sight.
- does not prove: that a judgment is right. A green says that a named native
             game exists, not which of its parameters make it the corpus game,
             nor that the difference written is the whole difference, nor that
             a row of `NO_COUNTERPART` was read well. A new corpus game that
             takes `NoNative` is caught by name, its own against each native
             game's names and `PLAYED_AS`; under a name neither holds it
             passes. That an issue is open, or owns the comparison, needs the
             network, so only its form is checked. That a pairing's load of its
             native game runs, rather than sits in code nothing calls, is the
             pairing's own suite.
- red under: each pin's docstring names its plant.
"""

from __future__ import annotations

import ast
import importlib
import json
import re
import subprocess
import sys
from functools import cache
from pathlib import Path
from typing import assert_never

import pytest

from .harness import REGISTERED_GAMES, Compared, GameSpec, NoNative, Uncompared

ROOT = Path(__file__).resolve().parents[2]

# Native games no corpus game plays, under what they are instead. With the
# declared ones they are the whole registry, so a native game OpenSpiel gains
# is read by someone before this file is green again. Adding a corpus game that
# one of these plays moves it out of here and into that game's declaration.
NO_COUNTERPART: dict[str, tuple[str, ...]] = {
    "a card or dice game the corpus does not hold": (
        "blackjack", "crazy_eights", "dou_dizhu", "euchre", "hanabi",
        "liars_dice", "liars_dice_ir", "pig", "tarok", "tiny_hanabi", "yacht",
    ),
    "a miniature, a part, a run or a generalization of a game declared by its own name": (
        "bridge_uncontested_bidding", "mnk", "repeated_leduc_poker",
        "tiny_bridge_2p", "tiny_bridge_4p",
    ),
    "another game on the board of one the corpus holds": (
        "dark_hex", "dark_hex_ir", "latent_ttt", "phantom_ttt",
        "phantom_ttt_ir", "ultimate_tic_tac_toe",
    ),
    "a board game the corpus does not hold": (
        "amazons", "antichess", "backgammon", "banqi", "battleship", "chess",
        "chinese_checkers", "clobber", "connect_four", "crazyhouse",
        "cursor_go", "dark_chess", "dots_and_boxes", "einstein_wurfelt_nicht",
        "go", "gomoku", "havannah", "hive", "kriegspiel", "lines_of_action",
        "maedn", "mancala", "nim", "oshi_zumo", "othello", "oware", "pentago",
        "phantom_go", "quoridor", "rbc", "shogi", "twixt", "xiangqi", "y",
    ),
    "a puzzle, a video game or a grid world": (
        "2048", "capture_the_flag", "catch", "cliff_walking", "coin_game",
        "coop_box_pushing", "crossword", "deep_sea", "laser_tag",
        "markov_soccer", "morpion_solitaire", "pathfinding", "snake",
        "stones_and_gems",
    ),
    "a matrix, auction, bargaining, signaling or mean-field model": (
        "bargaining", "blotto", "colored_trails", "coordinated_mp",
        "first_sealed_auction", "lewis_signaling", "matching_pennies_3p",
        "matrix_bos", "matrix_brps", "matrix_cd", "matrix_coordination",
        "matrix_mp", "matrix_pd", "matrix_rps", "matrix_rpsw", "matrix_sh",
        "matrix_shapleys_game", "mfg_crowd_modelling",
        "mfg_crowd_modelling_2d", "mfg_dynamic_routing", "mfg_garnet",
        "negotiation", "sheriff", "social_deduction", "trade_comm",
    ),
    "a wrapper around another game, or a loader of one from a file": (
        "add_noise", "cached_tree", "coop_to_1p", "efg_game", "misere",
        "nfg_game", "normal_form_extensive_game", "repeated_game",
        "restricted_nash_response", "start_at", "turn_based_simultaneous_game",
        "zerosum",
    ),
}

# What a native game is played under where neither its registered name nor its
# long name says so: the names a corpus game of it would arrive by.
PLAYED_AS: dict[str, tuple[str, ...]] = {
    "blackjack": ("twenty_one",),
    "checkers": ("draughts",),
    "crazy_eights": ("eights", "mau_mau", "switch"),
    "dou_dizhu": ("doudizhu", "fight_the_landlord", "landlord"),
    "goofspiel": ("gops",),
    "liars_dice": ("perudo", "dudo"),
    "maedn": ("ludo",),
    "mancala": ("kalah",),
    "nine_mens_morris": ("morris", "merels", "mill"),
    "othello": ("reversi",),
    "repeated_poker": ("holdem", "hold_em"),
    "solitaire": ("klondike", "patience"),
    "tic_tac_toe": ("noughts_and_crosses",),
    "universal_poker": ("holdem", "hold_em"),
}


@cache
def _native_games() -> dict[str, str]:
    """Each game compiled into OpenSpiel, by registered name, with its long
    name."""
    script = (
        "import json, pyspiel; "
        "print(json.dumps({g.short_name: g.long_name for g in pyspiel.registered_games()}))"
    )
    out = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    ).stdout
    games: dict[str, str] = json.loads(out)
    return games


def _spec(short_name: str) -> GameSpec:
    mod = importlib.import_module(
        ".test_" + short_name.removeprefix("cardlang_"), package=__package__
    )
    spec: GameSpec = mod.TestReadiness.spec
    return spec


SPECS: list[GameSpec] = [_spec(short) for short, _ in REGISTERED_GAMES]
PAIRINGS: list[str] = sorted(
    str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("test_differential_*.py")
)


def _id(spec: GameSpec) -> str:
    return spec.short_name.removeprefix("cardlang_")


def _declared_natives() -> set[str]:
    return {
        s.outside_judge.native
        for s in SPECS
        if not isinstance(s.outside_judge, NoNative)
    }


def _native_games_loaded(source: str) -> set[str]:
    """The native games a module loads: the first argument of each
    `load_game(...)`, written there or bound to a module-level name, its
    parameters dropped. Any other argument is passed over, so a pairing that
    hides its native game fails the pins that look for it."""
    tree = ast.parse(source)
    bound = {
        target.id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    loaded: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if called != "load_game":
            continue
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            loaded.add(arg.value.split("(")[0])
        elif isinstance(arg, ast.Name) and arg.id in bound:
            loaded.add(bound[arg.id].split("(")[0])
    return loaded & set(_native_games())


def _names_our_game(source: str, spec: GameSpec) -> bool:
    strings = {
        n.value
        for n in ast.walk(ast.parse(source))
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }
    return not strings.isdisjoint({spec.short_name, spec.filename})


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("'", "")).strip("_")


def _namesakes(stem: str) -> set[str]:
    """The native games one of whose names stands, as whole words, in a corpus
    game's stem. It over-refuses on purpose: a game that shares only a word
    with a native one is matched too, and its author reads the native game."""
    return {
        native
        for native, long_name in _native_games().items()
        for name in (native, _slug(long_name), *PLAYED_AS.get(native, ()))
        if f"_{name}_" in f"_{stem}_"
    }


@pytest.mark.parametrize("spec", SPECS, ids=_id)
def test_a_declaration_names_what_exists(spec: GameSpec) -> None:
    """red under (executed and reverted), one plant per branch: Hearts
    compared with `heartz`; Hearts compared in
    `tests/test_differential_heart.py`; Hearts compared in
    `tests/test_differential_oh_hell.py`; Scopa compared with `hearts` in
    Hearts' pairing; Spades uncompared with `spadez`; Spades' difference emptied; Spades' issue `#1188` without
    the word; Scopa's reason emptied; Klondike declared `NoNative`."""
    judge = spec.outside_judge
    match judge:
        case Compared(native, module):
            assert native in _native_games(), f"OpenSpiel has no game {native!r}"
            assert module in PAIRINGS, f"{module} is not a pairing: {PAIRINGS}"
            source = (ROOT / module).read_text()
            loaded = _native_games_loaded(source)
            assert native in loaded, (
                f"{module} does not load {native!r}; it loads {sorted(loaded)}"
            )
            assert _names_our_game(source, spec), (
                f"{module} never names {spec.short_name} or {spec.filename}"
            )
        case Uncompared(native, difference, issue):
            assert native in _native_games(), f"OpenSpiel has no game {native!r}"
            assert difference.strip(), f"{native} is uncompared with no difference named"
            assert re.fullmatch(r"issue #[1-9][0-9]*", issue), (
                f"{issue!r} is not a citation of the form `issue #N`: name the "
                f"issue that owns the comparison with {native}"
            )
        case NoNative(reason):
            assert reason.strip(), "no native game, and no reason"
            namesakes = _namesakes(_id(spec))
            assert not namesakes, (
                f"declared to have no native game, and OpenSpiel has "
                f"{sorted(namesakes)} under its name. A native game that plays "
                f"a variant is the `Uncompared` arm, its difference named"
            )
        case _:
            assert_never(judge)


@pytest.mark.parametrize("module", PAIRINGS)
def test_every_pairing_is_the_one_a_proof_module_declares(module: str) -> None:
    """red under (executed and reverted): Hex's declaration turned into an
    `Uncompared` one with its issue cited."""
    loaded = _native_games_loaded((ROOT / module).read_text())
    assert loaded, f"{module} loads no native game this module can read"
    declared = {
        s.outside_judge.native
        for s in SPECS
        if isinstance(s.outside_judge, Compared) and s.outside_judge.module == module
    }
    assert declared == loaded, (
        f"{module} loads {sorted(loaded)}, and the proof modules that name it "
        f"declare {sorted(declared)}"
    )


def test_every_native_game_is_declared_or_has_no_counterpart() -> None:
    """red under (executed and reverted), one plant per branch: Klondike
    declared `NoNative`, which leaves `solitaire` read by nobody; `othello`
    taken out of its row; `hearts`
    added to a row; `euchre` written in two rows; a row naming `eucher`."""
    rows = [name for names in NO_COUNTERPART.values() for name in names]
    repeated = sorted({name for name in rows if rows.count(name) > 1})
    assert not repeated, f"in two rows of NO_COUNTERPART: {repeated}"
    declared = _declared_natives()
    both = sorted(declared & set(rows))
    assert not both, f"declared by a proof module and said to have no counterpart: {both}"
    native = set(_native_games())
    unread = sorted(native - declared - set(rows))
    assert not unread, (
        f"native games nobody has read against the corpus: {unread}. Declare "
        f"each in the proof module of the game it plays, or give it a row"
    )
    unknown = sorted((set(rows) | set(PLAYED_AS)) - native)
    assert not unknown, f"OpenSpiel has no such game: {unknown}"


@pytest.mark.parametrize(
    ("stem", "native"),
    [
        ("euchre", {"euchre"}),
        ("two_handed_euchre", {"euchre"}),
        ("klondike_draw_three", {"solitaire"}),
        ("holdem_four_handed", {"repeated_poker", "universal_poker"}),
        ("mensch_aergere_dich_nicht", {"maedn"}),
        ("mau_mau", {"crazy_eights"}),
        ("french_tarot", set()),
        ("five_hundred", set()),
    ],
)
def test_a_corpus_game_is_matched_by_the_names_it_arrives_under(
    stem: str, native: set[str]
) -> None:
    """The names a `NoNative` arm is refused for, on games the corpus does not
    hold, since no declaration in a green tree reaches the refusal.

    red under (executed and reverted): `PLAYED_AS` emptied; the long name
    dropped from `_namesakes`; the match made on the whole stem."""
    assert _namesakes(stem) == native
