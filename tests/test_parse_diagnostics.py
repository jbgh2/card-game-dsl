"""A parse failure, told in the language's own words.

A designer's first error is a syntax error: it arrives before resolve or
typecheck can say anything, and for a language whose acceptance test is "a
non-player reads the file cold" it is the worst place to answer in the parser
generator's vocabulary. This module grids answering it in the designer's
[[vocabulary]]: that every terminal the grammar defines has a word a designer
could have written, that each reachable parser failure renders into a sentence
carrying no engine noun, and that what the sentence says about the file around
the failure — which block is open, what it is called, where it opened — is read
from the source's own lexemes rather than from its characters, so a brace
inside a comment or a text value is not structure.

Completeness ledger (decisions.md "Closed-domain completeness")
--------------------------------------------------------------
property:   a parse failure reaching a designer names only things they could
            have typed. Concretely, over every reachable failure kind and every
            parse entry point: the rendered diagnostic quotes the offending
            lexeme as it appears in the source, carries a source position that
            exists in the file, and contains no terminal name, no parser-theory
            noun, and no repetition of the position the span prefix already
            carries. Separately and by construction: every terminal in the
            grammar's own table renders to such a word, or the parser refuses to
            build.
domain:     seven axes. Two are crossed with each other and five stand alone,
            because only the first two interact: the structural sentence, the
            block's name and the lexeme rendering are read from the token
            stream, not from the failure kind.
            (a) parser failure kind — `lark.exceptions.UnexpectedInput`'s
            subclass closure, which is the whole set the caught base admits;
            (b) parse entry point — the `start` symbols `cardlang/parse.py`
            itself passes, reusing `tests/test_parse.py`'s scrape rather than
            re-deriving them; (a) x (b) is crossed.
            (c) the structural verdict, `cardlang.parse._StructuralVerdict` —
            the closed set of things a failure's surroundings can honestly
            say about it, which decides both the sentence and whether the
            expectation clause survives beside it.
            (d) the character class of the offending lexeme — word-shaped,
            printable ASCII, a run of word characters no single lexeme can
            end inside, and the classes that arrive by paste rather than
            by typing (a byte-order mark, a non-breaking space, a smart quote,
            a non-Latin letter), which are invisible or confusable in an editor
            and so are named as well as quoted.
            (e) where a block's own keyword sits relative to its `{` — against
            it, behind a header, on the line above, sharing a line with an
            enclosing opener, spelt inside a string or a comment, nested,
            absent from the header entirely, or separated from the `{` by a
            group that has already closed.
            (f) the constructs whose clauses come in a fixed sequence -- every
            production of the compiled rules that leads with a keyword and in
            which the production ITSELF writes a keyword after an operand at
            two places or more -- crossed with a closed mutation axis: each
            clause swapped with the next, left out, and written twice, and two
            controls that break the clause's operand instead (left unfinished
            by a trailing `+`, opened by an unclosed parenthesis). Its
            neighbour is every other keyword-led production with a `{` body,
            each with an authored kind; those whose clauses come through rules
            of their own (`phase`, `move_type`, and the `move ... from ...`
            statement beside them) are witnessed as strict expected failures.
            (g) a construct inside another construct's clause -- every
            construct that can stand where an enclosing rule writes a keyword
            after it, placed in every clause of every construct of (f) where
            the language reads it, crossed with three slips: its last
            required clause left out, that clause's keyword spelled as its
            first clause's, and, with the inner construct written with its
            required clauses only, the enclosing construct's clause before
            the slot written again after it. Beside it, one cell per decision
            the sentence makes (`_SEQUENCE_PINS`), and the cells that told a
            sentence crossed with the composed parser, which names its
            generated parts differently.
            The terminal axis is `_parser().terminals` entire — every terminal
            Lark compiles from `cardlang/grammar/cardlang.lark`, including the
            anonymous ones it mints for inline literals in productions.
            Outside the domain, and deliberately: WHICH terminals the grammar
            offers at a given point. That is the grammar's business and this
            module asserts nothing about it — only that whatever set is offered
            renders into designer words.
            The domain covers the RENDERING of a parse failure under every
            entry point; WHO each sentence is addressed to is a separate
            property. A game file and a family library are both written by the
            reader the sentence instructs. The standard library shares the
            `library` entry point but ships inside the engine and is parsed
            during resolve, so its reader is told to close a brace in a file
            that is not theirs; routing its failures to the installation
            channel is issue #604.
registry:   failure kinds: `lark.exceptions.UnexpectedInput.__subclasses__()`,
            closed here by `_failure_kinds`. Entry points:
            `tests/test_parse.py::_parse_entry_points`, itself a scrape of
            `cardlang/parse.py`'s `parse_to_tree` call sites, and pinned there
            by `tests/test_parse.py::test_the_hint_start_axis_is_every_entry_point`.
            Structural verdicts: `cardlang.parse._StructuralVerdict`, read
            through `typing.get_args`. Block-opener words:
            `cardlang.parse._block_opener_words`, the first symbol of every
            rule in `_parser().rules` whose expansion carries the `{`
            terminal, spoken through `_designer_word` — so a block construct
            added to the grammar names itself with nothing to keep in sync.
            Terminals: `cardlang.parse._parser().terminals`. The rendering
            rules and the override table: `cardlang.parse._WORD_OVERRIDES`
            and `cardlang.parse._designer_word`. Message text for whole
            designer-visible diagnostics is pinned as artifacts in
            `tests/rejections/` (`tests/test_rejections.py`), which is where the
            `syntax_*` cases of this domain live; this module pins the
            properties those artifacts must share. Clause constructs:
            `cardlang.parse._clause_forms`, recounted independently here by
            `_clause_productions` and pinned equal to it; enclosable
            constructs: `cardlang.parse._enclosable_forms`, recounted by
            `_enclosable_productions` and pinned equal; brace headers:
            `_brace_headers`, pinned equal to `_BRACE_HEADER_KINDS`.
held by:    (f) is Derived and Pinned: the sequence a sentence names is
            rendered from the compiled production, so no sentence can drift
            from the grammar; a production of the shape that has no witness,
            or a brace header with no kind, reddens. Each mutation's outcome
            is authored by a rule over the witness's clauses
            (`_clause_cells`), not captured; the cells the rule cannot see
            are authored overrides with their reason
            (`_READ_AS_ANOTHER_SENTENCE`). The nesting axis's outcomes are
            likewise authored by rule (`_nesting_cells`): a slip the text
            turns into another reading -- the enclosing construct's next
            keyword being the clause the inner one owes, or a keyword
            respelled as an infix operator (`_infix_keywords`, where the
            cell asserts the refusal stands past the word) -- is not that
            slip, and the cells a lexeme check withholds a true sentence
            from are strict expected failures (`_OWED_SPELLED_INSIDE`).
            red under: lower the clause-count threshold in
            `cardlang.parse._clause_forms` from two places to one (the
            independent recount disagrees).
            red under: in `cardlang.parse._clause_tail`, return `once` for an
            enclosable construct too (the nesting cells whose inner construct
            may end are told a repeat that may be the enclosing rule's).
            red under: in `cardlang.parse._clause_sentence`, close every
            sentence naming a clause owed with "comes before" (the
            enclosable duplicates, the `elif` pin, and the nesting cells
            whose word begins a clause printed before the one owed).
            red under: close every such sentence with "is due where" (the
            swap and delete cells).
            red under: in `cardlang.parse._syntax_error`, tell the repeat
            under `clause-out-of-place` (the duplicate cells of a statement
            construct; ADR-0025 files dropping a repeat under
            `written-twice`).
does not prove:  that a rendered word is the word a designer would CHOOSE. The
            grid proves each terminal has a rendering and that no rendering
            leaks an engine noun; whether "a rank name" beats "a card's rank"
            is a judgment no assertion here makes, and it is held instead by
            the rejection corpus's blessed artifacts, which a human reads on
            every change. Nor does a green here prove the grammar offers a
            SENSIBLE set at any point — an expectation clause listing three
            plausible continuations and an expectation clause listing three
            absurd ones are equally green.
            Nor that a block's rendered name is its construct's own keyword in
            EVERY source. The name is read from the tokens between the `{` and
            the enclosing brace, so a header that spells no block keyword — a
            `produces` arm — is named by its own first word, which is what a
            designer reads on that line; a header spelling one inside a
            subexpression (`if ... card_points(card) ... {`) is named by the
            keyword its line begins with. Measured over `docs/games/*.cardlang`
            on 2026-09-06: every `{` in the corpus named by its own
            construct's keyword, bar the `produces` arms named by their arm's
            name.
            Nor that the lexer these positions come from is the one the parse
            ran under. It is not, and cannot be: this grammar disambiguates
            its identifier-shaped terminals BY POSITION, so a context-free
            lexer types them wrongly — pinned by
            `tests/test_keyword_anchoring.py::test_basic_lexer_cannot_tokenize_the_grammar`.
            What the locator reads is therefore only what a context-free scan
            settles: each token's offset and text, and the two brace terminals,
            which no other terminal can match. A cell asserting a token's
            KIND would be asserting something false.
            Nor, for (f) and (g), that the sentence reaches every clause out
            of its place. It is told only where the parser holds the
            construct open between two clauses when it refuses, on a word
            that is one of its clause keywords or the `{` opening its body,
            and only what is true of that construct whichever construct the
            word was meant for. Two classes earn it and are not told it,
            each a strict expected failure naming its reason: a clause
            written after a construct that may end there, which is read as
            the start of what follows since every clause keyword is also a
            name (`_CONSTRUCT_ENDED`); and a required last clause left out
            with no body after it, refused at the next statement's first
            word (`_LEFT_OUT_LAST`). An enclosable construct that owes
            nothing is told nothing, its repeat being possibly the
            enclosing rule's: `choose integer`, whose clauses may all be
            left out, is never told a sentence. A clause whose keyword is
            also an operator of its operands may make another sentence of
            the language (`_READ_AS_ANOTHER_SENTENCE`, `_infix_keywords`).
            The sentence is also withheld where the clause owed is spelled
            anywhere in the construct's text before the refusal, since the
            parser then read that keyword as a name; the check is over
            lexemes, so a clause owed spelled inside a nested value
            withholds a sentence that would have been true
            (`_OWED_SPELLED_INSIDE`). Nor does (g) see a nesting the corpus
            mutants never wrote: its inner text is each witness's, placed
            unparenthesized; a construct inside parentheses holds no
            enclosing rule's keyword after it, and is told as at top level.
"""

