"""A ranking under `loser:` and a second word or a bracket after a trick
round's winner are refused where they are written, naming the spelling.

Completeness ledger (decisions.md "Closed-domain completeness")
---------------------------------------------------------------
property:        `loser: <lowest|highest> <name>`, bare or indexed, is
                 refused at the clause, naming `winner: <other direction>
                 <name>` and `loser: the player where`; one stray word after
                 a trick round's winner, and a bracketed list after it, are
                 each refused at that word or bracket, naming the one-name
                 rule and the clauses and Trick Order a designer reaches for;
                 and no sentence of the language gains a reading through any
                 of the three twins.
domain:          the `loser` twin: both directions `RANK_DIR` spells, the
                 name bare and indexed, crossed with every game item that
                 may follow the clause and the game's closing brace; and
                 every expression of the language that opens with a
                 direction word, which stays the language's. A name
                 `RESULT_VAR_NAME` excludes (a word a game clause opens with)
                 is outside the twin as it is outside `winner:`, and meets
                 the syntax error. The round twins: both arms, crossed with
                 every clause set the trick round's production derives and
                 with every statement and phase item that may follow a round
                 and the block's closing brace; both arms once in every block
                 that holds statements; and the stray word's kinds -- an
                 unknown name, a winner's name written twice, a statement
                 keyword. `trump` and `early` after the winner are the
                 round's own clauses and stay the language's. The followers
                 and the blocks are crossed pairwise with the arms, never
                 with each other.
registry:        directions: the `RANK_DIR` terminal of `cardlang.parse._parser()`;
                 followers: the compiled alternatives of `game_item`,
                 `statement` and `phase_item`; clause sets: the compiled
                 expansions of `round_stmt`; blocks: the compiled rules
                 holding `statement`; direction-led expressions: the compiled
                 rules opening with `RANK_DIR`. twin census and goldens:
                 tests/test_diagnostic_grammar.py::test_every_diagnostic_twin_is_exercised_by_a_rejection_golden
held by:         Derived and Pinned. Each axis is read from lark's compiled
                 rules and each hand-written sentence table is pinned equal to
                 its axis, so a production the grammar gains is a failing
                 row. The fact is a property of strings under two grammars,
                 which no type holds.
does not prove:  that a file with a second slip beside one of these reports
                 this one first: one refusal is told per failed parse. Nor
                 that the refused name is a score the game declares: the
                 refusal is the parser's and reads no declaration.
"""

from __future__ import annotations

import re
from functools import cache

import pytest
from lark import Lark, Tree
from lark.exceptions import UnexpectedInput

from cardlang import parse as parse_module
from cardlang.diagnostics import DiagnosticError
from cardlang.parse import _parser, parse_text

TWINS = frozenset({"loser_ranked_reject", "round_winner_word_reject", "round_winner_brackets_reject"})

GAME = """\
game G {{
  players: 4
  cards: standard52
  zones {{ deck : Deck  hand[player] : Hand<player>  trick_pile : TrickPile }}
  state {{ total[player] : Integer = 0  leader : Player = 0 }}
  phase play {{
{body}
  }}
{result}
}}
procedure settle() {{
{procedure}
}}
move_type pass {{
  effect {{
{effect}
  }}
}}
"""

ROUND_HEAD = "round play_to_trick from leader over all players source hand into trick_pile"
CORRECT_ROUND = f"{ROUND_HEAD} winner highest_of_led_suit"
QUIET = "shuffle deck"


def game(*, body: str = QUIET, result: str = "  winner: lowest total", procedure: str = QUIET, effect: str = QUIET) -> str:
    return GAME.format(body=body, result=result, procedure=procedure, effect=effect)


# --- the axes, from the compiled grammar ----------------------------------


def _alternatives(origin: str) -> frozenset[str]:
    """The nonterminals `origin` derives directly, one per alternative."""
    return frozenset(
        str(rule.expansion[0].name)
        for rule in _parser().rules
        if str(rule.origin.name) == origin and len(rule.expansion) == 1 and not rule.expansion[0].is_term
    )


def _directions() -> tuple[str, ...]:
    (terminal,) = [t for t in _parser().terminals if t.name == "RANK_DIR"]
    words = re.fullmatch(r"\(\?:(\w+(?:\|\w+)*)\)\(\?!\[A-Za-z0-9_\]\)", terminal.pattern.value)
    assert words is not None, terminal.pattern.value
    return tuple(words.group(1).split("|"))