from __future__ import annotations

import re
from typing import get_args

import pytest
from lark.exceptions import (
    UnexpectedCharacters,
    UnexpectedEOF,
    UnexpectedInput,
    UnexpectedToken,
)

from cardlang import parse
from cardlang.diagnostics import DiagnosticError
from tests.test_parse import _parse_entry_points

# --------------------------------------------------------------------------
# Axis (a) — the parser failure kinds, from lark's own class closure.
# --------------------------------------------------------------------------


def _failure_kinds() -> tuple[type[UnexpectedInput], ...]:
    """Every `UnexpectedInput` subclass, derived from the class tree.

    Scraped rather than listed for the reason `test_keyword_anchoring.py`
    scrapes the terminal table: a listed axis is true by construction, so a
    kind lark adds arrives as an uncovered row instead of as a silence.
    """
    seen: dict[str, type[UnexpectedInput]] = {}

    def walk(cls: type[UnexpectedInput]) -> None:
        for sub in cls.__subclasses__():
            seen[sub.__name__] = sub
            walk(sub)

    walk(UnexpectedInput)
    return tuple(seen[name] for name in sorted(seen))


# The kinds this parser configuration can actually raise. `parser="earley"`
# with the dynamic lexer scans through `lark/parsers/xearley.py`, which raises
# `UnexpectedCharacters` where no terminal matches and `UnexpectedEOF` where
# input runs out; the `UnexpectedToken` site is in `earley.py`'s own scan loop,
# which xearley replaces. A designer cannot reach it, so it is a marked cell
# below rather than a covered one.
_REACHABLE = frozenset({UnexpectedCharacters, UnexpectedEOF})


def test_the_failure_kind_axis_is_larks_whole_hierarchy() -> None:
    """Anti-vacuity on the scrape: a `__subclasses__` walk that stopped
    finding subclasses would shrink the axis to nothing and every cell below
    would pass by not existing.

    red under: in `_failure_kinds`, return `()` — the three parametrized cells
    disappear and pytest reports no failure, which is what this asserts against.
    """
    names = {cls.__name__ for cls in _failure_kinds()}
    assert names == {
        "UnexpectedCharacters",
        "UnexpectedEOF",
        "UnexpectedToken",
    }, names
    assert _REACHABLE <= set(_failure_kinds())


# --------------------------------------------------------------------------
# Axis (b) — the parse entry points, reused from the hint grid's own scrape.
# --------------------------------------------------------------------------

_STARTS: tuple[str, ...] = _parse_entry_points()


# A source per (failure kind, start) that provokes exactly that kind under that
# entry point. `None` marks a cell the configuration cannot reach.
def _probe(kind: type[UnexpectedInput], start: str) -> str | None:
    if kind is UnexpectedToken:
        return None
    if kind is UnexpectedEOF:
        # Input that is a legal PREFIX and then stops.
        return {
            "start": "game G {\n  players: 2\n",
            "library": "library L {\n",
        }[start]
    # A character no terminal admits at that point.
    return {
        "start": "game G {\n  players: 2 @\n}\n",
        "library": "library L {\n  @\n}\n",
    }[start]


# --------------------------------------------------------------------------
# The engine nouns a designer-facing sentence may never contain. Each is a word
# from the parser generator or from parsing theory that names nothing in
# `docs/` — a designer meeting one has no way to look it up.
# --------------------------------------------------------------------------

_ENGINE_NOUNS = (
    "terminal",
    "parser context",
    "nonterminal",
    "token",
    "lexer",
    "grammar rule",
    "Expected one of",
    "No terminal matches",
    "Unexpected end-of-input",
)


def _render(text: str, start: str = "start", line_offset: int = 0) -> DiagnosticError:
    with pytest.raises(DiagnosticError) as excinfo:
        parse.parse_to_tree(text, "probe.cardlang", line_offset, start=start)
    return excinfo.value


_KIND_CELLS = [
    pytest.param(
        kind,
        start,
        marks=(
            []
            if kind in _REACHABLE
            else [
                pytest.mark.xfail(
                    strict=True,
                    raises=AssertionError,
                    reason=(
                        "unreachable: `parser='earley'` scans through "
                        "lark/parsers/xearley.py, which raises only "
                        "UnexpectedCharacters and UnexpectedEOF; the "
                        "UnexpectedToken site is in earley.py's own scan loop, "
                        "which xearley replaces. The renderer handles it "
                        "because UnexpectedInput is the caught base, but no "
                        "designer input reaches it, so this cell claims no "
                        "coverage"
                    ),
                )
            ]
        ),
        id=f"{kind.__name__}-{start}",
    )
    for kind in _failure_kinds()
    for start in _STARTS
]


@pytest.mark.parametrize("kind,start", _KIND_CELLS)
def test_every_reachable_failure_kind_reads_as_the_language(
    kind: type[UnexpectedInput], start: str
) -> None:
    """failure kind x parse entry point, over both derived axes.

    Every cell asserts the four properties a designer-facing parse failure
    has, so a kind or an entry point that renders through a different path
    cannot pass by rendering differently.
    """
    source = _probe(kind, start)
    assert source is not None, (
        f"{kind.__name__} is not reachable under start={start!r}; this cell "
        "is marked, and reaching this line means the mark is stale"
    )
    exc = _render(source, start=start)
    diagnostic = exc.diagnostic
    message = diagnostic.message

    assert type(exc.__cause__) is kind, (
        f"probe for {kind.__name__} under start={start!r} raised "
        f"{type(exc.__cause__).__name__} instead"
    )
    assert message.startswith("syntax error: "), message
    for noun in _ENGINE_NOUNS:
        assert noun.lower() not in message.lower(), (
            f"{kind.__name__}/{start}: the message names {noun!r}, which is "
            f"the parser generator's word, not the language's: {message}"
        )
    assert diagnostic.span is not None
    assert diagnostic.span.line >= 1, (
        f"{kind.__name__}/{start}: span line {diagnostic.span.line} is not a "
        f"position in the file: {diagnostic.format()}"
    )
    assert diagnostic.span.column >= 1, (
        f"{kind.__name__}/{start}: span column {diagnostic.span.column} is not "
        f"a position in the file: {diagnostic.format()}"
    )
    assert not re.search(r"at line \d+ col \d+", message), (
        f"{kind.__name__}/{start}: the message repeats the position the span "
        f"prefix already carries: {diagnostic.format()}"
    )


# --------------------------------------------------------------------------
# Axis (c) — the structural verdict, the property that decides what a
# failure's surroundings are allowed to say about it.
# --------------------------------------------------------------------------

_VERDICTS: tuple[str, ...] = tuple(str(v) for v in get_args(parse._StructuralVerdict))

#: verdict -> (source, the fragment its sentence carries or None for silence,
#: whether the expectation clause survives beside it). A verdict whose sentence
#: names a SITE replaces the expectation, because an expectation computed under
#: a bracket context the mistake already broke invites exactly the wrong edit;
#: one that only characterises the file supplements it.
_VERDICT_SOURCES: dict[str, tuple[str, str | None, bool]] = {
    # Nothing is open at the end: no structural sentence, expectation stands.
    "balanced": (
        "game G {\n  players: 2\n  state { s : Integer : 0 }\n}\n",
        None,
        True,
    ),
    # A block open AT THE FAILURE POINT survives to the end of the file. The
    # sentence names the innermost such block and the line it opened on -- not
    # the innermost surviving to end of text, which last-opened-first-closed
    # matching leaves as the OUTERMOST block, further from the mistake than the
    # failure line itself.
    "block_open_at_failure": (
        "game G {\n  players: 2\n  zones {\n    deck : Deck\n"
        "  state { s : Integer = 0 }\n}\n",
        "the `zones {` block opened on line 3 is never closed",
        False,
    ),
    # A block is left open, but every block open at the failure closes: the
    # failure is not inside the unclosed one, so no site is named and the
    # expectation -- computed under a bracket context the mistake did NOT
    # break -- is the honest advice.
    "block_open_elsewhere": (
        "game G {\n  players: 2 @\n  zones { deck : Deck }\n"
        "  state { s : Integer = 0 }\n}\nphase p {\n",
        "a block in this file is never closed",
        True,
    ),
    # A surplus `}`: which brace is surplus is not recoverable -- every
    # candidate matches equally well -- so the sentence states the count and
    # names no line.
    "surplus_close": (
        "game G {\n  players: 2\n  zones { deck : Deck } }\n"
        "  state { s : Integer = 0 }\n}\n",
        "more `}` than `{`",
        True,
    ),
    # A `"` with no closing `"`: a lexeme, not a block. Naming the string is
    # the fix, so it replaces the expectation the way a named block does.
    "string_open_at_failure": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n"
        '  state { s : String = "oops }\n}\n',
        "the quoted string opened on line 4 is never closed",
        False,
    ),
    # The scan cannot reach the end of the file, so the balance past the
    # failure is unknown: the honest sentence is none. Here a stray `@` is
    # skipped and an unterminated string beyond it stops the scan for good --
    # its body would otherwise contribute braces it does not have.
    "unscannable": (
        'game G {\n  players: 2 @\n  state { s : String = "oops\n}\n',
        None,
        True,
    ),
}


def test_the_verdict_axis_is_the_renderers_own_registry() -> None:
    """Completeness by superset: the cells are keyed by the renderer's own
    verdict type, so a verdict added there with no source here arrives as a
    failure rather than as a silence.

    red under: add a member to `parse._StructuralVerdict` -- this names it.
    """
    assert set(_VERDICT_SOURCES) == set(_VERDICTS), (
        f"cells {sorted(_VERDICT_SOURCES)} against verdicts {sorted(_VERDICTS)}"
    )
    assert len(_VERDICTS) >= 6, _VERDICTS


@pytest.mark.parametrize("verdict", sorted(_VERDICT_SOURCES))
def test_a_source_earns_the_sentence_its_structural_verdict_names(
    verdict: str,
) -> None:
    """The verdict axis, each cell with the sentence it earns and whether the
    expectation clause stands beside it.

    The verdict is read back at the position the parser itself stamped on the
    span, so the cell proves the source reaches the verdict it claims rather
    than merely producing a message that looks right.
    """
    source, fragment, expectation_stands = _VERDICT_SOURCES[verdict]
    error = _render(source)
    span = error.diagnostic.span
    assert span is not None
    assert parse._structure(source, span.start, 0).verdict == verdict, (
        f"{verdict}: the source reaches "
        f"{parse._structure(source, span.start, 0).verdict!r} instead"
    )
    message = error.diagnostic.message
    if fragment is None:
        assert "never closed" not in message, message
        assert "more `}`" not in message, message
    else:
        assert fragment in message, f"{verdict}: expected {fragment!r} in: {message}"
    assert ("; expected " in message) is expectation_stands, (
        f"{verdict}: the expectation clause "
        f"{'is missing from' if expectation_stands else 'survives in'}: {message}"
    )


def test_a_file_of_unspellable_characters_claims_nothing_about_its_braces() -> None:
    """The `unscannable` verdict's OTHER route, which the cell above does not
    take: a scan steps over a character no terminal admits, but only so many.

    Past `parse._RESYNC_LIMIT` it stops and the diagnostic says nothing about
    the file's braces rather than guessing at them -- a designed constraint,
    since a file with that many unspellable characters has a problem the
    failure's own sentence already names.

    red under: let the resync loop run to the end of the source instead of
    stopping at `_RESYNC_LIMIT` -- the scan then completes and the verdict is
    `block_open_at_failure`, naming the unclosed `zones {`. Raising the
    constant is NOT the plant: the stray count below is derived from it, so a
    higher limit only writes more strays. Verified 2026-09-06.
    """
    strays = "@" * (parse._RESYNC_LIMIT + 2)
    source = f"game G {{\n  players: 2 {strays}\n  zones {{\n    deck : Deck\n"
    error = _render(source)
    span = error.diagnostic.span
    assert span is not None
    assert parse._structure(source, span.start, 0).verdict == "unscannable"
    assert "never closed" not in error.diagnostic.message, error.diagnostic.message


# --------------------------------------------------------------------------
# Axis (e) — where a block's own keyword sits relative to its `{`.
# --------------------------------------------------------------------------

#: shape -> (source, the whole structural sentence the shape earns). Each
#: source leaves exactly one block open at its failure, so the sentence names
#: that block and the line its `{` sits on.
_OPENER_SHAPES: dict[str, tuple[str, str]] = {
    "keyword against its brace": (
        "game G {\n  players: 2\n  zones {\n    deck : Deck\n",
        "the `zones {` block opened on line 3 is never closed",
    ),
    "keyword behind a header": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n  phase p {\n    skip\n",
        "the `phase {` block opened on line 4 is never closed",
    ),
    # The brace is what is unmatched, so the brace's line is the one to look
    # at; the keyword a line above it is what says WHICH block it opens.
    "brace on the line below its keyword": (
        "game G {\n  players: 2\n  zones\n  {\n    deck : Deck\n",
        "the `zones {` block opened on line 4 is never closed",
    ),
    "two openers sharing one line": (
        "game G { zones {\n    deck : Deck\n",
        "the `zones {` block opened on line 1 is never closed",
    ),
    # An UNMATCHED `{` inside a quoted string is part of a lexeme, not a
    # block. The string is one token, so no scan can mistake it for structure
    # -- and it sits inside the block the sentence must name, so a scan that
    # counted it would name a block opened on the string's own line instead.
    "keyword and brace spelt inside a string": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n  phase p {\n"
        '    let s = "zones {"\n    skip\n',
        "the `phase {` block opened on line 4 is never closed",
    ),
    # `%ignore LINE_COMMENT` means a commented brace never becomes a token,
    # and this one is likewise inside the block that must be named.
    "keyword and brace spelt inside a comment": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n  phase p {\n"
        "    // note: zones {\n    skip\n",
        "the `phase {` block opened on line 4 is never closed",
    ),
    "nested blocks, the innermost is the site": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n"
        "  phase p {\n    if x > 1 {\n      skip\n",
        "the `if {` block opened on line 5 is never closed",
    ),
    # A clause whose line begins with a word that opens no block: the keyword
    # that does is found by looking back, not by reading the line's first word.
    "a nested clause under an outer one on the same line": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n"
        "  phase p {\n    for each player q: if x > 1 {\n      skip\n",
        "the `if {` block opened on line 5 is never closed",
    ),
    # A `produces` arm's header spells no block keyword at all. Its own name is
    # what a designer reads on that line, so its own name is what it is called.
    "a header that spells no block keyword": (
        "game G {\n  players: 2\n  cards: standard52\n"
        "  ranking: A K Q J 10 9 8 7 6 5 4 3 2\n  zones { deck : Deck }\n"
        "  state { s : Integer = 0 }\n  phase p {\n    play produces:\n"
        "      won(x) {\n        s := 1\n        @\n",
        "the `won {` block opened on line 9 is never closed",
    ),
    # A phase body written under its outcome set: the tokens between the two
    # braces are the group that has just closed, so the header before it is
    # what names the block.
    "a brace behind a group that has already closed": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n"
        "  phase auction -> outcome {\n    won(Player)\n  }\n  {\n    skip\n",
        "the `phase {` block opened on line 7 is never closed",
    ),
}


@pytest.mark.parametrize("shape", sorted(_OPENER_SHAPES))
def test_a_block_is_named_by_the_keyword_that_opens_it(shape: str) -> None:
    """The opener axis: a block's name is read from the tokens before its `{`.

    A line's raw first word is not that name. A `{` on the line below its
    keyword has none; two blocks opening on one line share one; a keyword
    inside a string or a comment is not a keyword at all.

    Five shapes are born green, because a character scan gets them right too,
    and each names the mutation that reddens it. `keyword against its brace`
    and `keyword behind a header` fail when `_opener_word` returns None, so
    every block reads as "the block". `keyword and brace spelt inside a
    string` and `... a comment` fail when the scan reads characters instead of
    lexemes -- planted by neutering `//` and `"` in `_scan`'s input, which
    turns each commented and quoted brace into structure and names a block
    opened on the string's own line. `nested blocks, the innermost is the
    site` fails when the site becomes the OUTERMOST block open at the failure
    rather than the innermost. All verified 2026-09-06.
    """
    source, sentence = _OPENER_SHAPES[shape]
    message = _render(source).diagnostic.message
    assert sentence in message, f"{shape}: expected {sentence!r} in: {message}"


def test_the_block_opener_words_are_the_grammars_own() -> None:
    """Anti-vacuity on the derived registry.

    An empty set would not silence the cells above -- the fallback still names
    a block by its header's first word, and most headers begin with their own
    keyword -- so the collapse has to be asserted against directly. The one
    cell it WOULD redden is the nested clause under an outer one, whose line
    begins with `for`.

    red under: return `frozenset()` from `parse._block_opener_words` -- this
    cell and `a nested clause under an outer one on the same line` both fail.
    """
    words = parse._block_opener_words()
    assert {"zones", "phase", "state", "game", "if", "move_type", "else"} <= words, (
        sorted(words)
    )
    # A clause keyword that opens no block is not in the set, or a `players:`
    # line before an opener would name the block.
    assert not {"players", "cards", "winner", "ranking"} & words, sorted(words)
    assert all(word.replace("_", "").isalnum() for word in words), sorted(words)


def test_the_lexer_reads_the_same_terminals_as_the_parser() -> None:
    """The locator scans with a context-free lexer over the same grammar the
    Earley parser was built from. Two Lark objects compile that grammar, so
    the agreement is asserted rather than assumed.

    red under: point `parse._lexer` at a different grammar resource.
    """
    assert {t.name for t in parse._lexer().terminals} == {
        t.name for t in parse._parser().terminals
    }


# --------------------------------------------------------------------------
# The offending lexeme, and the line numbers a Markdown snippet reports.
# --------------------------------------------------------------------------


def test_the_offending_lexeme_is_quoted_as_the_designer_wrote_it() -> None:
    """A word-shaped lexeme is quoted whole.

    The dynamic lexer reports the first CHARACTER it cannot place, so the raw
    failure names `m` where the designer wrote `maxlength`. A single letter is
    as opaque as a terminal name; the word is what they can find in their file.
    """
    message = _render("game G {\n  players: 2\n  maxlength: 10\n}\n").diagnostic.message
    assert "`maxlength`" in message, message


def test_a_non_word_lexeme_is_quoted_as_the_single_character() -> None:
    """A printable ASCII character is shown, and nothing more: the designer can
    already see it, so a Unicode gloss beside it would be noise."""
    message = _render("game G {\n  players: 2 @\n}\n").diagnostic.message
    assert message.startswith("syntax error: unexpected `@`;"), message


#: A run of word characters that begins with a digit is what a designer typed
#: as one word and what no lexeme can end inside
#: (tests/test_keyword_anchoring.py). `_offending_lexeme` does not branch on
#: the clause, so these are a WITNESS SET rather than a coverage axis: three
#: places a designer meets the same rendering, not three cells of a domain.
_DIGIT_LED_WITNESSES: dict[str, tuple[str, str]] = {
    "a player count": ("game G {\n  players: 2foo\n}\n", "`2foo`"),
    "a length bound": ("game G {\n  players: 2\n  max_length: 10x\n}\n", "`10x`"),
    "a state initializer": (
        "game G {\n  players: 2\n  state { s : Integer = 0z }\n}\n",
        "`0z`",
    ),
}


@pytest.mark.parametrize("clause", sorted(_DIGIT_LED_WITNESSES))
def test_a_word_run_beginning_with_a_digit_is_quoted_whole(clause: str) -> None:
    """The digits alone are not the mistake -- the suffix is.

    `2foo` is one run of word characters and no lexeme of this grammar can end
    inside one, so quoting `2` would show a designer a fragment their file does
    not contain and would hide the thing they must delete.
    """
    source, quoted = _DIGIT_LED_WITNESSES[clause]
    message = _render(source).diagnostic.message
    assert f"unexpected {quoted}" in message, f"{clause}: {message}"