def _round_clause_sets() -> frozenset[frozenset[str]]:
    """The clause keywords each compiled expansion of the trick round carries
    beyond the ones every expansion carries."""
    expansions = [
        frozenset(str(s.name) for s in rule.expansion if re.fullmatch(r"_[A-Z_]+_KW", str(s.name)))
        for rule in _parser().rules
        if str(rule.alias) == "round_stmt"
    ]
    always = frozenset.intersection(*expansions)
    return frozenset(
        frozenset(name.removeprefix("_").removesuffix("_KW").lower() for name in keywords - always)
        for keywords in expansions
    )


def _statement_holders() -> frozenset[str]:
    """Every rule whose body holds statements, by the node it builds."""
    helpers = {str(r.origin.name) for r in _parser().rules if str(r.origin.name).startswith("__")}
    holders: set[str] = set()
    for rule in _parser().rules:
        names = {str(s.name) for s in rule.expansion}
        if "statement" in names or any(h in names and _helper_holds_statements(h) for h in helpers):
            origin = str(rule.origin.name)
            if not origin.startswith("__"):
                holders.add(origin)
    return frozenset(holders)


def _helper_holds_statements(helper: str) -> bool:
    return any(
        str(rule.origin.name) == helper and "statement" in {str(s.name) for s in rule.expansion}
        for rule in _parser().rules
    )


def _direction_led_expressions() -> frozenset[str]:
    return frozenset(
        str(rule.alias or rule.origin.name)
        for rule in _parser().rules
        if rule.expansion and str(rule.expansion[0].name) == "RANK_DIR"
    )


# --- the sentence tables, each pinned to its axis --------------------------

AFTER_LOSER = {
    "uses_decl": "uses poker_betting",
    "primitives_block": "primitives { strength(card : Card) : Integer }",
    "players": "players: 4",
    "direction": "direction: clockwise",
    "cards": "cards: standard52",
    "pieces": "pieces: draughts",
    "board": "board: grid(8, 8)",
    "ranking": "ranking: A K Q J 10 9 8 7 6 5 4 3 2",
    "suit_ranking": "suit ranking: spades hearts diamonds clubs",
    "rank_sequence": "sequence: A 2 3 4 5 6 7 8 9 10 J Q K",
    "card_points_table": "card_points { A: 11 else: 0 }",
    "teams": "teams: [[0, 2], [1, 3]]",
    "max_length": "max_length: 100",
    "positions": "positions { row : 1 .. 8 }",
    "zones": "zones { extra : Deck }",
    "state_block": "state { other : Integer = 0 }",
    "phase": "phase later { shuffle deck }",
    "winner": "winner: lowest total",
    "loser": "loser: the player where hand[player] is not empty",
    "stop_result": "at max_length: tie",
    "}": "",
}

AFTER_ROUND = {
    "transfer": "move all cards from trick_pile to deck",
    "rotate_stmt": "rotate way through [left, right]",
    "epistemic_op": "shuffle deck",
    "each_simultaneous": "each player simultaneously: shuffle deck",
    "for_each": "for each player p: total[p] += 1",
    "repeat_until": "repeat until deck is empty { shuffle deck }",
    "if_stmt": "if deck is empty { shuffle deck }",
    "let_stmt": "let took = 1",
    "assign_stmt": "leader := winner",
    "offer": "offer to leader one of [pass]",
    "round_stmt": CORRECT_ROUND,
    "climb_stmt": (
        "round climb play from leader over all players source hand into trick_pile "
        "combinations leads follows beats until deck is empty"
    ),
    "produce_stmt": "produce done",
    "produces_stmt": "auction produces: sold { shuffle deck }",
    "continue_to": "continue to play",
    "skip_stmt": "skip to next hand",
    "run_stmt": "run settle()",
    "as_block": "as leader { shuffle deck }",
    "turns_stmt": "turns t from leader over all players until deck is empty { shuffle deck }",
    "state_block": "state { took : Integer = 0 }",
    "active_rules": "active_rules: [MustFollowSuit]",
    "legal_moves": "legal_moves: [play_to_trick]",
    "mode_def": "mode open { }",
    "before_each": "before_each { shuffle deck }",
    "after_each": "after_each { shuffle deck }",
    "phase": "phase later { shuffle deck }",
    "}": "",
}