# Characters that reach a game file by paste rather than by typing. Each is
# either invisible in an editor or indistinguishable from the ASCII character
# it stands in for, so the quoted character alone shows the designer nothing.
_PASTED_CHARACTERS = {
    "byte-order mark": ("\ufeffgame G {\n  players: 2\n}\n", "u+feff"),
    "non-breaking space": ("game G {\n\u00a0 players: 2\n}\n", "u+00a0"),
    "smart quote": ("game G {\n  players: \u201c2\u201d\n}\n", "u+201c"),
    "non-latin": ("game G {\n  players: \u0414\n}\n", "u+0414"),
}


@pytest.mark.parametrize("kind", sorted(_PASTED_CHARACTERS))
def test_an_unprintable_or_confusable_character_is_named(kind: str) -> None:
    """The character-class axis: what a designer can SEE of what they pasted.

    A quoted byte-order mark renders as nothing at all, and a quoted
    non-breaking space renders as a space — so the message has to carry the
    character's own name, which is what an editor's "show invisibles" and a
    web search both key on.
    """
    source, codepoint = _PASTED_CHARACTERS[kind]
    message = _render(source).diagnostic.message
    assert codepoint in message.lower(), (
        f"{kind}: the character is quoted but not named, so an invisible one "
        f"reads as a blank: {message!r}"
    )


def test_end_of_input_is_named_rather_than_quoted() -> None:
    """There is no character at end of input, and lark reports line and column
    as -1 there -- an absence, not a position. The end of the text is the
    honest span."""
    text = "game G {\n  players: 2\n"
    diagnostic = _render(text).diagnostic
    assert "end of file" in diagnostic.message, diagnostic.message
    assert diagnostic.span is not None
    assert diagnostic.span.line == text.count("\n") + 1, diagnostic.format()


#: Every sentence that names a line, with the line it names at the top of a
#: file. Both are computed from the token scan, which is memoized on the TEXT
#: alone -- so a line number that came out of the cache unshifted would name a
#: line in the Markdown prose above the block.
_LINE_NAMING_SENTENCES = {
    "an unclosed block": (
        "game G {\n  players: 2\n  zones {\n    deck : Deck\n"
        "  state { s : Integer = 0 }\n}\n",
        3,
    ),
    "an unclosed quoted string": (
        "game G {\n  players: 2\n  zones { deck : Deck }\n"
        '  state { s : String = "oops }\n}\n',
        4,
    ),
}


@pytest.mark.parametrize("sentence", sorted(_LINE_NAMING_SENTENCES))
def test_a_line_number_in_the_sentence_is_the_file_s_own(sentence: str) -> None:
    """The probe indexes the DSL text; the sentence is read against the file
    the text came from. A Markdown game file's fenced block starts partway down
    it, so a line number that skipped `line_offset` would name a line in the
    prose above the block.

    Both renderings of the same text run in one process, so a scan cached on
    the text alone cannot carry the first call's offset into the second.

    No corpus snippet fails to parse, so `tests/test_doc_snippets.py` cannot
    reach this: the cell needs its own witness.
    """
    source, line = _LINE_NAMING_SENTENCES[sentence]
    at_top = _render(source).diagnostic
    offset = _render(source, line_offset=20).diagnostic
    assert f"opened on line {line}" in at_top.message, at_top.message
    assert f"opened on line {line + 20}" in offset.message, offset.message
    assert offset.span is not None and at_top.span is not None
    assert offset.span.line == at_top.span.line + 20


# --------------------------------------------------------------------------
# A large expected set is summarized, never printed raw.
# --------------------------------------------------------------------------


def test_a_large_expected_set_is_summarized() -> None:
    """Every game clause is legal after `players: 2`, which is far more than a
    designer can read. The clause names the closest few and says so."""
    message = _render("game G {\n  players: 2\n  max: 10\n}\n").diagnostic.message
    assert "among others" in message, message
    assert "`max_length`" in message, (
        f"the closest spelling to what was typed leads the list: {message}"
    )
    assert message.count("`") <= 12, (
        f"a summarized clause names a few words, not the whole set: {message}"
    )


def test_a_small_expected_set_is_named_in_full() -> None:
    message = _render(
        "game G {\n  players: 2\n  state { s : Integer : 0 }\n}\n"
    ).diagnostic.message
    assert "among others" not in message, message
    assert "`=`" in message, message


# --------------------------------------------------------------------------
# The terminal axis — every terminal the grammar defines has a designer word.
# --------------------------------------------------------------------------

_TERMINALS = sorted(parse._parser().terminals, key=lambda t: t.name)


def test_the_terminal_axis_is_the_whole_compiled_table() -> None:
    """Anti-vacuity: an empty or truncated table would make the per-terminal
    cells below pass by not existing.

    red under: slice `_TERMINALS` to `[:0]` -- the parametrized rows vanish and
    this assertion is what notices.
    """
    names = {t.name for t in _TERMINALS}
    assert len(names) == len(_TERMINALS) > 100, len(_TERMINALS)
    # Both halves of the table: the terminals the grammar names, and the
    # anonymous ones Lark mints for inline literals in productions.
    assert any(n.startswith("__ANON") for n in names), names
    assert any(n.endswith("_KW") for n in names), sorted(names)[:10]


@pytest.mark.parametrize("name", [t.name for t in _TERMINALS])
def test_every_terminal_has_a_designer_word(name: str) -> None:
    """The closed-domain pin, over the grammar's own compiled terminal table.

    A terminal with no rendering is the only way an engine noun could reach a
    designer, so the domain is the table entire rather than the terminals the
    renderer happens to have met.
    """
    word = parse._designer_word(name)
    assert word, f"terminal {name} renders to nothing a designer could type"
    assert name not in word, (
        f"terminal {name} renders to its own grammar name: {word!r}"
    )
    assert not re.search(r"\b[A-Z][A-Z0-9_]{2,}\b", word), (
        f"terminal {name} renders to something shaped like a terminal name: "
        f"{word!r}"
    )


def test_the_parser_refuses_a_terminal_it_cannot_render() -> None:
    """The runtime half of the closed-domain pin (decisions.md
    "Closed-domain completeness" asks for a static test AND a runtime
    refusal). Validation runs where the parser is BUILT, not where a
    diagnostic is rendered: a check reached only by an error path can go
    unrun for years, while every parse crosses this one.

    The Author of this failure is the engine maintainer who edited the
    grammar, never a designer -- so a raise is the right channel for it,
    where a raise inside a designer's syntax error would not be.

    red under: this cell IS the red-under for the FUNCTION -- it plants an
    unrenderable terminal and asserts the refusal fires and names it. That the
    refusal is REACHED is a separate claim, and a function-grain plant cannot
    make it: measured 2026-09-06 by deleting the `NAME` row from
    `_WORD_OVERRIDES` and checking a corpus game through
    `cardlang.pipeline.check_dsl`, which raised `UnrenderableTerminal` naming
    `NAME` -- so the guard sits on the path an ordinary check takes, not only
    on a path this test can call. An unused terminal is NOT the plant to
    reach for: lark prunes terminals no production references, so one never
    enters `_parser().terminals` and could not reach a designer either.
    """
    with pytest.raises(parse.UnrenderableTerminal) as excinfo:
        parse._check_every_terminal_renders(
            [*_TERMINALS, _FakeTerminal("A_TERMINAL_WITH_NO_WORD")]
        )
    assert "A_TERMINAL_WITH_NO_WORD" in str(excinfo.value)


class _FakeTerminal:
    """A terminal-shaped stand-in whose pattern matches no rendering rule."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.pattern = _FakePattern()


class _FakePattern:
    value = "(?#no rule renders this)"


# --------------------------------------------------------------------------
# Axis (f) -- a construct whose clauses come in a fixed sequence, crossed with
# the mutations that put a clause out of its place.
# --------------------------------------------------------------------------


def _is_keyword(name: str) -> bool:
    return parse._spelling(parse._designer_word(name)) in parse._keyword_words()


def _clause_productions() -> frozenset[tuple[str, str | None]]:
    """The construct axis, recounted from the compiled rules rather than read
    from the renderer's own derivation: each production -- a rule and its
    alternative's name -- that leads with a keyword and in which a keyword
    follows an operand at two places or more, counted over its longest
    expansion, the one with every optional part written."""
    longest: dict[tuple[str, str | None], list[str]] = {}
    for rule in parse._parser().rules:
        key = (str(rule.origin.name), None if rule.alias is None else str(rule.alias))
        names = [str(symbol.name) for symbol in rule.expansion]
        if len(names) > len(longest.get(key, [])):
            longest[key] = names
    return frozenset(
        key
        for key, names in longest.items()
        if names
        and _is_keyword(names[0])
        and sum(
            1
            for at in range(1, len(names))
            if _is_keyword(names[at]) and not _is_keyword(names[at - 1])
        )
        >= 2
    )


#: production -> (the text before the construct inside a phase body, its
#: head, its clauses each with whether the production lets it be left out,
#: the text after it, and the sequence a designer is shown). Each witness
#: parses whole as its production (`test_each_clause_witness_is_its_production`),
#: so a mutation of it is a mutation of that construct and of no other.
_CLAUSE_WITNESSES: dict[
    tuple[str, str | None], tuple[str, str, tuple[tuple[str, bool], ...], str, str]
] = {
    ("round_stmt", "round_stmt"): (
        "",
        "round t",
        (
            ("from 0", False),
            ("over players where active[player]", False),
            ("source hand", False),
            ("into trick_pile", False),
            ("winner highest_of_led_suit", False),
            ("trump hearts", True),
            ("early on_play", True),
        ),
        "",
        "`round ... from ... over ... source ... into ... winner ... [trump ...] [early ...]`",
    ),
    ("climb_stmt", "climb_stmt"): (
        "",
        "round climb play",
        (
            ("from leader", False),
            ("over players", False),
            ("source hand", False),
            ("into trick_pile", False),
            ("combinations lead_options", False),
            ("follows follow_options", False),
            ("until done", False),
            ("before asking s { skip to next hand }", True),
        ),
        "",
        "`round climb ... from ... over ... source ... into ... combinations ... "
        "follows ... until ... [before ...]`",
    ),
    ("turns_stmt", None): (
        "",
        "turns t",
        (
            ("from 0", False),
            ("over players", False),
            ("until n > 3", False),
            ("again go", True),
        ),
        " { skip to next hand }",
        "`turns ... from ... over ... until ... [again ...] { ... }`",
    ),
    ("if_expr", None): (
        "let v = ",
        "if n > 1",
        (("then 2", False), ("else 3", False)),
        "",
        "`if ... then ... [elif ... then ...] else ...`",
    ),
    ("choose_expr", "choose_integer"): (
        "let v = ",
        "choose integer in 1 .. 5",
        (("up to 3", True), ("excluding 2", True)),
        "",
        "`choose integer in ... .. ... [up to ...] [excluding ...]`",
    ),
    ("agg_query", "agg_sum"): (
        "let v = ",
        "sum of card_points(card)",
        (("over cards in hand", False), ("where is_trump(card)", True)),
        "",
        "`sum of ... over cards in ... [where ...]`",
    ),
    ("agg_query", "agg_order"): (
        "let v = ",
        "highest card_points(card)",
        (("over cards in hand", False), ("where is_trump(card)", True), ("or 0", False)),
        "",
        "`highest ... over cards in ... [where ...] or ...`",
    ),
    ("agg_query", "agg_subset_sum"): (
        "let v = ",
        "sum of size(cards)",
        (("over subsets of 2 cards in hand", False), ("where valid(cards)", True)),
        "",
        "`sum of ... over subsets ... [where ...]`",
    ),
    ("agg_query", "agg_subset_order"): (
        "let v = ",
        "highest size(cards)",
        (
            ("over subsets of 2 cards in hand", False),
            ("where valid(cards)", True),
            ("or 0", False),
        ),
        "",
        "`highest ... over subsets ... [where ...] or ...`",
    ),
    ("quantifier", "q_any_in"): (
        "let v = ",
        "any c",
        (("in hand", False), ("where p(c)", False)),
        "",
        "`any ... in ... where ...`",
    ),
    ("quantifier", "q_all_in"): (
        "let v = ",
        "all c",
        (("in hand", False), ("where p(c)", False)),
        "",
        "`all ... in ... where ...`",
    ),
    ("quantifier", "q_count_in"): (
        "let v = ",
        "number of c",
        (("in hand", False), ("where p(c)", False)),
        "",
        "`number of ... in ... where ...`",
    ),
}

_CLAUSE_GAME = "game G {{\n  players: 2\n  phase p {{\n    {body}\n    skip to next hand\n  }}\n  winner: highest n\n}}\n"


def _clause_text(key: tuple[str, str | None], clauses: list[str]) -> str:
    before, head, _, after, _ = _CLAUSE_WITNESSES[key]
    return _CLAUSE_GAME.format(body=f"{before}{head} {' '.join(clauses)}{after}")


def test_the_construct_axis_is_the_grammars_own() -> None:
    """Anti-vacuity on the recount, and the pin that a production of this
    shape cannot exist with no sentence: the renderer derives its forms from
    the same compiled rules, and the two must name the same productions.

    red under: in `parse._clause_forms`, raise the threshold of introducers
    from two to three -- the trick, climbing and `turns` forms stay, the
    expression forms vanish, and the equality below names them.
    """
    axis = _clause_productions()
    assert {("round_stmt", "round_stmt"), ("climb_stmt", "climb_stmt"), ("turns_stmt", None)} <= axis
    assert set(parse._clause_forms()) == axis


def test_every_construct_on_the_axis_has_a_witness() -> None:
    """A production the grammar gains with clauses in a fixed sequence
    arrives as a failure here, not as an unwitnessed row."""
    assert set(_CLAUSE_WITNESSES) == _clause_productions()


@pytest.mark.parametrize("key", sorted(_CLAUSE_WITNESSES, key=str))
def test_each_clause_witness_is_its_production(key: tuple[str, str | None]) -> None:
    _, _, clauses, _, _ = _CLAUSE_WITNESSES[key]
    tree = parse.parse_to_tree(_clause_text(key, [text for text, _ in clauses]), "w.cardlang")
    data = {str(sub.data) for sub in tree.iter_subtrees()}
    assert (key[1] or key[0]) in data, (key, sorted(data))


#: The outcome a mutation earns: the sequence sentence, standing on the
#: misplaced keyword (`SENTENCE`); the refusal the parser makes, told as
#: before (`REFUSED`); or no refusal, the text being another sentence of the
#: language (`PARSES`).
SENTENCE, REFUSED, PARSES = "sentence", "refused", "parses"

#: The cells that earn the sentence and are not told it, each class with
#: the issue that tells it.
_CONSTRUCT_ENDED = (
    "a clause written after a construct that may end there is read as the "
    "start of what follows it, so no construct is held where the refusal "
    "falls (issue #1167)"
)
_LEFT_OUT_LAST = (
    "a required last clause left out, with no body after it, is refused at "
    "the word after the construct, which introduces none of its clauses "
    "(issue #1169)"
)

_Key = tuple[str, str | None]


def _held_after(clauses: tuple[tuple[str, bool], ...], after: str, k: int) -> bool:
    """Whether the construct cannot end once clause `k` is written: a clause
    it requires is still to come, or its `{` body is. Where it can end, a
    clause keyword after it is read as the start of what follows -- every
    clause keyword is also a name -- and the refusal falls past it."""
    return any(not optional for _, optional in clauses[k + 1 :]) or bool(after)


#: Cells where the mutated text is another sentence of the language, so
#: nothing is refused. The quantifier's `in` and `where` are also operators
#: of its own operands: `any c where p(c) in hand` is `any c where` over the
#: membership `p(c) in hand`, `hand in hand` is a membership, and
#: `hand where p(c) where p(c)` is the domain `hand where p(c)` with its own
#: condition. An ordering aggregate's `or` is also the Boolean `or` of its
#: condition: `where is_trump(card) or 0 or 0` is a condition and a default.
_READ_AS_ANOTHER_SENTENCE = {
    **{
        f"{alias}-{mutation}": PARSES
        for alias in ("q_any_in", "q_all_in", "q_count_in")
        for mutation in ("swap-0", "delete-0", "duplicate-0", "duplicate-1")
    },
    "agg_order-duplicate-2": PARSES,
    "agg_subset_order-duplicate-2": PARSES,
}


def _clause_cells() -> list[tuple[_Key, str, str, int, list[str], str, str]]:
    """construct x mutation x clause, each with the outcome it earns and,
    where that outcome is not told yet, the reason. The mutation axis is
    closed here: a clause swapped with the next, left out, written twice,
    and two controls that break its operand instead."""
    cells: list[tuple[_Key, str, str, int, list[str], str, str]] = []
    for key, (_, _, clauses, after, _) in sorted(_CLAUSE_WITNESSES.items(), key=lambda kv: str(kv[0])):
        texts = [text for text, _ in clauses]
        name = key[1] or key[0]

        def cell(mutation: str, k: int, mutated: list[str], expected: str, deferred: str = "") -> None:
            cell_id = f"{name}-{mutation}-{k}"
            if cell_id in _READ_AS_ANOTHER_SENTENCE:
                expected, deferred = _READ_AS_ANOTHER_SENTENCE[cell_id], ""
            cells.append((key, cell_id, mutation, k, mutated, expected, deferred))

        for k in range(len(clauses) - 1):
            swapped = texts[:k] + [texts[k + 1], texts[k]] + texts[k + 2 :]
            held = not clauses[k][1] or _held_after(clauses, after, k + 1)
            cell("swap", k, swapped, SENTENCE, "" if held else _CONSTRUCT_ENDED)
        for k, (text, optional) in enumerate(clauses):
            if optional:
                cell("delete", k, texts[:k] + texts[k + 1 :], PARSES)
            else:
                last = k == len(clauses) - 1 and not after
                cell("delete", k, texts[:k] + texts[k + 1 :], SENTENCE, _LEFT_OUT_LAST if last else "")
            ended = "" if _held_after(clauses, after, k) else _CONSTRUCT_ENDED
            cell("duplicate", k, texts[: k + 1] + texts[k:], SENTENCE, ended)
            word, _, operand = text.partition(" ")
            cell("unfinished", k, texts[:k] + [f"{text} +"] + texts[k + 1 :], REFUSED)
            cell("unclosed", k, texts[:k] + [f"{word} ({operand}"] + texts[k + 1 :], REFUSED)
    return cells


def _measure(key: _Key, mutated: list[str]) -> tuple[str, str]:
    try:
        parse.parse_to_tree(_clause_text(key, mutated), "m.cardlang")
    except DiagnosticError as exc:
        diagnostic = exc.diagnostic
        if diagnostic.code.slug in _SEQUENCE_CODES:
            return SENTENCE, diagnostic.message
        return REFUSED, diagnostic.message
    return PARSES, ""


#: The codes a clause-sequence sentence is told under: the repeat of a clause
#: asks the designer to drop it, every other slip to move or write a clause.
_SEQUENCE_CODES = ("clause-out-of-place", "written-twice")


_CLAUSE_CELLS = [
    pytest.param(
        key,
        mutation,
        k,
        mutated,
        expected,
        id=cell_id,
        marks=[pytest.mark.xfail(strict=True, raises=AssertionError, reason=deferred)] if deferred else [],
    )
    for key, cell_id, mutation, k, mutated, expected, deferred in _clause_cells()
]


@pytest.mark.parametrize("key,mutation,k,mutated,expected", _CLAUSE_CELLS)
def test_a_clause_out_of_its_place_is_told_the_sequence(
    key: _Key, mutation: str, k: int, mutated: list[str], expected: str
) -> None:
    """construct x mutation, over both derived and closed axes.

    The sentence is earned where the parser holds the construct open between
    two clauses and the word refused introduces one of its clauses; it then
    replaces the expectation clause, whose words continue the operand the
    designer finished. A control's failure is inside an operand, so it keeps
    the refusal the parser makes.
    """
    _, _, clauses, _, sequence = _CLAUSE_WITNESSES[key]
    told, message = _measure(key, mutated)
    assert told == expected, f"{expected} expected, {told} told: {message}"
    if expected != SENTENCE:
        return
    assert sequence in message, message
    assert "; expected" not in message, message
    for noun in _ENGINE_NOUNS:
        assert noun.lower() not in message.lower(), message
    assert "`...`" not in message, message
    first = [text.split(" ")[0] for text, _ in clauses]
    if mutation == "duplicate" and key not in _enclosable_productions():
        assert message.startswith(f"syntax error: unexpected `{first[k]}`;"), message
        assert f"and `{first[k]} " in message and message.endswith("is written once"), message
        assert _code_of(key, mutated) == "written-twice", message
    elif mutation == "duplicate":
        due = next(j for j in range(k + 1, len(clauses)) if not clauses[j][1])
        assert message.startswith(f"syntax error: unexpected `{first[k]}`;"), message
        # The repeat begins a clause the printed sequence shows before the
        # one owed, so the clause owed is said to be due where it stands.
        assert f", so `{first[due]} " in message, message
        assert message.endswith(f"is due where this `{first[k]}` stands"), message
        assert _code_of(key, mutated) == "clause-out-of-place", message
    else:
        assert _code_of(key, mutated) == "clause-out-of-place", message
        stands = first[k + 1] if k + 1 < len(first) else "{"
        assert message.startswith(f"syntax error: unexpected `{stands}`"), message
        assert f", so `{first[k]} " in message, message
        assert f"comes before `{stands}" in message, message


#: The most plausible wrong sentences around a clause sequence, each with the
#: outcome it earns and a fragment its message carries.
_CLAUSE_MISUSES: dict[str, tuple[str, str, str]] = {
    # A clause keyword misspelled is still the near miss's: the word nearly
    # spells the keyword due there, and the offer is the fix.
    "a clause keyword misspelled": (
        "turns t from 0 ovr players until n > 3 { skip to next hand }",
        "misspelled-keyword",
        "unexpected `ovr`",
    ),
    # A clause of ANOTHER construct names no clause of this one, so the
    # sequence of this one is not what the word is out of place in.
    "a climbing round's clause in a trick round": (
        "round t from 0 over players combinations lead_options source hand "
        "into trick_pile winner highest_of_led_suit",
        "syntax-error",
        "unexpected `combinations`",
    ),
    "a clause no construct has, nearly spelling one this construct has": (
        "round t from 0 over players outcome x source hand into trick_pile "
        "winner highest_of_led_suit",
        "misspelled-keyword",
        "unexpected `outcome`",
    ),
    # Every clause keyword is also a name. Written as an operand it IS one,
    # and nothing is refused.
    "a clause keyword written as a name": (
        "turns t from source over players until n > 3 { skip to next hand }",
        "parses",
        "",
    ),
    # A clause keyword absorbed into an operand left unfinished: the parser
    # reads `until` as a name after the `+`, so the clause it asks for is one
    # the designer wrote, and the sequence sentence would contradict the line.
    "a clause keyword absorbed into an unfinished operand": (
        "turns t from 0 over players + until n > 3 again go { skip to next hand }",
        "syntax-error",
        "unexpected `n`",
    ),
    # Nested constructs: the innermost one held open is the one named.
    "a trick round inside a `turns` body": (
        "turns t from 0 over players until n > 3 { round x from 0 source hand "
        "over players into trick_pile winner w }",
        "clause-out-of-place",
        "`round ... from ... over ... source ... into ... winner ... [trump ...] "
        "[early ...]` (a clause in `[ ]` may be left out), so `over ...` comes before `source`",
    ),
    "an `if` inside the clause of another `if`": (
        "let v = if n > 1 then (if n > 2 else 3 then 4) else 5",
        "clause-out-of-place",
        "unexpected `else`; `if` is written `if ... then ... [elif ... then ...] else ...` (a clause in "
        "`[ ]` may be left out or written more than once), so `then ...` comes before `else`",
    ),
    # A construct whose alternatives share their opening: both sequences
    # are named, and the clause due is spelled by the keyword they share.
    "a `sum of` whose alternatives are both open": (
        "let v = sum of card_points(card) where is_trump(card) over cards in hand",
        "clause-out-of-place",
        "`sum of ... over cards in ... [where ...]`; or as `sum of ... over subsets ... "
        "[where ...]` (a clause in `[ ]` may be left out), so `over ...` comes before `where`",
    ),
}


def _misuse_outcome(source: str, start: str = "start") -> tuple[str, str]:
    try:
        parse.parse_to_tree(source, "m.cardlang", start=start)
    except DiagnosticError as exc:
        return exc.diagnostic.code.slug, exc.diagnostic.message
    return "parses", ""


@pytest.mark.parametrize("misuse", sorted(_CLAUSE_MISUSES))
def test_a_misuse_around_a_clause_sequence_is_told_its_own_fix(misuse: str) -> None:
    body, code, fragment = _CLAUSE_MISUSES[misuse]
    told, message = _misuse_outcome(_CLAUSE_GAME.format(body=body))
    assert told == code, f"{misuse}: {code} expected, {told} told: {message}"
    assert fragment in message, f"{misuse}: {fragment!r} not in {message!r}"


def test_a_construct_at_end_of_file_is_told_the_block_it_is_in() -> None:
    """End of file is no clause keyword, so no sequence is told; the open
    block is the site."""
    told, message = _misuse_outcome("game G {\n  players: 2\n  phase p {\n    round t from 0 over players")
    assert told == "syntax-error", message
    assert message == (
        "syntax error: unexpected end of file; the `phase {` block opened on line 3 is never closed"
    ), message


def test_a_clause_out_of_place_in_an_unclosed_block_is_told_both() -> None:
    """The open block names a site and the sequence names the clause due:
    each is true and neither answers the other, so both stand, the block
    first as the expectation clause it replaces would have stood."""
    told, message = _misuse_outcome(
        "game G {\n  players: 2\n  phase p {\n"
        "    turns t from 0 until n > 3 over players { skip to next hand }\n"
        "  winner: highest n\n}\n"
    )
    assert told == "clause-out-of-place", message
    assert message == (
        "syntax error: unexpected `until`; the `phase {` block opened on line 3 is "
        "never closed; `turns` is written `turns ... from ... over ... until ... "
        "[again ...] { ... }` (a clause in `[ ]` may be left out), so `over ...` "
        "comes before `until`"
    ), message


def test_a_library_is_told_the_sequence_as_a_game_is() -> None:
    """The library entry point: a family library's `turns` with its `until`
    written before its `over`, as Stud's betting street would be."""
    told, message = _misuse_outcome(
        "library L {\n  procedure street(first : Player) {\n"
        "    turns seat from first until n > 3 over players { skip to next hand }\n"
        "  }\n}\n",
        start="library",
    )
    assert told == "clause-out-of-place", message
    assert "so `over ...` comes before `until`" in message, message