# A block that holds statements, as the text around one: `{round}` is where
# the round is written. Keyed by the node the block's rule builds.
BLOCKS = {
    "phase_item": lambda r: game(body=r),
    "before_each": lambda r: game(body=f"before_each {{ {r} }}"),
    "after_each": lambda r: game(body=f"after_each {{ {r} }}"),
    "repeat_until": lambda r: game(body=f"repeat until deck is empty {{ {r} }}"),
    "if_stmt": lambda r: game(body=f"if deck is empty {{ {r} }}"),
    "else_block": lambda r: game(body=f"if deck is empty {{ shuffle deck }} else {{ {r} }}"),
    "as_block": lambda r: game(body=f"as leader {{ {r} }}"),
    "turns_stmt": lambda r: game(body=f"turns t from leader over all players until deck is empty {{ {r} }}"),
    "produce_arm": lambda r: game(body=f"auction produces: sold {{ {r} }}"),
    "hosted_poll": lambda r: game(
        body=(
            "round climb play from leader over all players source hand into trick_pile "
            f"combinations leads follows beats until deck is empty before asking seat {{ {r} }}"
        )
    ),
    "each_simultaneous": lambda r: game(body=f"each player simultaneously: {r}"),
    "for_each": lambda r: game(body=f"for each player p: {r}"),
    "procedure_def": lambda r: game(procedure=r),
    "move_effect": lambda r: game(effect=r),
}

CLAUSES = {
    frozenset(): "",
    frozenset({"trump"}): " trump spades",
    frozenset({"early"}): " early on_play_off_led_suit",
    frozenset({"trump", "early"}): " trump spades early on_play_off_led_suit",
}

CLAUSE_SETS = sorted(CLAUSES, key=lambda clauses: tuple(sorted(clauses)))

STRAY_WORDS = {
    "an unknown name": "card_strength",
    "a winner's name again": "highest_of_led_suit",
    "a statement keyword": "shuffle",
}

DIRECTION_LED = {
    "agg_order": "loser: highest rank_value(card) over cards in hand[0] or 0",
    "agg_subset_order": "loser: highest 1 over subsets of 2 cards in hand[0] or 0",
    "rank_dir": "winner: highest total",
}


def test_the_loser_followers_are_the_game_items() -> None:
    """Red under: a game item added to cardlang.lark (`| run_stmt` under
    `?game_item`)."""
    assert set(AFTER_LOSER) == _alternatives("game_item") | {"}"}


def test_the_round_followers_are_the_statements_and_phase_items() -> None:
    """Red under: a statement added to cardlang.lark (`| max_length` under
    `?statement`)."""
    derived = _alternatives("statement") | (_alternatives("phase_item") - {"statement"})
    assert set(AFTER_ROUND) == derived | {"}"}


def test_the_clause_sets_are_the_trick_rounds() -> None:
    """Red under: a third optional clause on `round_stmt` (`[_UNTIL_KW expr]`
    after `early`)."""
    assert set(CLAUSES) == _round_clause_sets()


def test_the_blocks_are_the_statement_holders() -> None:
    """Red under: a new block rule holding `statement*` in cardlang.lark."""
    assert set(BLOCKS) == _statement_holders()


def test_the_direction_led_sentences_are_the_grammars() -> None:
    """Red under: a third rule opening with a direction word (`| RANK_DIR
    _OF_KW expr -> agg_extreme` under `agg_query`)."""
    assert set(DIRECTION_LED) == _direction_led_expressions()


# --- reading a refusal -------------------------------------------------------


def refusal(text: str) -> tuple[str, int, int]:
    with pytest.raises(DiagnosticError) as told:
        parse_text(text, "g.cardlang")
    diagnostic = told.value.diagnostic
    assert diagnostic.span is not None
    return diagnostic.message, diagnostic.span.line, diagnostic.span.column


def place(text: str, needle: str) -> tuple[int, int]:
    """The 1-based line and column of the one `needle` in `text`."""
    assert text.count(needle) == 1, needle
    before = text[: text.index(needle)]
    return before.count("\n") + 1, len(before) - (before.rfind("\n") + 1) + 1