def _brace_headers() -> set[tuple[str, str | None]]:
    """The neighbouring axis: every production off the construct axis that
    leads with a keyword and opens a `{` body, recounted from the compiled
    rules."""
    grouped: dict[tuple[str, str | None], list[tuple[str, ...]]] = {}
    for rule in parse._parser().rules:
        alias = None if rule.alias is None else str(rule.alias)
        grouped.setdefault((str(rule.origin.name), alias), []).append(
            tuple(str(symbol.name) for symbol in rule.expansion)
        )
    headers = set()
    for key, expansions in grouped.items():
        full = max(expansions, key=len)
        if not full or not _is_keyword(full[0]) or key in _clause_productions():
            continue
        if any(parse._spelling(parse._designer_word(name)) == "{" for name in full):
            headers.add(key)
    return headers


#: Why a brace header is told no clause sequence. HEADER: a name, a
#: parameter list or a condition, then its body -- no two clauses a
#: designer could write out of their place. SUB_RULE: clauses introduced
#: through rules of their own (`phase`'s `-> outcome { }` and `repeat until`,
#: `move_type`'s `wager`/`concession`, `when:` and `effect { }`), which the
#: production's own expansion does not spell, so the parser's items for the
#: construct hold no keyword to name; recorded in _NEIGHBOUR_WITNESSES.
HEADER, SUB_RULE = "header", "sub-rule"

_BRACE_HEADER_KINDS: dict[tuple[str, str | None], str] = {
    ("after_each", None): HEADER,
    ("as_block", None): HEADER,
    ("before_each", None): HEADER,
    ("card_points_table", None): HEADER,
    ("combinations_def", None): HEADER,
    ("else_block", None): HEADER,
    ("game", None): HEADER,
    ("hosted_poll", None): HEADER,
    ("if_stmt", None): HEADER,
    ("library", None): HEADER,
    ("mode_def", None): HEADER,
    ("move_effect", None): HEADER,
    ("move_type_def", None): SUB_RULE,
    ("phase", None): SUB_RULE,
    ("positions", None): HEADER,
    ("primitives_block", None): HEADER,
    ("procedure_def", None): HEADER,
    ("repeat_until", None): HEADER,
    ("requires_block", None): HEADER,
    ("rule_def", None): HEADER,
    ("state_block", None): HEADER,
    ("zones", None): HEADER,
}


def test_every_brace_header_has_an_authored_kind() -> None:
    """The neighbouring axis is the grammar's own: a production that opens a
    body and gains no kind here reddens, so its clauses are decided, not
    passed over.

    red under: in cardlang/grammar/cardlang.lark, write `zones` without its
    braces (`zones: _ZONES_KW zone_decl*`) -- the axis loses a member its
    table names."""
    assert _brace_headers() == set(_BRACE_HEADER_KINDS)


_SUB_RULE_ISSUE = (
    "clauses introduced through a rule of their own are told no sequence "
    "(issue #1168)"
)

#: Constructs whose clauses come through sub-rules, each with one clause
#: written out of its place and what the designer is told: the sequence is
#: what they should be told, so each is a strict expected failure.
_NEIGHBOUR_WITNESSES: dict[str, tuple[str, str]] = {
    "phase: `repeat until` before `-> outcome { }`": (
        "game G {\n  players: 2\n  phase p repeat until n > 3 -> outcome { won } {\n"
        "    skip to next hand\n  }\n  winner: highest n\n}\n",
        "syntax error: unexpected `>`; expected `all`, `(` or `-`, among others",
    ),
    "move_type: `when:` after `effect { }`": (
        "game G {\n  players: 2\n  phase p {\n    legal_moves: [m]\n    skip to next hand\n  }\n"
        "  winner: highest n\n}\nmove_type m { effect { n := 1 } when: n > 0 }\n",
        "syntax error: unexpected `when`; expected a closing `}`",
    ),
    "move: `where` after the destination": (
        "game G {\n  players: 2\n  phase p {\n    move 1 card from deck to hand[0] where is_trump(card)\n"
        "  }\n  winner: highest n\n}\n",
        "syntax error: unexpected `is_trump`; expected `produces`, `:=`, `+=` or `-=` or `[`",
    ),
    "move: the destination before `from`": (
        "game G {\n  players: 2\n  phase p {\n    move 1 card to hand[0] from deck\n"
        "  }\n  winner: highest n\n}\n",
        "syntax error: unexpected `deck`; expected `produces`, `:=`, `+=` or `-=` or `[`",
    ),
}


@pytest.mark.parametrize("witness", sorted(_NEIGHBOUR_WITNESSES))
def test_a_sub_rule_clause_out_of_place_is_told_today(witness: str) -> None:
    """What the designer is told today, pinned so a change to it is seen."""
    source, today = _NEIGHBOUR_WITNESSES[witness]
    told, message = _misuse_outcome(source)
    assert (told, message) == ("syntax-error", today)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=_SUB_RULE_ISSUE)
@pytest.mark.parametrize("witness", sorted(_NEIGHBOUR_WITNESSES))
def test_a_sub_rule_clause_out_of_place_is_told_the_sequence(witness: str) -> None:
    source, _ = _NEIGHBOUR_WITNESSES[witness]
    told, _message = _misuse_outcome(source)
    assert told == "clause-out-of-place"


def _code_of(key: _Key, mutated: list[str]) -> str:
    try:
        parse.parse_to_tree(_clause_text(key, mutated), "m.cardlang")
    except DiagnosticError as exc:
        return exc.diagnostic.code.slug
    return ""


# --------------------------------------------------------------------------
# Axis (g): a construct inside another construct's clause.
# --------------------------------------------------------------------------


def _enclosable_productions() -> frozenset[_Key]:
    """The constructs that can stand where a keyword follows them in an
    enclosing rule, recounted from the compiled rules: every clause
    construct reachable from an operand that a keyword follows. A word
    refused after such a construct may be the enclosing rule's."""
    expansions: dict[str, list[tuple[str, ...]]] = {}
    keys: dict[str, set[_Key]] = {}
    for rule in parse._parser().rules:
        origin = str(rule.origin.name)
        expansions.setdefault(origin, []).append(tuple(str(symbol.name) for symbol in rule.expansion))
        keys.setdefault(origin, set()).add((origin, None if rule.alias is None else str(rule.alias)))
    todo = [
        names[at]
        for each in expansions.values()
        for names in each
        for at in range(len(names) - 1)
        if names[at] in expansions and _is_keyword(names[at + 1])
    ]
    seen: set[str] = set()
    while todo:
        origin = todo.pop()
        if origin in seen:
            continue
        seen.add(origin)
        todo.extend(name for names in expansions[origin] for name in names if name in expansions)
    return frozenset(key for origin in seen for key in keys[origin] if key in _clause_productions())


def _keyword_run(text: str) -> tuple[str, str]:
    """A clause's text split into its leading keywords and its operand."""
    words = text.split(" ")
    at = 0
    while at < len(words) and words[at] in parse._keyword_words():
        at += 1
    return " ".join(words[:at]), " ".join(words[at:])


def _whole(key: _Key, clauses: list[str]) -> str:
    _, head, _, _, _ = _CLAUSE_WITNESSES[key]
    return f"{head} {' '.join(clauses)}"


def _parses(source: str) -> bool:
    try:
        parse.parse_to_tree(source, "m.cardlang")
    except DiagnosticError:
        return False
    return True


def _infix_keywords() -> frozenset[str]:
    """Keywords that are also infix operators inside an operand -- a keyword
    terminal standing alone between two operands in some compiled
    expansion. A clause keyword respelled as one of them joins the operand
    before it (`hand in p(c)` is a membership), so the text is another
    reading and the refusal stands past the word."""
    parser = parse._parser()
    operands = {str(rule.origin.name) for rule in parser.rules}
    spelled = {str(t.name): parse._spelling(parse._render_terminal(t) or "") for t in parser.terminals}
    return frozenset(
        spelled[names[1]]
        for rule in parser.rules
        if len(names := [str(symbol.name) for symbol in rule.expansion]) == 3
        and names[0] in operands
        and names[2] in operands
        and spelled.get(names[1], "") in parse._keyword_words()
    )

#: The slips of the inner construct: its last required clause left out, or
#: that clause's keyword spelled as its first clause's; and the slip of the
#: outer one, its clause before the slot written again after the inner
#: construct, which may end there.
_NESTING_SLIPS = ("inner-left-out", "inner-first-for-due", "outer-again")


_OWED_SPELLED_INSIDE = (
    "the clause owed is spelled inside a value nested in the construct, and the "
    "check that withholds a sentence contradicting the line reads lexemes, not "
    "nesting (issue #1172)"
)


def _closing(firsts: list[str], word: str, owed: int) -> str:
    """How a sentence closes where `owed` is the clause owed and `word` the
    word refused: where every clause the word begins stands before the one
    owed in the sequence printed, "comes before" would read as contradicting
    it, so the clause is said to be due where the word stands."""
    places = [at for at, first in enumerate(firsts) if first == word]
    return "due" if places and all(at < owed for at in places) else "before"


def _nesting_cells() -> list[tuple[str, str, str, str]]:
    """inner construct x outer construct x clause slot x slip, each with the
    word refused and what it earns. The slot is any outer clause; a
    combination whose unslipped text does not parse is not a nesting the
    language has, and is left out."""
    cells: list[tuple[str, str, str, str]] = []
    enclosable = _enclosable_productions()
    for inner in sorted(enclosable & set(_CLAUSE_WITNESSES), key=str):
        _, _, inner_clauses, _, _ = _CLAUSE_WITNESSES[inner]
        texts = [text for text, _ in inner_clauses]
        due = max((j for j, (_, optional) in enumerate(inner_clauses) if not optional), default=0)
        inner_first = [_keyword_run(text)[0].split(" ")[0] for text in texts]
        lead = _keyword_run(_CLAUSE_WITNESSES[inner][1])[0]
        for outer, (before, head, clauses, after, _) in sorted(_CLAUSE_WITNESSES.items(), key=lambda kv: str(kv[0])):
            outer_texts = [text for text, _ in clauses]
            outer_first = [_keyword_run(text)[0].split(" ")[0] for text in outer_texts]
            for slot, text in enumerate(outer_texts):
                keyword, _ = _keyword_run(text)

                def at_slot(inner_text: str, extra: str = "") -> str:
                    body = outer_texts[:slot] + [f"{keyword} {inner_text}{extra}"] + outer_texts[slot + 1 :]
                    return _CLAUSE_GAME.format(body=f"{before}{head} {' '.join(body)}{after}")

                if not _parses(at_slot(_whole(inner, texts))):
                    continue
                name = f"{inner[1] or inner[0]}-in-{outer[1] or outer[0]}-{slot}"
                following = outer_first[slot + 1] if slot + 1 < len(outer_first) else ("{" if after else "")
                # The enclosing construct's next keyword being the clause the
                # inner one owes, the inner construct takes it, and the text is
                # no longer this slip.
                if due > 0 and following != inner_first[due]:
                    left_out = texts[:due] + texts[due + 1 :]
                    told = (
                        f"{lead}|{inner_first[due]}|{following}|{_closing(inner_first, following, due)}"
                        if following in inner_first
                        else ""
                    )
                    cells.append((f"{name}-inner-left-out", at_slot(_whole(inner, left_out)), told, ""))
                if due > 0:
                    _, operand = _keyword_run(texts[due])
                    respelled = texts[:due] + [f"{inner_first[0]} {operand}"] + texts[due + 1 :]
                    # A first keyword that is also an operator joins the operand
                    # before it, and the text is another reading, not this slip.
                    source = at_slot(_whole(inner, respelled))
                    told = f"{lead}|{inner_first[due]}|{inner_first[0]}|{_closing(inner_first, inner_first[0], due)}"
                    if inner_first[0] in _infix_keywords():
                        slipped = source.index(_whole(inner, respelled)) + len(_whole(inner, respelled[:due])) + 1
                        told = f"past|{slipped}"
                    cells.append((f"{name}-inner-first-for-due", source, told, ""))
                if slot > 0:
                    # The inner construct written with its required clauses only,
                    # so that where an optional one may follow, it may end here.
                    shortest = [text for text, optional in inner_clauses if not optional]
                    may_end = any(optional for _, optional in inner_clauses[due + 1 :]) if inner_clauses else False
                    word = outer_first[slot - 1]
                    told = ""
                    if word in inner_first and may_end:
                        told = ""
                    elif _held_after(clauses, after, slot) and outer not in enclosable:
                        told = "once"
                    elif _held_after(clauses, after, slot):
                        owed = next(j for j in range(slot + 1, len(clauses)) if not clauses[j][1])
                        told = f"{_keyword_run(head)[0]}|{outer_first[owed]}|{word}|{_closing(outer_first, word, owed)}"
                    spelled_inside = told.count("|") == 3 and told.split("|")[1] in _whole(inner, shortest).split(" ")
                    cells.append(
                        (
                            f"{name}-outer-again",
                            at_slot(_whole(inner, shortest), f" {outer_texts[slot - 1]}"),
                            told,
                            _OWED_SPELLED_INSIDE if spelled_inside else "",
                        )
                    )
    return cells