@cache
def _explicit() -> Lark:
    return Lark(
        parse_module._grammar_text() + "\n" + parse_module.DIAGNOSTIC_GRAMMAR.read_text(),
        parser="earley",
        ambiguity="explicit",
        propagate_positions=True,
        maybe_placeholders=True,
        start=list(_parser().options.start),
    )


def twin_nodes(text: str) -> set[str]:
    """Every twin of this module any derivation of `text` builds, the
    derivations lark would resolve away included."""
    tree = _explicit().parse(text, start="start")
    assert isinstance(tree, Tree)
    return {str(sub.data) for sub in tree.iter_subtrees()} & TWINS


def has_two_derivations(text: str) -> bool:
    tree = _explicit().parse(text, start="start")
    assert isinstance(tree, Tree)
    return any(str(sub.data) == "_ambig" for sub in tree.iter_subtrees())


def is_the_language(text: str) -> bool:
    try:
        _parser().parse(text, start="start")
    except UnexpectedInput:
        return False
    return True


# --- `loser:` with a ranking -------------------------------------------------

LOSER_SPELLINGS = {"bare": "total", "indexed by the noun": "total[player]", "indexed by a binder": "total[p]"}


def loser_message(direction: str, written: str) -> str:
    other = next(d for d in _directions() if d != direction)
    return (
        f"`loser:` names one player, and `{direction} {written}` ranks every player by `total`. "
        f"A ranked result is a `winner:` — where the {direction} total loses and the {other} wins, "
        f"write `winner: {other} total`; where one player loses and the rest are not ranked, "
        "name that player: `loser: the player where …`"
    )


@pytest.mark.parametrize("follower", sorted(AFTER_LOSER))
@pytest.mark.parametrize("spelling", sorted(LOSER_SPELLINGS))
@pytest.mark.parametrize("direction", _directions())
def test_a_ranking_under_loser_is_refused_at_the_clause(direction: str, spelling: str, follower: str) -> None:
    written = LOSER_SPELLINGS[spelling]
    clause = f"loser: {direction} {written}"
    text = game(result=f"  {clause}\n  {AFTER_LOSER[follower]}")
    assert refusal(text) == (loser_message(direction, written), *place(text, clause))
    assert not has_two_derivations(text)


@pytest.mark.parametrize("node", sorted(DIRECTION_LED))
def test_a_direction_led_sentence_of_the_language_reaches_no_twin(node: str) -> None:
    """Red under: the `loser` twin deriving the order aggregator (`RANK_DIR
    expr _OVER_KW _CARDS_KW _IN_KW card_source _OR_KW and_expr`)."""
    text = game(result=f"  {DIRECTION_LED[node]}")
    assert is_the_language(text)
    assert twin_nodes(text) == set()


# --- a trick round's winner followed by a word or a bracket --------------------

WORD_TAIL = (
    " — name the winner alone. A trump suit is written `trump <suit>` and an early finish "
    "`early <name>`; where the game ranks cards its own way, write `winner highest_by_trick_order` "
    "and answer `card_strength` after the game's closing brace: "
    "`function card_strength(card : Card) = …`"
)
BRACKETS_MESSAGE = (
    "a trick round's `winner` is one bare name and takes nothing in brackets — write "
    "`winner highest_of_led_suit`. The round names its cards itself (`source …`, `into …`); "
    "where the game ranks cards its own way, write `winner highest_by_trick_order` and answer "
    "`card_strength` after the game's closing brace: `function card_strength(card : Card) = …`"
)


def word_message(word: str) -> str:
    return f"a trick round's `winner` is one name, and `{word}` is a second word after it{WORD_TAIL}"


ARMS = {
    "word": (" stray_word", "stray_word", word_message("stray_word")),
    "brackets": ("(trick_pile)", "(trick_pile)", BRACKETS_MESSAGE),
}


def stray_round(arm: str, clauses: frozenset[str] = frozenset()) -> tuple[str, str, str]:
    """The round with the arm's slip, the text the caret stands on, the message."""
    slip, caret, message = ARMS[arm]
    return f"{CORRECT_ROUND}{slip}{CLAUSES[clauses]}", caret, message