@pytest.mark.parametrize(
    "source,told",
    [
        pytest.param(
            s, t, id=i,
            marks=[pytest.mark.xfail(strict=True, raises=AssertionError, reason=d)] if d else [],
        )
        for i, s, t, d in _nesting_cells()
    ],
)
def test_a_construct_inside_another_is_told_only_what_is_true_of_it(source: str, told: str) -> None:
    """A slip inside a construct written in another construct's clause.

    Where the inner construct still owes a required clause, the word refused
    stands where that clause is owed whichever construct the designer meant
    it for, so the inner construct's sentence is true: it is told, naming
    the clause owed. Where the inner construct may end, the word may be the
    enclosing construct's as well as the inner one's, so no sentence is
    told unless the inner construct has no clause the word begins, and the
    outer one cannot itself stand in a clause: then the repeat is the outer
    construct's. An empty expectation is today's refusal, unchanged."""
    try:
        parse.parse_to_tree(source, "m.cardlang")
    except DiagnosticError as exc:
        code, message = exc.diagnostic.code.slug, exc.diagnostic.message
        refused = exc.diagnostic.span.start if exc.diagnostic.span else -1
    else:
        code, message, refused = "", "", -1
    if not told:
        assert code not in _SEQUENCE_CODES, message
        return
    if told.startswith("past|"):
        assert code not in _SEQUENCE_CODES, message
        assert refused > int(told.split("|")[1]), (refused, message)
        return
    if told == "once":
        assert code == "written-twice" and message.endswith("is written once"), message
        return
    lead, owed, word, closing = told.split("|")
    assert code == "clause-out-of-place", message
    assert message.startswith(f"syntax error: unexpected `{word}`; `{lead}` is written"), message
    ending = f"is due where this `{word}` stands" if closing == "due" else f"comes before `{word}`"
    assert f", so `{owed} " in message and message.endswith(ending), message


def test_the_nesting_axis_is_not_empty_and_the_enclosable_set_is_the_renderers() -> None:
    """Anti-vacuity: every enclosable construct nests somewhere, and the
    renderer's enclosable set is the recount's.

    red under: in `parse._enclosable_forms`, count an operand whatever
    follows it -- the statement constructs join the set."""
    cells = _nesting_cells()
    nested = {cell_id.split("-in-")[0] for cell_id, _, _, _ in cells}
    assert nested == {key[1] or key[0] for key in _enclosable_productions() & set(_CLAUSE_WITNESSES)}
    assert set(parse._enclosable_forms()) == _enclosable_productions()


# --------------------------------------------------------------------------
# The sentence's own decisions, each pinned by a cell its plant reddens.
# --------------------------------------------------------------------------

_SEQUENCE_PINS: dict[str, tuple[str, str]] = {
    # The `{` that opens a body arrives while a required clause is owed.
    # red under: drop the `{` from `_ClauseForm.stops` in cardlang/parse.py.
    "a body opened with `until` left out": (
        "turns t from 0 over players { skip to next hand }",
        "unexpected `{`; `turns` is written `turns ... from ... over ... until ... [again ...] "
        "{ ... }` (a clause in `[ ]` may be left out), so `until ...` comes before `{`",
    ),
    # A `{` inside the body is no clause of the construct.
    # red under: in `parse._clause_sentence`, keep an item whose next symbol is
    # not one of the construct's stops.
    "a stray `{` inside the body": (
        "turns t from 0 over players until n > 3 { { skip to next hand }",
        "",
    ),
    # Two keywords of one clause: the word stands inside the clause, not
    # between two.
    # red under: the plant above together with returning `once` for an
    # enclosable construct in `parse._clause_tail`; either alone leaves it
    # silent, since `sum of` owes nothing.
    "a clause's first keyword written twice in a row": (
        "let v = sum of card_points(card) over over cards in hand",
        "",
    ),
    # The clause owed is spelled earlier in the construct, read there as a
    # name: asking for it would contradict the line.
    # red under: drop the `written_here` check in `parse._clause_tail`.
    "a clause keyword read as a name inside an operand": (
        "turns t from 0 + over until n > 3 { skip to next hand }",
        "",
    ),
    # Two constructs held: the innermost one is the one a sentence may name,
    # and here it may end, so the word may be either's.
    # red under: in `parse._clause_sentence`, take the outermost start.
    "a clause repeated after a construct that may end inside it": (
        "turns t from 0 over players until sum of card_points(card) over cards in hand over players { skip to next hand }",
        "",
    ),
    # An `if` with an `elif`: the sequence renders the repeatable part, and
    # the word stands where `else` is owed.
    # red under: in `parse._ClauseForm.written`, render a repeatable part as an operand.
    "an `if` chain with a `then` where `else` is owed": (
        "let v = if 1 > 2 then 1 elif 2 > 3 then 2 then 4 else 3",
        "unexpected `then`; `if` is written `if ... then ... [elif ... then ...] else ...` "
        "(a clause in `[ ]` may be left out or written more than once), so `else ...` is due where this `then` stands",
    ),
    # Alternatives that share their opening: each is a whole sequence, and
    # the join cannot be read as a clause.
    # red under: join the forms with " or " in `parse._clause_sentence`.
    "an ordering aggregate whose alternatives are both open": (
        "let v = highest card_points(card) where is_trump(card) over cards in hand or 0",
        "unexpected `where`; `highest` is written `highest ... over cards in ... [where ...] or ...`; "
        "or as `highest ... over subsets ... [where ...] or ...` (a clause in `[ ]` may be left out), "
        "so `over ...` comes before `where`",
    ),
}


@pytest.mark.parametrize("pin", sorted(_SEQUENCE_PINS))
def test_each_decision_of_the_sentence_has_its_cell(pin: str) -> None:
    body, expected = _SEQUENCE_PINS[pin]
    told, message = _misuse_outcome(_CLAUSE_GAME.format(body=body))
    if not expected:
        assert told not in _SEQUENCE_CODES, message
        return
    assert told in _SEQUENCE_CODES and message == f"syntax error: {expected}", message


_TWIN_SLIP = "  trump: hearts\n"


def _diagnostic_parser_cells() -> list[tuple[str, str, str]]:
    """For every construct, its first cell told the sentence, once more with a
    line only the Diagnostic Grammar reads earlier in the file, so the
    refusal comes from the composed parser."""
    cells = []
    seen: set[_Key] = set()
    for key, cell_id, _, _, mutated, expected, deferred in _clause_cells():
        if key in seen or expected != SENTENCE or deferred:
            continue
        seen.add(key)
        main = _clause_text(key, mutated)
        cells.append((cell_id, main, main.replace("  players: 2\n", "  players: 2\n" + _TWIN_SLIP, 1)))
    return cells


def _composed(main: str) -> str:
    return main.replace("  players: 2\n", "  players: 2\n" + _TWIN_SLIP, 1)


@pytest.mark.parametrize("pin", sorted(pin for pin, (_, expected) in _SEQUENCE_PINS.items() if expected))
def test_the_composed_parser_tells_each_pinned_sentence(pin: str) -> None:
    """The pins whose construct holds a part the parser generator names
    itself (the `elif` repetition) reach the forms through the composed
    parser's own names.

    red under: in `parse._syntax_error`, read the forms of the main parser
    whichever parser refused."""
    main = _CLAUSE_GAME.format(body=_SEQUENCE_PINS[pin][0])
    assert _misuse_outcome(_composed(main)) == _misuse_outcome(main)


@pytest.mark.parametrize(
    "main,composed", [pytest.param(m, c, id=i) for i, m, c in _diagnostic_parser_cells()]
)
def test_the_composed_parser_tells_the_same_sentence(main: str, composed: str) -> None:
    """Born green under the parser plant: none of these constructs holds a
    part the parser generator names, so the main parser's forms serve both;
    the pinned `elif` cell above is the one that plant reddens.

    red under: in `parse._clause_forms`, raise the threshold of introducers
    from two to three -- the expression forms fall silent under both."""
    told, message = _misuse_outcome(main)
    assert told in _SEQUENCE_CODES, message
    assert _misuse_outcome(composed) == (told, message)


def test_the_diagnostic_parser_cells_cover_every_construct_told_a_sentence() -> None:
    """Every construct some grid cell tells a sentence is crossed with the
    composed parser; a construct no cell tells one has nothing to cross."""
    told = {key[1] or key[0] for key, _, _, _, _, expected, deferred in _clause_cells() if expected == SENTENCE and not deferred}
    assert told
    assert {cell_id.rsplit("-", 2)[0] for cell_id, _, _ in _diagnostic_parser_cells()} == told


def test_no_clause_renders_as_a_bare_ellipsis() -> None:
    """Every clause a sentence can name begins with a word, under both
    parsers' tables: the sentence names an introducer, never a stop that is
    only the `{` of a body, which has no clause to spell. Naming one is
    unreachable as well as unbuilt: the `{` is the last stop of every
    production that has one, so a word at or after the clause due is
    never behind it -- which is why searching the stops instead of the
    introducers for the clause owed leaves this module green.

    red under: in `parse._ClauseForm.clause`, render an operand-only run."""
    for parser in (parse._parser(), parse._diagnostic_parser()):
        for form in parse._clause_forms(parser).values():
            for at in form.introducers:
                assert not form.clause(at).startswith("..."), form.clause(at)
            for at in set(form.stops) - set(form.introducers):
                assert form.first_word(at) == "{", form.full


def test_the_two_parsers_tell_the_same_constructs() -> None:
    """The enclosable set and the keyword words are read from the main
    parser and applied to either parser's forms, so both name the same
    constructs, spelled alike.

    red under: in `parse._clause_forms`, keep the productions only the
    Diagnostic Grammar writes (its `subset_and_reject` refusal joins)."""
    main, composed = parse._clause_forms(), parse._clause_forms(parse._diagnostic_parser())
    assert composed.keys() == main.keys()
    for key, form in main.items():
        assert (composed[key].words, composed[key].optional, composed[key].repeats) == (
            form.words, form.optional, form.repeats
        ), key