@pytest.mark.parametrize("follower", sorted(AFTER_ROUND))
@pytest.mark.parametrize("clauses", CLAUSE_SETS, ids=lambda c: "+".join(sorted(c)) or "bare")
@pytest.mark.parametrize("arm", sorted(ARMS))
def test_a_slip_after_the_winner_is_refused_where_it_stands(arm: str, clauses: frozenset[str], follower: str) -> None:
    written, caret, message = stray_round(arm, clauses)
    text = game(body=f"{written}\n{AFTER_ROUND[follower]}")
    assert refusal(text) == (message, *place(text, caret))
    assert not has_two_derivations(text)


@pytest.mark.parametrize("follower", sorted(AFTER_ROUND))
@pytest.mark.parametrize("clauses", CLAUSE_SETS, ids=lambda c: "+".join(sorted(c)) or "bare")
def test_a_correct_round_reaches_no_twin_whatever_follows(clauses: frozenset[str], follower: str) -> None:
    """Red under: the word twin taking the next assignment's target (its
    tail ending `ROUND_STRAY_WORD ASSIGN_OP expr`)."""
    text = game(body=f"{CORRECT_ROUND}{CLAUSES[clauses]}\n{AFTER_ROUND[follower]}")
    assert is_the_language(text)
    assert twin_nodes(text) == set()


@pytest.mark.parametrize("clause", sorted(frozenset().union(*CLAUSES)))
def test_a_clause_keyword_is_the_rounds_clause_and_never_the_stray_word(clause: str) -> None:
    """A clause left without its value stays the clause: the refusal is the
    syntax error past it, never the word twin's naming the keyword as a stray
    word. Red under: `ROUND_STRAY_WORD` matching `trump` and `early`."""
    text = game(body=f"{CORRECT_ROUND} {clause}\nleader := winner")
    message, _line, _column = refusal(text)
    assert message.startswith("syntax error: unexpected")


@pytest.mark.parametrize("block", sorted(BLOCKS))
@pytest.mark.parametrize("arm", sorted(ARMS))
def test_a_slip_is_refused_in_every_block_that_holds_a_round(arm: str, block: str) -> None:
    written, caret, message = stray_round(arm)
    text = BLOCKS[block](written)
    assert refusal(text) == (message, *place(text, caret))
    assert is_the_language(BLOCKS[block](CORRECT_ROUND))


@pytest.mark.parametrize("kind", sorted(STRAY_WORDS))
def test_the_stray_word_is_named_whatever_it_is(kind: str) -> None:
    word = STRAY_WORDS[kind]
    text = game(body=f"{CORRECT_ROUND} {word}\nleader := winner")
    line, before = place(text, f" {word}\n")
    assert refusal(text) == (word_message(word), line, before + 1)


# --- the sentences a designer writes next --------------------------------------
# Each is refused by the syntax error it meets today, with a place: none is
# read as a game. The place and the words each could have are issue #1220
# (a ranking written with its index) and issue #1221 (the round's).

NEAR_MISSES = {
    "a comma before trump": game(body=f"{CORRECT_ROUND}, trump spades"),
    "the colon habit": game(body=f"{ROUND_HEAD} winner: highest_of_led_suit"),
    "two plain words, the second a clause": game(body=f"{ROUND_HEAD} winner highest trump\nleader := winner"),
    "the clauses out of order": game(body=f"{CORRECT_ROUND} early on_play_off_led_suit trump spades"),
    "a dotted winner": game(body=f"{ROUND_HEAD} winner trick_pile.highest"),
    "the highest": game(result="  loser: the highest total"),
    "player with highest": game(result="  loser: player with highest total"),
    "a sentence": game(result="  loser: highest total wins"),
    "a ranking named for a clause word": game(result="  loser: highest phase"),
    "a ranking indexed under winner": game(result="  winner: lowest total[player]"),
    "a stop ranking indexed": game(result="  winner: lowest total\n  at max_length: lowest total[player]"),
}


@pytest.mark.parametrize("slip", sorted(NEAR_MISSES))
def test_a_near_miss_is_refused_with_a_place(slip: str) -> None:
    message, line, column = refusal(NEAR_MISSES[slip])
    assert message.startswith("syntax error: unexpected")
    assert line > 0 and column > 0
