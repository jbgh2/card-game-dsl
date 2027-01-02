"""Parse stage: Lark + Transformer -> typed AST.

The grammar is read at runtime from ``grammar/cardlang.lark`` on the Earley
parser (so ambiguity surfaces as an error during development). A
:class:`_Builder` transformer shapes the parse tree into the frozen
dataclasses in :mod:`cardlang.ast.nodes`, attaching a :class:`Span` to every
node. Positions reported by Lark are 1-based within the DSL text; a
``line_offset`` lifts them back to the original Markdown file.

A handful of private marker dataclasses (``_Deck``, ``_Direction``, …) carry
intermediate results whose Lark rule produces a value the parent rule must
pick out by type — they never escape this module.

Contract (decisions.md "Closed-domain completeness", write-time triage)
-----------------------------------------------------------------------
Assumes:      raw DSL text (Markdown extraction already applied).
Establishes:  a syntactically valid frozen AST; every node carries a
              :class:`Span`. A failure instead reaches the game author in the
              words the DSL itself uses: the lexeme they wrote, quoted; what the
              grammar accepts there rendered through ``_designer_word``,
              which is derived from the terminal table so it cannot drift from
              the grammar; and the block they left open, read from the source's
              own lexemes (``_scan``) rather than from its characters, so a
              brace inside a comment or a text value is not structure and a
              block is named for the keyword that opens it wherever its `{`
              sits. A text the grammar refuses is parsed once more under the
              grammar composed with ``DIAGNOSTIC_GRAMMAR``, whose twins hand
              the builder a ``*_reject`` node that raises the teaching message
              in place of the syntax error; a text neither grammar derives
              reports a syntax error rendered in the main grammar's words —
              the main parser's, or the composed parser's where that read
              further, past a twin's slip, before failing — so no expectation
              it lists names a retired spelling. A word that nearly spells a
              keyword the grammar accepts in its place -- at the failure, or
              before it where the grammar read the word as a name, back to
              the word ending the item before those the parser had in
              progress at the failure -- is refused standing on that word, its
              Near Misses those keywords that, written there, carry the parse
              past the failure with the next refusal told after the word
              (``_misspelled_keyword``). For a word the grammar derives as a
              name, ``keywords_in_place_of`` gives a later pass the keywords
              it nearly spells that the grammar accepts there and derives
              read as those keywords. Past the word refused at and the word
              just before it, both search only words the text writes once,
              and both are bounded by a count of parses, whatever the file's
              size: beyond those two words' own keywords, a refusal's search
              makes at most ``SLIP_PARSES`` and reads at most ``SLIP_WORDS``
              words of the statement or clause it is in, and a check looks up
              at most ``KEYWORD_LOOKUPS`` names; a slip past a bound is
              refused as it would be with no search. Derived and Pinned, by
              tests/test_keyword_near_misses.py, since which words a position
              takes is the grammar's and no type holds it.
              A refusal standing on a clause keyword of the innermost
              construct the refusal's own Earley items hold open between two
              of its clauses, or on the `{` that opens its body, is told that
              construct's clauses in the sequence its production writes
              them, a part some expansion leaves out or repeats bracketed,
              and only what is true of that construct whichever construct
              the word was meant for: the required clause it still owes
              before the word, or, for a construct no enclosing rule can
              follow with a keyword, that the word repeats a clause already
              written (told as `written-twice`). It is checked before the
              misspelled-keyword search, since a word spelling a clause
              keyword exactly is that keyword, and is read from the forms of
              the parser that refused, since the two parsers name their
              generated parts differently. The constructs are
              ``_clause_forms``: every production of the compiled rules that
              leads with a keyword and in which a keyword follows an operand
              at two places or more; ``_enclosable_forms`` are those
              reachable from an operand a keyword follows. A refusal inside
              an operand holds no construct between clauses and is told as
              the parser refused it; so is one past a construct that may end
              there, one on a word no clause of the construct begins with,
              one where the clause owed is spelled earlier in the
              construct's text, and one where an enclosable construct owes
              nothing. Derived and Pinned, by tests/test_parse_diagnostics.py's
              construct and nesting axes, since which productions take
              clauses in sequence, and which can be enclosed, is the
              grammar's.
              No semantic claims —
              names carry no
              [[ref-kind]] yet (``NameRef.ref_kind`` is ``None``) and
              nothing is typed. The `primitives { }` entry's own production
              family is the ONE carrier of a VALUE type's `<...>` spelling:
              it reaches the AST single-element, un-nested and un-optional,
              and every other type position and the phrase form meet a
              span-carrying rejection naming the entry, through the diagnostic
              grammar. The zone ``type_ref``
              and a library's ``require_decl`` carry the OTHER reading of
              `<...>` — an index domain, derived through ``type_args`` — and
              which shapes those admit is resolve's. The block spelling of a
              Kernel Definition Contract's answer reaches the AST lowered: the
              `card_points { }` table is the ``n.FunctionDef`` a designer
              would write by hand, node for node modulo spans, stamped
              ``spelled_as`` with the spelling written, which only a
              refusal's words read.
Now illegal:  ill-formed syntax; it cannot reach any later pass. Also a block
              spelling of a contract answer anywhere below the parser: no
              node or ``Game`` field holds one. Also naming a
              grammar terminal to a designer: a terminal with no word in
              ``_WORD_OVERRIDES`` and no spelling recoverable from its own
              pattern makes ``_parser()`` refuse to build, so no message can
              fall back to a terminal name. Also a clause sequence
              written by hand: a sentence renders the compiled production,
              so none can drift from the grammar. A
              ``Collection<`` spelling, bare or `?`-suffixed, on any
              :class:`~cardlang.ast.nodes.Parameter` outside a
              :class:`~cardlang.ast.nodes.PrimitiveDecl`, or in any
              ``StateDecl`` / ``OutcomeCase``; and, at an
              entry's own slots, an optional, multi-argument, nested or
              optional-element collection. Also
              MUTATING A RETURNED AST: ``parse_text`` is memoized, so two
              callers parsing the same ``(text, source_name, line_offset)``
              receive the SAME object, and one writer would be visible to
              every other holder. A pass that wants to change a node builds a
              new one with ``dataclasses.replace``.

              Four [[owner-guard]]s hold that, each closing a different route, all
              enumerated in tests/test_node_registry.py: ``frozen=True``
              refuses every ordinary ``setattr`` (CPython's frozen
              ``__setattr__`` raises for ANY name on a direct instance, not
              only declared fields); ``slots=True`` additionally refuses
              ``object.__setattr__`` of a NEW name and ``__dict__``/``vars()``
              writes, which a frozen non-slots node would accept; a scrape
              refuses ``object.__setattr__`` of a DECLARED field, the one
              route neither of the others can — it is the same call frozen's
              own ``__init__`` uses, so it is guarded by not appearing at all;
              and a field-type check refuses mutable containers, since a
              ``list`` field would be writable THROUGH the node with no
              ``setattr`` for the other three to catch.

              Sharing itself is not new — ``openspiel/replay.py``'s ``load()``
              has been cached since 2026-06-07. Memoizing here makes it the
              default rather than opt-in, which is what turns those four from
              properties the code happens to have into Owner Guards.
Verified by:  the grammar-ambiguity check (tests/test_grammar_ambiguity.py)
              and the per-construct parse tests; the memo's own liveness and
              key correctness by tests/test_parse.py's caching pins.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import cache, lru_cache
from importlib import resources
from typing import Literal, NoReturn, cast

from lark import Lark, Token, Tree
from lark.exceptions import UnexpectedCharacters, UnexpectedInput, VisitError
from lark.tree import Meta
from lark.visitors import Transformer, v_args

from cardlang.diagnostic_codes import Code
from cardlang.ast import nodes as n
from cardlang.catalogue import ShapePartKind, ShapeQualifierKind
from cardlang.diagnostics import (
    Author,
    Diagnostic,
    DiagnosticBag,
    DiagnosticError,
    Severity,
    Span,
    Told,
    NEAR_MISS_LIMIT,
    near_misses,
    resemblance,
)
from cardlang.extract import FencedBlock

# --- private intermediate markers (never leave this module) ---


@dataclass(frozen=True, slots=True)
class _Deck:
    name: str
    span: Span


@dataclass(frozen=True, slots=True)
class _Pieces:
    name: str
    span: Span


@dataclass(frozen=True, slots=True)
class _Direction:
    value: str
    span: Span


@dataclass(frozen=True, slots=True)
class _Ranking:
    ranks: tuple[str, ...]
    span: Span
    # A `RANKING_CONVENTIONS` key ("aces high", …) when the convention form
    # was written; the parse-level XOR guarantees `ranks` is empty then.
    convention: str | None = None


@dataclass(frozen=True, slots=True)
class _CardPointsElse:
    """The `else:` row of a `card_points { }` block, distinguished from the
    rank rows so the table callback can lift it into the table's
    everything-else value."""

    value: int


@dataclass(frozen=True, slots=True)
class _CardPointsTable:
    """The `card_points { }` clause as written, carried to the game builder,
    which lowers it to the `card_points` answer (`_lower_card_points`)."""

    entries: tuple[n.CardPointsEntry, ...]
    else_value: int | None
    span: Span


@dataclass(frozen=True, slots=True)
class _ShapePhrase:
    """A Combination Shape's phrase, carried to its row: one part with its
    qualifiers, or the two parts of a `with`."""

    parts: tuple[n.ShapePart, ...]
    qualifiers: tuple[ShapeQualifierKind, ...]


@dataclass(frozen=True, slots=True)
class _PrimitiveArrowDecl:
    """A `primitives` entry written with the arrow return spelling, carried
    only far enough for the reject callback to name the offending entry at its
    own span."""

    decl: n.PrimitiveDecl
    span: Span


@dataclass(frozen=True, slots=True)
class _PrimitiveDefaultDecl:
    """A `primitives` entry written with a `= <expr>` default, carried the same
    way and for the same reason as `_PrimitiveArrowDecl`."""

    decl: n.PrimitiveDecl
    span: Span


@dataclass(frozen=True, slots=True)
class _Teams:
    teams: tuple[tuple[int, ...], ...]
    span: Span


@dataclass(frozen=True, slots=True)
class _MaxLength:
    value: int
    span: Span


@dataclass(frozen=True, slots=True)
class _Zones:
    zones: tuple[n.ZoneDecl, ...]
    span: Span


@dataclass(frozen=True, slots=True)
class _Requires:
    decls: tuple[n.ContractRow, ...]
    span: Span


@dataclass(frozen=True, slots=True)
class _Positions:
    positions: tuple[n.PositionDecl, ...]
    span: Span


@dataclass(frozen=True, slots=True)
class _TypeName:
    name: str
    optional: bool


@dataclass(frozen=True, slots=True)
class _Selection:
    mode: str | None
    amount: str | object  # "all" | "one" | Expr
    item: str


@dataclass(frozen=True, slots=True)
class _Dest:
    each: bool
    zone: object  # Expr


@dataclass(frozen=True, slots=True)
class _Vis:
    expr: object  # Expr


@dataclass(frozen=True, slots=True)
class _Lvalue:
    target: n.NameRef
    index: object | None  # Expr | None


@dataclass(frozen=True, slots=True)
class _Constrains:
    move_type: str


@dataclass(frozen=True, slots=True)
class _IfImpossible:
    expr: object  # Expr


@dataclass(frozen=True, slots=True)
class _Exempts:
    expr: object  # Expr


@dataclass(frozen=True, slots=True)
class _SubsetOf:
    """The `of <k> [or more] cards in <zone>` phrase, shared by both subset
    registers so the size clause has one builder rather than one per fold."""

    size_mode: str  # a member of n.SUBSET_SIZE_MODES
    count: object  # Expr
    source: tuple[object, ...]  # one or more Exprs, each a zone reference


@dataclass(frozen=True, slots=True)
class _Elif:
    cond: object  # Expr
    then: object  # Expr


@dataclass(frozen=True, slots=True)
class _ElseBlock:
    body: tuple[object, ...]  # tuple[Stmt, ...]


@dataclass(frozen=True, slots=True)
class _Dist:
    mode: str


@dataclass(frozen=True, slots=True)
class _Where:
    expr: object  # Expr
    joint: bool = False  # `where jointly <pred>` — binds `cards`, not `card`


@dataclass(frozen=True, slots=True)
class _SelectMode:
    mode: str


@dataclass(frozen=True, slots=True)
class _MoveWhen:
    pred: object  # Expr


@dataclass(frozen=True, slots=True)
class _MoveEffect:
    body: tuple[object, ...]


@dataclass(frozen=True, slots=True)
class _MoveStake:
    stake: n.Stake
    span: Span | None


@cache
def _grammar_text() -> str:
    return resources.files("cardlang.grammar").joinpath("cardlang.lark").read_text()


#: The Diagnostic Grammar (`cardlang/grammar/diagnostics.lark`): every
#: reject-with-replacement twin, composed onto the main grammar only inside
#: the failure path of :func:`parse_to_tree`.
DIAGNOSTIC_GRAMMAR = resources.files("cardlang.grammar").joinpath("diagnostics.lark")


@lru_cache(maxsize=1)
def _parser() -> Lark:
    parser = Lark(
        _grammar_text(),
        parser="earley",
        propagate_positions=True,
        maybe_placeholders=True,
        # `start` is a game file; `library` is a library file, a family
        # library or the standard library (decisions.md "Family libraries").
        start=["start", "library"],
    )
    # Every parse crosses this, so a terminal the grammar gains without a
    # designer's word for it cannot wait for a syntax error to be noticed.
    _check_every_terminal_renders(parser.terminals)
    return parser


@lru_cache(maxsize=1)
def _diagnostic_parser() -> Lark:
    """The main grammar with the reject-with-replacement twins composed onto it, for the
    second parse of a text the main grammar refuses. Its terminals are never
    spoken to a designer -- the message a twin raises is the builder's, and a
    text it refuses too reports the main parser's error -- so they need no
    designer's word. A refused text costs a second full parse, and a failure
    is not memoized (`_parse_text_cached` holds results alone), so a caller
    that re-checks a broken file pays both parses each time."""
    return Lark(
        _grammar_text() + "\n" + DIAGNOSTIC_GRAMMAR.read_text(),
        parser="earley",
        propagate_positions=True,
        maybe_placeholders=True,
        start=list(_parser().options.start),
    )


@cache
def _lexer() -> Lark:
    """The same grammar as a standalone lexer, for reading a FAILED parse.

    A syntax error leaves no tree, so the structure a diagnostic describes —
    which braces are open, which words head a block, where a string ends — has
    to be read from the text. Reading it as TOKENS rather than as characters is
    what keeps a `{` inside a comment or a string from counting as structure.

    Context-free, and so wrong about token KINDS: this grammar disambiguates
    `NAME`/`QNOUN`/`CARD_RANK_NAME` by position and a basic
    lexer cannot (tests/test_keyword_anchoring.py). What it settles is what a
    scan needs and no more — each lexeme's offset and text, and the braces and
    string literals, which no other terminal can match.
    """
    return Lark(
        _grammar_text(),
        parser=None,
        lexer="basic",
        propagate_positions=True,
    )


# The grammar's RANK_DIR terminal (`cardlang.lark`, "lowest" | "highest"),
# mapped to the Comprehension `agg` spelling it lowers to. Exhaustive by
# construction: `agg_order` below raises loudly on any key not present here,
# and `test_rank_dir_set_is_pinned` (test_comprehension_aggregators.py)
# reconciles this set against the grammar terminal so a new RANK_DIR token
# cannot land uncovered.
# The order aggregators, spelled exactly as the surface spells them — the
# grammar's RANK_DIR terminal. `Comprehension.agg` stores the token verbatim,
# as `Winner.rank_dir` already did; before, one token had two storage
# conventions depending on which node received it.
RANK_DIRECTIONS: frozenset[str] = frozenset({"highest", "lowest"})


@v_args(meta=True)
class _Builder(Transformer[Token, n.Game]):
    """Turns the Lark tree into AST nodes, threading source location through."""

    def __init__(
        self, source_name: str, line_offset: int, text: str = "", *, author: Author
    ) -> None:
        super().__init__()
        self._source_name = source_name
        self._line_offset = line_offset
        # The parsed text, for the one callback that reads what precedes its
        # own span (`ranking`); empty where no game clause can be parsed.
        self._text = text
        # Whose file the text is: every refusal the builder raises is told to
        # them.
        self._author = author

    def _span(self, meta: Meta) -> Span:
        return Span(
            source_name=self._source_name,
            start=meta.start_pos,
            end=meta.end_pos,
            line=meta.line + self._line_offset,
            column=meta.column,
        )

    def _name(self, token: Token) -> n.NameRef:
        """A name, spanning its own spelling."""
        return n.NameRef(
            str(token),
            span=Span(
                source_name=self._source_name,
                start=int(token.start_pos or 0),
                end=int(token.end_pos or 0),
                line=int(token.line or 0) + self._line_offset,
                column=int(token.column or 0),
            ),
        )

    # --- game-level items ---

    def players_fixed(self, meta: Meta, c: list[Token]) -> n.PlayersSpec:
        return n.PlayersSpec(count=int(c[0]), span=self._span(meta))

    def players(self, meta: Meta, c: list[n.PlayersSpec]) -> n.PlayersSpec:
        # Re-span over the whole clause (`players: …`), not just the spec —
        # the duplicate-clause diagnostic points here.
        return replace(c[0], span=self._span(meta))

    def direction(self, meta: Meta, c: list[Token]) -> _Direction:
        return _Direction(str(c[0]), span=self._span(meta))

    def cards(self, meta: Meta, c: list[Token]) -> _Deck:
        return _Deck(str(c[0]), span=self._span(meta))

    def pieces(self, meta: Meta, c: list[Token]) -> _Pieces:
        return _Pieces(str(c[0]), span=self._span(meta))

    def ranking(self, meta: Meta, c: list[object]) -> _Ranking:
        # The convention forms: `ace-ten` arrives as the RANK_CONV terminal
        # (its hyphen has no enumeration derivation); the space forms
        # (`aces high`, …) arrive as ordinary card_rank NAMEs and are
        # recognized HERE by exact spelling — a grammar alternative would be
        # a real Earley ambiguity against `card_rank+` (see the grammar's
        # `ranking` comment). This reserves the registry keys' spellings in
        # ranking position: an enumeration can never consist of ranks that
        # space-join to a convention name.
        from cardlang.runtime.values import RANKING_CONVENTIONS

        span = self._span(meta)
        # `suit ranking:` is the one game clause whose first word is also a
        # name, so a clause above it left without its value (`uses`,
        # `loser:` ...) takes `suit` as that value and the rest of the
        # line parses as `ranking:` — a whole parse with the clause gone. No
        # sentence of the language puts `suit` before `ranking:` on its line.
        before = self._text[: meta.start_pos].rstrip(" \t")
        if re.search(r"(?<![A-Za-z0-9_])suit\Z", before):
            raise DiagnosticError(
                Told(Diagnostic(
                    Severity.ERROR,
                    "the clause before `suit ranking:` has no value, so it took "
                    "the word `suit` as one — finish that clause",
                    span,
                    code=Code.SYNTAX_ERROR,
                ), self._author)
            )
        if len(c) == 1 and isinstance(c[0], Token) and c[0].type == "RANK_CONV":
            return _Ranking(ranks=(), span=span, convention=str(c[0]))
        words = tuple(str(r) for r in c)
        if " ".join(words) in RANKING_CONVENTIONS:
            return _Ranking(ranks=(), span=span, convention=" ".join(words))
        return _Ranking(words, span=span)

    def card_rank(self, meta: Meta, c: list[Token]) -> str:
        return str(c[0])

    def suit_ranking(self, meta: Meta, c: list[Token]) -> n.SuitRanking:
        return n.SuitRanking(tuple(str(t) for t in c), span=self._span(meta))

    # --- the Rank Sequence and the Combination Catalogue ---

    def rank_sequence(self, meta: Meta, c: list[str]) -> n.RankSequence:
        return n.RankSequence(tuple(c), span=self._span(meta))

    def _shape_part(self, kind: ShapePartKind, meta: Meta, c: list[Token]) -> n.ShapePart:
        return n.ShapePart(kind, int(c[0]), span=self._span(meta))

    def shape_card(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        return self._shape_part("shape_card", meta, c)

    def shape_cards(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        return self._shape_part("shape_cards", meta, c)

    def shape_of_a_kind(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        return self._shape_part("shape_of_a_kind", meta, c)

    def shape_in_sequence(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        return self._shape_part("shape_in_sequence", meta, c)

    def q_all_one_suit(self, meta: Meta, c: list[object]) -> ShapeQualifierKind:
        return "q_all_one_suit"

    def q_not_all_one_suit(self, meta: Meta, c: list[object]) -> ShapeQualifierKind:
        return "q_not_all_one_suit"

    def q_not_in_sequence(self, meta: Meta, c: list[object]) -> ShapeQualifierKind:
        return "q_not_in_sequence"

    def shape_simple(self, meta: Meta, c: list[object]) -> _ShapePhrase:
        part, *qualifiers = c
        assert isinstance(part, n.ShapePart)
        return _ShapePhrase((part,), cast(tuple[ShapeQualifierKind, ...], tuple(qualifiers)))

    def shape_with(self, meta: Meta, c: list[n.ShapePart]) -> _ShapePhrase:
        return _ShapePhrase(tuple(c), ())

    def combination_row(self, meta: Meta, c: list[object]) -> n.ShapeRow:
        label, phrase = c
        assert isinstance(phrase, _ShapePhrase)
        return n.ShapeRow(str(label), phrase.parts, phrase.qualifiers, span=self._span(meta))

    def combinations_def(self, meta: Meta, c: list[object]) -> n.CombinationCatalogue:
        name, *rows = c
        return n.CombinationCatalogue(
            str(name), cast(tuple[n.ShapeRow, ...], tuple(rows)), span=self._span(meta)
        )

    # --- the card-point table (`card_points { }`) ---

    def card_points_key(self, meta: Meta, c: list[Token]) -> str:
        return str(c[0])

    def cp_value(self, meta: Meta, c: list[Token]) -> int:
        return int(c[0])

    def cp_neg_value(self, meta: Meta, c: list[Token]) -> int:
        return -int(c[0])

    def card_points_entry(self, meta: Meta, c: list[object]) -> n.CardPointsEntry:
        assert isinstance(c[0], str) and isinstance(c[1], int)
        return n.CardPointsEntry(rank=c[0], value=c[1], span=self._span(meta))

    def card_points_else(self, meta: Meta, c: list[object]) -> _CardPointsElse:
        assert isinstance(c[0], int)
        return _CardPointsElse(c[0])

    def card_points_table(self, meta: Meta, c: list[object]) -> _CardPointsTable:
        # Children: the rank rows, then the optional else row (None when
        # absent — the grammar's `[card_points_else]` placeholder).
        entries = tuple(x for x in c if isinstance(x, n.CardPointsEntry))
        else_rows = [x for x in c if isinstance(x, _CardPointsElse)]
        return _CardPointsTable(
            entries=entries,
            else_value=else_rows[0].value if else_rows else None,
            span=self._span(meta),
        )

    def ranking_suit_reject(self, meta: Meta, c: list[Token]) -> None:
        suits = " ".join(str(t) for t in c)
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"a game ranks its suits in a clause of their own — write "
                f"`suit ranking: {suits}`, strongest first; `ranking:` orders ranks",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def suit_ranking_comma_reject(self, meta: Meta, c: list[Token]) -> None:
        suits = " ".join(str(t) for t in c)
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"`suit ranking:` separates its suits with spaces, as "
                f"`ranking:` does — write `suit ranking: {suits}`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def card_points_colon_reject(self, meta: Meta, c: list[object]) -> None:
        # A retired shape, not a clause: the block clauses take no colon, and
        # the colon habit is the most plausible wrong sentence (every scalar
        # clause a designer has met takes one). The `==`/`!=` mechanism: the
        # diagnostic grammar owns the shape so the rejection can name the fix.
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "`card_points` is a block clause and takes no colon — write "
                "`card_points { A: 1 ... }`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def card_values_reject(self, meta: Meta, c: list[object]) -> None:
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "`card_values` is not a clause — the card-point table is "
                "declared `card_points { A: 1 ... }`, and the Builtin reading "
                "it is `card_points(card)`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    # --- the primitives block (design-notes/primitive-sidecars.md section 2) ---
    #
    # An entry's NAME is validated nowhere here: which names may be declared is
    # a question about the game's own namespaces and the implementation index,
    # both of which resolve holds. What this layer owns is the SHAPE — the
    # colon row, and the three wrong spellings a designer reaches for.

    def primitive_read(self, meta: Meta, c: list[object]) -> n.PrimitiveRead:
        binder = c[1]
        phase = c[2]
        assert binder is None or isinstance(binder, str)
        assert phase is None or isinstance(phase, str)
        return n.PrimitiveRead(
            name=str(c[0]),
            binder=binder,
            phase=None if phase is None else str(phase),
            span=self._span(meta),
        )

    def primitive_read_transposed_reject(
        self, meta: Meta, c: list[object]
    ) -> n.PrimitiveRead:
        """`X in P[b]` — the binder written on the phase instead of on the
        variable. The replacement is exact, so the designer reads the sentence
        they meant rather than a shape error."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"a `reads` binder rides the variable, not the phase — write "
                f"`{c[0]}[{c[2]}] in {c[1]}`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def primitive_reads(
        self, meta: Meta, c: list[n.PrimitiveRead]
    ) -> tuple[n.PrimitiveRead, ...]:
        return tuple(c)

    def primitive_plain_type(self, meta: Meta, c: list[Token]) -> str:
        return str(c[0])

    def primitive_optional_type(self, meta: Meta, c: list[Token]) -> str:
        # A nullable entry type keeps its `?` in the name string, exactly as a
        # payload type does; the decomposition strips it.
        return str(c[0]) + "?"

    def primitive_collection_type(self, meta: Meta, c: list[Token]) -> str:
        # The bracket rides in the string too, so a Primitive's parameters and
        # a move type's stay one node shape. `primitives_block.decompose_type`
        # is the ONE reader of it.
        return f"{c[0]}<{c[1]}>"

    def collection_type_reject(self, meta: Meta, c: list[Token]) -> str:
        """A collection type written where the entry's slots are not.

        The spelling is real, so this names WHERE it belongs rather than
        calling the word unknown or dying at the bracket — the placement is the
        designer's mistake, and the entry is the answer."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "a collection type (`Collection<Card>`) is spellable in a "
                "`primitives { }` entry only — everywhere else a set of cards "
                "is a zone, `move chosen some cards ... where jointly` is "
                "how a game picks one, and a function reading a climbing "
                "play takes it as a `Combination`",
                self._span(meta),
                code=Code.CHECKER_TYPE_NOT_ALLOWED_HERE,
            ), self._author)
        )

    # --- a Combination Shape's near misses and growth spellings ---

    def _shape_reject(self, meta: Meta, message: str) -> NoReturn:
        raise DiagnosticError(Told(Diagnostic(Severity.ERROR, message, self._span(meta), code=Code.WRONG_SPELLING), self._author))

    def shape_run_of_reject(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        self._shape_reject(meta, f"a run is written `{c[0]} in sequence` — the shape reads the game's `sequence:`")

    def shape_in_a_row_reject(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        self._shape_reject(meta, f"a run is written `{c[0]} in sequence` — the shape reads the game's `sequence:`")

    def shape_of_one_suit_reject(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        self._shape_reject(meta, f"a flush is written `{c[0]} cards, all one suit`")

    def shape_groups_in_sequence_reject(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        count, noun = c[0], str(c[1])
        if noun in ("card", "cards"):
            self._shape_reject(meta, f"a run is written `{count} in sequence`, without the noun")
        self._shape_reject(
            meta,
            f"a run of groups (`{count} {noun} in sequence`) is not a shape the "
            "catalogue declares yet; issue #989 holds it",
        )

    def shape_floor_reject(self, meta: Meta, c: list[object]) -> n.ShapePart:
        self._shape_reject(
            meta,
            f"a shape of `{c[0]} or more` cards is not one the catalogue declares "
            "yet; a shape names a fixed count, and issue #989 holds runs of any length",
        )

    def shape_named_card_reject(self, meta: Meta, c: list[Token]) -> n.ShapePart:
        self._shape_reject(
            meta,
            f"`{c[0]}` is no shape part — a part is a count and a noun (`1 card`, "
            "`2 of a kind`, `5 in sequence`, `5 cards`); a shape naming a "
            "card is not one the catalogue declares yet, issue #989",
        )

    def shape_with_chain_reject(self, meta: Meta, c: list[object]) -> _ShapePhrase:
        self._shape_reject(
            meta,
            "a shape joins two parts with `with`; a third part is not one the "
            "catalogue declares yet, issue #994",
        )

    def shape_with_qualifier_reject(self, meta: Meta, c: list[object]) -> _ShapePhrase:
        self._shape_reject(
            meta,
            "a qualifier stands on one part: a `with` shape takes none",
        )

    def shape_behaviour_reject(self, meta: Meta, c: list[object]) -> _ShapePhrase:
        words = " ".join(str(x) for x in c if isinstance(x, Token) and x.type == "SHAPE_WORD")
        self._shape_reject(
            meta,
            f"`{words}` is no qualifier — the qualifiers are `all one suit`, "
            "`not all one suit` and `not in sequence`; a play that is wild, "
            "interrupts or ends the trick is not one the catalogue declares "
            "yet, issue #989",
        )

    def library_catalogue_reject(self, meta: Meta, c: list[object]) -> None:
        self._shape_reject(
            meta,
            "a combination catalogue declares a game's plays and is written in "
            "the game's file, not a library",
        )

    def collection_optional_reject(self, meta: Meta, c: list[Token]) -> str:
        """A `?` on the collection itself. Designed, not deferred.

        The runtime reason is `coerce_args`: its dispatch is on the declared
        `TCollection`, so an optional wrapper would pass the argument raw and
        die at the boundary. The designer's reason is the one the message
        carries — a set that might not be there has no rulebook reading, and
        an empty one is what they mean."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "a collection is never optional — `is empty` is its absence; "
                "write `Collection<Card>`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def collection_arity_reject(self, meta: Meta, c: list[Token]) -> str:
        """A second element type. The keyed shape a designer reaches for here
        is the index bracket's, and a second spelling of one concept is the
        defect class this refuses into."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "a collection takes ONE element type — write `Collection<Card>`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def collection_nested_reject(self, meta: Meta, c: list[Token]) -> str:
        """A collection of collections, at any depth.

        The game that wants one is a melding game, and the answer it is owed
        is a name for a group rather than a generic instantiation — so the
        message says the shape has no spelling and names where that is
        tracked, instead of teaching a form the language will not grow."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "a collection's element is a single type name — a collection "
                "of collections has no spelling here (issue #254 tracks the "
                "melds that would need one)",
                self._span(meta),
                code=Code.NOT_YET_SUPPORTED,
            ), self._author)
        )

    def collection_optional_element_reject(self, meta: Meta, c: list[Token]) -> str:
        """A `?` on the element. An absence INSIDE a set has no rulebook
        reading; the operation the designer wants is a filter."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "an element is never optional — filter the collection "
                "instead; write `Collection<Card>`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def collection_phrase_reject(self, meta: Meta, c: list[Token]) -> str:
        """The phrase form, taught back as the ruled one.

        No declaration in this language spells a type as a phrase, and `of`
        already carries three senses in expressions — so the sentence a reader
        of the design note writes first earns a replacement, not a life."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"a `primitives` entry spells a collection with angle "
                f"brackets, not a phrase — write `Collection<{c[1]}>` in place "
                f"of `{c[0]} of {c[1]}`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def primitive_param(self, meta: Meta, c: list[object]) -> n.Parameter:
        # The entry's own parameter production. One NODE with a move type's,
        # because a Primitive's parameters and a move type's are one shape;
        # one PRODUCTION of its own, because the shared type productions carry
        # the teaching twin and a shared derivation would be ambiguous here.
        return n.Parameter(
            name=str(c[0]), type_name=str(c[1]), span=self._span(meta)
        )

    def _primitive_decl(self, meta: Meta, c: list[object]) -> n.PrimitiveDecl:
        """The shared body of the entry and its two reject twins, so the three
        productions cannot drift in what they read out of the same slots."""
        params = tuple(x for x in c if isinstance(x, n.Parameter))
        # The return type is the one bare string among the children: a
        # `payload_type` builds one, and `parameter` has already consumed its
        # own. The reads clause arrives as a tuple, absent as None.
        types = [x for x in c[1:] if isinstance(x, str)]
        reads = next((x for x in c if isinstance(x, tuple)), ())
        return n.PrimitiveDecl(
            name=str(c[0]),
            params=params,
            return_type=types[-1],
            reads=reads,
            span=self._span(meta),
        )

    def primitive_decl(self, meta: Meta, c: list[object]) -> n.PrimitiveDecl:
        return self._primitive_decl(meta, c)

    def primitive_arrow_decl(self, meta: Meta, c: list[object]) -> _PrimitiveArrowDecl:
        return _PrimitiveArrowDecl(
            decl=self._primitive_decl(meta, c), span=self._span(meta)
        )

    def primitive_default_decl(
        self, meta: Meta, c: list[object]
    ) -> _PrimitiveDefaultDecl:
        return _PrimitiveDefaultDecl(
            decl=self._primitive_decl(meta, c), span=self._span(meta)
        )

    def primitives_block(self, meta: Meta, c: list[object]) -> n.PrimitivesBlock:
        decls = tuple(x for x in c if isinstance(x, n.PrimitiveDecl))
        return n.PrimitivesBlock(decls=decls, span=self._span(meta))

    def primitives_colon_reject(self, meta: Meta, c: list[object]) -> n.PrimitivesBlock:
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "`primitives` is a block clause and takes no colon — write "
                "`primitives { name(p : Player) : Integer reads hand[p] }`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def primitives_arrow_reject(self, meta: Meta, c: list[object]) -> n.PrimitivesBlock:
        bad = next(x for x in c if isinstance(x, _PrimitiveArrowDecl))
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"a `primitives` entry names its return type after a colon, "
                f"not an arrow — write `{bad.decl.name}(...) : "
                f"{bad.decl.return_type}`",
                bad.span,
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def primitives_default_reject(
        self, meta: Meta, c: list[object]
    ) -> n.PrimitivesBlock:
        bad = next(x for x in c if isinstance(x, _PrimitiveDefaultDecl))
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"a `primitives` entry declares a signature, never a value — "
                f"`{bad.decl.name}(...) : {bad.decl.return_type} = ...` gives it "
                f"a default the implementation would never see; delete the "
                f"`= ...` after the signature",
                bad.span,
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    # --- the retired Trick Order block and game-level trump clause -----------
    #
    # Neither is the language (decisions.md "Trick Order"); each twin names the
    # form that replaced it, in sentences that check clean as written.

    def trick_order_retired_reject(self, meta: Meta, c: list[object]) -> None:
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "a Trick Order is three functions, not a block: write "
                "`function is_trump(card : Card) = …`, with "
                "`function follow_class(card : Card) = …` where the printed suit "
                "is not the answer and `function card_strength(card : Card) = …` "
                "where `rank_value` is not",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def trump_clause_retired_reject(self, meta: Meta, c: list[object]) -> None:
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "`trump:` is not a clause: a fixed trump is written on the round, "
                "`winner highest_trump_or_led_suit trump spades`, or, where the "
                "game answers `is_trump`, the suit is written there: "
                "`function is_trump(card : Card) = card.suit is spades`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def team_spec(self, meta: Meta, c: list[Token]) -> tuple[int, ...]:
        return tuple(int(x) for x in c)

    def teams(self, meta: Meta, c: list[object]) -> _Teams:
        teams = tuple(t for t in c if isinstance(t, tuple))
        return _Teams(teams, span=self._span(meta))

    def max_length(self, meta: Meta, c: list[Token]) -> _MaxLength:
        return _MaxLength(int(c[0]), span=self._span(meta))

    def winner(self, meta: Meta, c: list[Token]) -> n.Winner:
        return n.Winner(rank_dir=str(c[0]), state_var=str(c[1]), span=self._span(meta))

    def loser(self, meta: Meta, c: list[object]) -> n.Loser:
        return n.Loser(selection=_as_expr(c[0]), span=self._span(meta))

    def loser_ranked_reject(self, meta: Meta, c: list[object]) -> None:
        way, name = str(c[0]), str(c[1])
        written = f"{way} {name}" + (f"[{c[2]}]" if c[2] is not None else "")
        other = "lowest" if way == "highest" else "highest"
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"`loser:` names one player, and `{written}` ranks every player by `{name}`. "
                f"A ranked result is a `winner:` — where the {way} {name} loses and the "
                f"{other} wins, write `winner: {other} {name}`; where one player loses and "
                "the rest are not ranked, name that player: `loser: the player where …`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def stop_tie(self, meta: Meta, c: list[object]) -> n.StopResult:
        return n.StopResult(kind="tie")

    def stop_as_it_stands(self, meta: Meta, c: list[object]) -> n.StopResult:
        return n.StopResult(kind="as_it_stands")

    def stop_ranking(self, meta: Meta, c: list[Token]) -> n.StopResult:
        return n.StopResult(kind="ranking", rank_dir=str(c[0]), state_var=str(c[1]))

    def stop_result(self, meta: Meta, c: list[n.StopResult]) -> n.StopResult:
        return replace(c[0], span=self._span(meta))

    def stop_result_lead_reject(self, meta: Meta, c: list[object]) -> None:
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "the game ends AT its bound and nothing lies beyond it — write "
                "`at max_length: …`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def rank_dir(self, meta: Meta, c: list[Token]) -> str:
        return str(c[0])

    # --- zones ---

    def index(self, meta: Meta, c: list[Token]) -> str:
        return str(c[0])

    def type_arg(self, meta: Meta, c: list[Token]) -> n.TypeArg:
        return n.TypeArg(name=str(c[0]), span=self._span(meta))

    def type_args(self, meta: Meta, c: list[n.TypeArg]) -> tuple[n.TypeArg, ...]:
        return tuple(c)

    def type_ref(self, meta: Meta, c: list[object]) -> n.TypeRef:
        name = str(c[0])
        args: tuple[n.TypeArg, ...] = ()
        if len(c) > 1 and c[1] is not None:
            assert isinstance(c[1], tuple)
            args = c[1]
        return n.TypeRef(name=name, args=args, span=self._span(meta))

    def zone_decl(self, meta: Meta, c: list[object]) -> n.ZoneDecl:
        index = c[1]
        assert index is None or isinstance(index, str)
        assert isinstance(c[2], n.TypeRef)
        return n.ZoneDecl(
            name=str(c[0]), index=index, type_ref=c[2], span=self._span(meta)
        )

    def zones(self, meta: Meta, c: list[n.ZoneDecl]) -> _Zones:
        return _Zones(tuple(c), span=self._span(meta))

    # --- positions ---

    def position_decl(self, meta: Meta, c: list[Token]) -> n.PositionDecl:
        return n.PositionDecl(
            name=str(c[0]), lo=int(c[1]), hi=int(c[2]), span=self._span(meta)
        )

    def positions(self, meta: Meta, c: list[n.PositionDecl]) -> _Positions:
        return _Positions(tuple(c), span=self._span(meta))

    # --- board ---

    def board(self, meta: Meta, c: list[Token]) -> n.BoardDecl:
        # `c[0]` is the family NAME; the parenthesized INT args (if any)
        # follow (the "(", ",", ")" literals are filtered by lark). An omitted
        # arg list arrives as one None placeholder (`maybe_placeholders`) --
        # filtered here, so `board: grid` reaches resolve as zero args and
        # `board_entry`'s arity diagnostic, not an int(None) crash. Family/arg
        # validity is a resolve diagnostic via `board_entry` -- parse only
        # shapes the declaration.
        return n.BoardDecl(
            family=str(c[0]),
            args=tuple(int(x) for x in c[1:] if x is not None),
            span=self._span(meta),
        )

    # --- state ---

    def optional_type(self, meta: Meta, c: list[Token]) -> _TypeName:
        return _TypeName(str(c[0]), optional=True)

    def plain_type(self, meta: Meta, c: list[Token]) -> _TypeName:
        return _TypeName(str(c[0]), optional=False)

    def state_decl(self, meta: Meta, c: list[object]) -> n.StateDecl:
        name = str(c[0])
        index = c[1]
        assert index is None or isinstance(index, str)
        assert isinstance(c[2], _TypeName)
        return n.StateDecl(
            name=name,
            index=index,
            type_name=c[2].name,
            optional=c[2].optional,
            default=_as_expr(c[3]),
            span=self._span(meta),
        )

    def state_block(self, meta: Meta, c: list[n.StateDecl]) -> n.StateBlock:
        return n.StateBlock(decls=tuple(c), span=self._span(meta))

    # --- family libraries ---

    def uses_decl(self, meta: Meta, c: list[Token]) -> n.UsesDecl:
        return n.UsesDecl(name=str(c[0]), span=self._span(meta))

    def require_plain(self, meta: Meta, c: list[object]) -> n.RequireDecl | n.MoveContract:
        index = c[1]
        assert index is None or isinstance(index, str)
        args: tuple[n.TypeArg, ...] = ()
        if len(c) > 3 and c[3] is not None:
            assert isinstance(c[3], tuple)
            args = c[3]
        # `fold : Move` is the move type's Definition Contract. The same word
        # with an index or an argument stays a keyed row, so the contract-shape
        # Owner Guard can tell its author the row to write.
        if str(c[2]) == n.MOVE_CONTRACT_TYPE and index is None and not args:
            return n.MoveContract(name=str(c[0]), span=self._span(meta))
        return n.RequireDecl(
            name=str(c[0]),
            index=index,
            type_name=str(c[2]),
            type_args=args,
            span=self._span(meta),
        )

    def require_signature(
        self, meta: Meta, c: list[object]
    ) -> n.FunctionContract | n.ProcedureContract:
        name, params, result = self._signature_row(c)
        assert result is not None
        if result == n.PROCEDURE_CONTRACT_TYPE:
            return n.ProcedureContract(name=name, params=params, span=self._span(meta))
        return n.FunctionContract(
            name=name, params=params, result_type=result, span=self._span(meta)
        )

    @staticmethod
    def _signature_row(c: list[object]) -> tuple[str, tuple[n.Parameter, ...], str | None]:
        """A signature row's children: the name, the parameters, and the
        result spelling (None where a header twin left it off)."""
        params = tuple(x for x in c if isinstance(x, n.Parameter))
        result = c[-1] if isinstance(c[-1], str) and not isinstance(c[-1], Token) else None
        return str(c[0]), params, result

    def _header_row_reject(self, meta: Meta, c: list[object], keyword: str) -> NoReturn:
        name, params, result = self._signature_row(c)
        listed = ", ".join(f"{p.name} : {p.type_name}" for p in params)
        if keyword == "procedure":
            result = n.PROCEDURE_CONTRACT_TYPE
        row = f"{name}({listed}) : {result or '<result type>'}"
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"the `{keyword}` keyword begins the definition the game writes, "
                f"not the `requires` row that names it — write `{row}`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def require_function_keyword_reject(self, meta: Meta, c: list[object]) -> NoReturn:
        self._header_row_reject(meta, c, "function")

    def require_procedure_keyword_reject(self, meta: Meta, c: list[object]) -> NoReturn:
        self._header_row_reject(meta, c, "procedure")

    def requires_block(self, meta: Meta, c: list[n.ContractRow]) -> _Requires:
        return _Requires(tuple(c), span=self._span(meta))

    def library(self, meta: Meta, c: list[object]) -> n.Library:
        # ONE dispatch over the children, not a filter per field: independent
        # filters have no residue, so an item no filter matches is dropped
        # without a word — the accepted-but-ignored defect class, at the
        # granularity of a whole clause. `game()` below is the sibling this
        # mirrors, down to the `else` arm's channel.
        requires: tuple[n.ContractRow, ...] = ()
        seen_requires = False
        state: n.StateBlock | None = None
        rules: list[n.RuleDef] = []
        move_types: list[n.MoveTypeDef] = []
        functions: list[n.FunctionDef] = []
        procedures: list[n.ProcedureDef] = []
        for item in c[1:]:
            if isinstance(item, _Requires):
                # `library_item*` accepts repeats of the single-valued `requires`
                # block the same way `game_item*` does for the scalar game
                # clauses; keeping the last would silently discard the first
                # (decisions.md "Surface totality").
                if seen_requires:
                    raise DiagnosticError(
                        Told(Diagnostic(
                            Severity.ERROR,
                            "a library declares one `requires` block — merge the "
                            "declarations into it",
                            item.span,
                            code=Code.WRITTEN_TWICE,
                        ), self._author)
                    )
                seen_requires = True
                requires = item.decls
            elif isinstance(item, n.StateBlock):
                # Single-valued for the same reason `requires` is, and for the
                # same reason a GAME declares one `state { }`: keeping the last
                # would silently discard the first.
                if state is not None:
                    raise DiagnosticError(
                        Told(Diagnostic(
                            Severity.ERROR,
                            "a library declares one `state` block — merge the "
                            "declarations into it",
                            item.span,
                            code=Code.WRITTEN_TWICE,
                        ), self._author)
                    )
                state = item
            elif isinstance(item, n.RuleDef):
                rules.append(item)
            elif isinstance(item, n.MoveTypeDef):
                move_types.append(item)
            elif isinstance(item, n.FunctionDef):
                functions.append(item)
            elif isinstance(item, n.ProcedureDef):
                procedures.append(item)
            else:
                # An `?library_item` alternative with no arm above. Compiler-bug
                # channel, exactly as in `game()`: a grammar alternative nobody
                # taught the builder about is a defect in this package, not a
                # sentence the designer got wrong, so it may not be reported as
                # an author-facing diagnostic. Pinned by
                # tests/test_family_libraries.py::test_an_unhandled_library_item_is_loud.
                raise AssertionError(f"unexpected library item: {item!r}")
        return n.Library(
            name=str(c[0]),
            requires=requires,
            state=state,
            rules=tuple(rules),
            move_types=tuple(move_types),
            functions=tuple(functions),
            procedures=tuple(procedures),
            span=self._span(meta),
        )

    # --- phases ---

    def phase_repeats(self, meta: Meta, c: list[object]) -> n.PhaseQualifier:
        return n.PhaseQualifier("repeat_until", _as_expr(c[0]), span=self._span(meta))

    def phase_when(self, meta: Meta, c: list[object]) -> n.PhaseQualifier:
        return n.PhaseQualifier("when", _as_expr(c[0]), span=self._span(meta))

    def phase_outcome(self, meta: Meta, c: list[object]) -> tuple[n.OutcomeCase, ...]:
        # `-> outcome { ... }`: unwrap to the outcome_set tuple.
        return next(x for x in c if isinstance(x, tuple))

    def phase(self, meta: Meta, c: list[object]) -> n.Phase:
        # c: NAME, optional outcome (a tuple), optional qualifier, then items —
        # the two optionals leave None placeholders, so scan by type rather than
        # by position.
        name = str(c[0])
        qualifier = next((x for x in c if isinstance(x, n.PhaseQualifier)), None)
        outcome_cases = next((x for x in c if isinstance(x, tuple)), ())
        items = tuple(
            x
            for x in c[1:]
            if x is not None and not isinstance(x, (n.PhaseQualifier, tuple))
        )
        return n.Phase(
            name=name,
            qualifier=qualifier,
            outcome_cases=outcome_cases,
            items=items,  # type: ignore[arg-type]
            span=self._span(meta),
        )

    def mode_def(self, meta: Meta, c: list[object]) -> n.Mode:
        # `?mode_item` admits exactly two alternatives, so the body splits by
        # type with no residue — the grammar, not this builder, is what makes
        # anything else impossible here.
        return n.Mode(
            name=str(c[0]),
            active_rules=tuple(x for x in c[1:] if isinstance(x, n.ActiveRules)),
            transitions=tuple(x for x in c[1:] if isinstance(x, n.TransitionTo)),
            span=self._span(meta),
        )

    def active_rules(self, meta: Meta, c: list[object]) -> n.ActiveRules:
        refs = tuple(r for r in c if isinstance(r, n.RuleRef))
        return n.ActiveRules(refs=refs, span=self._span(meta))

    def rule_args(self, meta: Meta, c: list[object]) -> tuple[object, ...]:
        return tuple(_as_expr(x) for x in c)

    def rule_plain(self, meta: Meta, c: list[object]) -> n.RuleRef:
        args = c[1] if len(c) > 1 and isinstance(c[1], tuple) else ()
        return n.RuleRef(str(c[0]), "plain", args=args, span=self._span(meta))

    def rule_add(self, meta: Meta, c: list[object]) -> n.RuleRef:
        args = c[1] if len(c) > 1 and isinstance(c[1], tuple) else ()
        return n.RuleRef(str(c[0]), "add", args=args, span=self._span(meta))

    def rule_remove(self, meta: Meta, c: list[Token]) -> n.RuleRef:
        return n.RuleRef(str(c[0]), "remove", span=self._span(meta))

    def rule_override(self, meta: Meta, c: list[Token]) -> n.RuleRef:
        return n.RuleRef(str(c[0]), "override", span=self._span(meta))

    def legal_moves(self, meta: Meta, c: list[object]) -> n.LegalMoves:
        names = tuple(str(x) for x in c if x is not None)
        return n.LegalMoves(move_types=names, span=self._span(meta))

    def before_each(self, meta: Meta, c: list[object]) -> n.BeforeEach:
        return n.BeforeEach(body=tuple(_as_stmt(s) for s in c), span=self._span(meta))

    def after_each(self, meta: Meta, c: list[object]) -> n.AfterEach:
        return n.AfterEach(body=tuple(_as_stmt(s) for s in c), span=self._span(meta))

    def transition_to(self, meta: Meta, c: list[object]) -> n.TransitionTo:
        assert isinstance(c[1], n.MoveEvent)
        return n.TransitionTo(mode=str(c[0]), event=c[1], span=self._span(meta))

    def move_event(self, meta: Meta, c: list[object]) -> n.MoveEvent:
        where = _as_expr(c[1]) if len(c) > 1 and c[1] is not None else None
        return n.MoveEvent(move_type=str(c[0]), where=where, span=self._span(meta))

    # --- statements ---

    def sel_chosen(self, meta: Meta, c: list[object]) -> _SelectMode:
        return _SelectMode("chosen")

    def sel_random(self, meta: Meta, c: list[object]) -> _SelectMode:
        return _SelectMode("random")

    def amt_all(self, meta: Meta, c: list[object]) -> str:
        return "all"

    def amt_one(self, meta: Meta, c: list[object]) -> str:
        return "one"

    def amt_some(self, meta: Meta, c: list[object]) -> str:
        return "some"

    def amt_count(self, meta: Meta, c: list[object]) -> object:
        return _as_expr(c[0])

    def selection(self, meta: Meta, c: list[object]) -> _Selection:
        mode = c[0].mode if isinstance(c[0], _SelectMode) else None
        return _Selection(mode=mode, amount=c[1], item=str(c[2]))

    def dest_each(self, meta: Meta, c: list[object]) -> _Dest:
        return _Dest(each=True, zone=_as_expr(c[0]))

    def dest_one(self, meta: Meta, c: list[object]) -> _Dest:
        return _Dest(each=False, zone=_as_expr(c[0]))

    def vis_clause(self, meta: Meta, c: list[object]) -> _Vis:
        return _Vis(_as_expr(c[0]))

    def move_from(self, meta: Meta, c: list[object]) -> n.Transfer:
        sel = next(x for x in c if isinstance(x, _Selection))
        dest = next(x for x in c if isinstance(x, _Dest))
        vis = next((x.expr for x in c if isinstance(x, _Vis)), None)
        dist = next((x.mode for x in c if isinstance(x, _Dist)), None)
        where = next((x for x in c if isinstance(x, _Where)), None)
        return n.Transfer(
            verb=str(c[0]),
            selection_mode=sel.mode,
            amount=sel.amount,  # type: ignore[arg-type]
            item=sel.item,
            source=_as_expr(c[2]),  # zone_expr is the 3rd positional child
            dest=dest.zone,  # type: ignore[arg-type]
            dest_each=dest.each,
            distribution=dist,
            where=where.expr if where is not None else None,  # type: ignore[arg-type]
            joint=where.joint if where is not None else False,
            visibility=vis,  # type: ignore[arg-type]
            span=self._span(meta),
        )

    def dist_equally(self, meta: Meta, c: list[object]) -> _Dist:
        return _Dist("as_equally_as_possible")

    def where_each(self, meta: Meta, c: list[object]) -> _Where:
        return _Where(_as_expr(c[0]))

    def where_jointly(self, meta: Meta, c: list[object]) -> _Where:
        return _Where(_as_expr(c[0]), joint=True)

    def move_gather(self, meta: Meta, c: list[object]) -> n.Transfer:
        assert isinstance(c[1], _Selection) and isinstance(c[2], _Dest)
        vis = c[3].expr if len(c) > 3 and isinstance(c[3], _Vis) else None
        return n.Transfer(
            verb=str(c[0]),
            selection_mode=c[1].mode,
            amount=c[1].amount,  # type: ignore[arg-type]
            item=c[1].item,
            source=None,
            dest=c[2].zone,  # type: ignore[arg-type]
            dest_each=c[2].each,
            visibility=vis,  # type: ignore[arg-type]
            span=self._span(meta),
        )

    def shuffle_op(self, meta: Meta, c: list[object]) -> n.EpistemicOp:
        return n.EpistemicOp(op="shuffle", zone=_as_expr(c[0]), span=self._span(meta))

    def reveal_op(self, meta: Meta, c: list[object]) -> n.EpistemicOp:
        # The filter is an ordinary predicate with `card` bound per candidate
        # (a lambda during the register transition).
        filt = _as_expr(c[1]) if len(c) > 1 and c[1] is not None else None
        return n.EpistemicOp(
            op="reveal", zone=_as_expr(c[0]), where=filt, span=self._span(meta)
        )

    def name_list(self, meta: Meta, c: list[Token]) -> tuple[str, ...]:
        return tuple(str(x) for x in c)

    def rotate_stmt(self, meta: Meta, c: list[object]) -> n.RotateStmt:
        assert isinstance(c[0], Token) and isinstance(c[1], tuple)
        return n.RotateStmt(
            target=self._name(c[0]),
            values=c[1],
            span=self._span(meta),
        )

    def each_simultaneous(self, meta: Meta, c: list[object]) -> n.EachSimultaneous:
        return n.EachSimultaneous(
            role=str(c[0]), body=_as_stmt(c[1]), span=self._span(meta)
        )

    def for_each(self, meta: Meta, c: list[object]) -> n.ForEach:
        return n.ForEach(
            role=str(c[0]), binder=str(c[1]), body=_as_stmt(c[2]), span=self._span(meta)
        )

    def repeat_until(self, meta: Meta, c: list[object]) -> n.RepeatUntil:
        cond = _as_expr(c[0])
        body = tuple(_as_stmt(s) for s in c[1:])
        return n.RepeatUntil(until=cond, body=body, span=self._span(meta))

    def else_block(self, meta: Meta, c: list[object]) -> _ElseBlock:
        return _ElseBlock(body=tuple(_as_stmt(s) for s in c))

    def if_stmt(self, meta: Meta, c: list[object]) -> n.IfStmt:
        cond = _as_expr(c[0])
        last = c[-1]
        else_body = last.body if isinstance(last, _ElseBlock) else None
        then_body = tuple(_as_stmt(s) for s in c[1:-1])
        return n.IfStmt(
            cond=cond,
            then_body=then_body,
            else_body=else_body,  # type: ignore[arg-type]
            span=self._span(meta),
        )

    def as_block(self, meta: Meta, c: list[object]) -> n.AsBlock:
        # `_AS_KW` is auto-filtered (leading underscore), so c[0] is the player
        # expression and c[1:] are the braced body statements.
        player = _as_expr(c[0])
        body = tuple(_as_stmt(s) for s in c[1:])
        return n.AsBlock(player=player, body=body, span=self._span(meta))

    def turns_stmt(self, meta: Meta, c: list[object]) -> n.Turns:
        # c: [NAME(binder), expr(leader), expr(participants), expr(until),
        #     NAME(again)|None, statement*] — with maybe_placeholders=True the
        #     optional `again` NAME is None when the clause is absent.
        return n.Turns(
            binder=str(c[0]),
            leader=_as_expr(c[1]),
            participants=_as_expr(c[2]),
            until=_as_expr(c[3]),
            again=str(c[4]) if c[4] is not None else None,
            body=tuple(_as_stmt(s) for s in c[5:]),
            span=self._span(meta),
        )

    def offer(self, meta: Meta, c: list[object]) -> n.Offer:
        player = _as_expr(c[0])
        names = tuple(str(x) for x in c[1:])
        return n.Offer(player=player, offering=names, span=self._span(meta))

    def round_stmt(self, meta: Meta, c: list[object]) -> n.TrickRound:
        # c: [NAME(move_type), expr(leader), expr(participants), NAME(source),
        #     NAME(into), NAME(winner), expr(trump)?, NAME(early)?]
        # With maybe_placeholders=True, len(c)==8 always; c[6]/c[7] are None when absent.
        trump = _as_expr(c[6]) if c[6] is not None else None
        early = str(c[7]) if c[7] is not None else None
        return n.TrickRound(
            move_type=str(c[0]),
            leader=_as_expr(c[1]),
            participants=_as_expr(c[2]),
            source_zone=str(c[3]),
            play_zone=str(c[4]),
            winner_fn=str(c[5]),
            trump=trump,
            early_termination=early,
            span=self._span(meta),
        )

    def _token_span(self, token: Token) -> Span:
        """A token's own spelling, where a twin's slip is one word of its node."""
        assert token.start_pos is not None and token.end_pos is not None
        assert token.line is not None and token.column is not None
        return Span(
            source_name=self._source_name,
            start=token.start_pos,
            end=token.end_pos,
            line=token.line + self._line_offset,
            column=token.column,
        )

    _OWN_TRICK_ORDER = (
        "where the game ranks cards its own way, write `winner highest_by_trick_order` "
        "and answer `card_strength` after the game's closing brace: "
        "`function card_strength(card : Card) = …`"
    )

    def round_winner_word_reject(self, meta: Meta, c: list[object]) -> None:
        stray = next(t for t in c if isinstance(t, Token) and t.type == "ROUND_STRAY_WORD")
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"a trick round's `winner` is one name, and `{stray}` is a second word after "
                "it — name the winner alone. A trump suit is written `trump <suit>` and an "
                f"early finish `early <name>`; {self._OWN_TRICK_ORDER}",
                self._token_span(stray),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def round_winner_brackets_reject(self, meta: Meta, c: list[object]) -> None:
        at = next(i for i, t in enumerate(c) if isinstance(t, Token) and t.type == "ROUND_STRAY_BRACKET")
        bracket, winner = c[at], c[at - 1]
        assert isinstance(bracket, Token)
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "a trick round's `winner` is one bare name and takes nothing in brackets — "
                f"write `winner {winner}`. The round names its cards itself (`source …`, "
                f"`into …`); {self._OWN_TRICK_ORDER}",
                self._token_span(bracket),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def climb_stmt(self, meta: Meta, c: list[object]) -> n.ClimbRound:
        # c: [NAME(move_type), expr(leader), expr(participants), NAME(source),
        #     NAME(into), NAME(combinations), NAME(follows), expr(termination),
        #     HostedPoll|None]. The climbing form keeps the trick zones
        # (source/into) but names the combination-engine queries instead of a
        # winner function; the winner is the loop's last player. With
        # maybe_placeholders=True the optional `before asking` clause is None
        # when absent.
        hosted = c[8]
        assert hosted is None or isinstance(hosted, n.HostedPoll)
        return n.ClimbRound(
            move_type=str(c[0]),
            leader=_as_expr(c[1]),
            participants=_as_expr(c[2]),
            source_zone=str(c[3]),
            play_zone=str(c[4]),
            combos_fn=str(c[5]),
            follows_fn=str(c[6]),
            until=_as_expr(c[7]),
            hosted=hosted,
            span=self._span(meta),
        )

    def hosted_poll(self, meta: Meta, c: list[object]) -> n.HostedPoll:
        # c: [NAME(binder), statement*]
        return n.HostedPoll(
            binder=str(c[0]),
            body=tuple(_as_stmt(s) for s in c[1:]),
            span=self._span(meta),
        )

    def let_stmt(self, meta: Meta, c: list[object]) -> n.LetStmt:
        index = c[1] if isinstance(c[1], str) else None
        return n.LetStmt(
            name=str(c[0]), index=index, value=_as_expr(c[2]), span=self._span(meta)
        )

    def lvalue(self, meta: Meta, c: list[object]) -> _Lvalue:
        assert isinstance(c[0], Token)
        index = _as_expr(c[1]) if len(c) > 1 and c[1] is not None else None
        return _Lvalue(target=self._name(c[0]), index=index)

    def assign_op(self, meta: Meta, c: list[Token]) -> str:
        return str(c[0])

    def assign_stmt(self, meta: Meta, c: list[object]) -> n.AssignStmt:
        assert isinstance(c[0], _Lvalue)
        return n.AssignStmt(
            target=c[0].target,
            index=c[0].index,  # type: ignore[arg-type]
            op=str(c[1]),
            value=_as_expr(c[2]),
            span=self._span(meta),
        )

    # --- rules ---

    def constrains(self, meta: Meta, c: list[Token]) -> _Constrains:
        return _Constrains(str(c[0]))

    def applies_when(self, meta: Meta, c: list[object]) -> n.AppliesWhen:
        return n.AppliesWhen(pred=_as_expr(c[0]), span=self._span(meta))

    def demands(self, meta: Meta, c: list[object]) -> n.Demands:
        return n.Demands(expr=_as_expr(c[0]), span=self._span(meta))

    def if_impossible(self, meta: Meta, c: list[object]) -> _IfImpossible:
        return _IfImpossible(_as_expr(c[0]))

    def exempts(self, meta: Meta, c: list[object]) -> _Exempts:
        return _Exempts(_as_expr(c[0]))

    def rule_params(self, meta: Meta, c: list[n.Parameter]) -> tuple[n.Parameter, ...]:
        return tuple(c)

    def rule_def(self, meta: Meta, c: list[object]) -> n.RuleDef:
        name = str(c[0])
        # The optional rule_params group leaves a None placeholder when absent.
        params = c[1] if isinstance(c[1], tuple) else ()
        constrains: str | None = None
        applies: n.AppliesWhen | None = None
        demands: n.Demands | None = None
        if_imp: object | None = None
        exempts_expr: object | None = None
        for clause in c[2:]:
            if isinstance(clause, _Constrains):
                constrains = clause.move_type
            elif isinstance(clause, n.AppliesWhen):
                applies = clause
            elif isinstance(clause, n.Demands):
                demands = clause
            elif isinstance(clause, _IfImpossible):
                if_imp = clause.expr
            elif isinstance(clause, _Exempts):
                exempts_expr = clause.expr
            else:
                raise AssertionError(f"unexpected rule clause: {clause!r}")
        return n.RuleDef(
            name=name,
            constrains=constrains,
            applies_when=applies,
            demands=demands,
            if_impossible=if_imp,  # type: ignore[arg-type]
            exempts=exempts_expr,  # type: ignore[arg-type]
            params=params,
            span=self._span(meta),
        )

    # --- expressions ---

    def _implicit_quantifier(self, kind: str, role: str, meta: Meta, c: list[object]) -> n.Quantifier:
        # The implicit-binder spelling: the role noun is also the binder.
        return n.Quantifier(kind, role, role, _as_expr(c[0]), span=self._span(meta))

    def q_any_player(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("any", "player", meta, c)

    def q_all_player(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("all", "player", meta, c)

    def q_any_team(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("any", "team", meta, c)

    def q_all_team(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("all", "team", meta, c)

    def q_any_suit(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("any", "suit", meta, c)

    def q_all_suit(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("all", "suit", meta, c)

    def q_any_rank(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("any", "rank", meta, c)

    def q_all_rank(self, meta: Meta, c: list[object]) -> n.Quantifier:
        return self._implicit_quantifier("all", "rank", meta, c)

    def _domain_query(
        self, kind: n.DomainQueryKind, meta: Meta, noun: object, source: object, pred: object
    ) -> n.DomainQuery:
        # The plural convention is fixed by kind: `any` takes the singular
        # noun, `all`/`number of`/the set the plural. The binder (the scoped name, and
        # for a bare form the domain to enumerate) is the singular, derived by
        # stripping a trailing `s` from a plural spelling; `spelled` keeps the
        # raw noun so resolve can quote it in the plural-mismatch diagnostic.
        # Whether the plural was actually well-formed is resolve's Owner Guard —
        # this only recovers the intended singular so the body's binder resolves.
        spelled = str(noun)
        binder = spelled[:-1] if kind != "any" and spelled.endswith("s") else spelled
        return n.DomainQuery(
            kind=kind,
            binder=binder,
            spelled=spelled,
            source=_as_expr(source) if source is not None else None,
            where=_as_expr(pred),
            span=self._span(meta),
        )

    def q_any_domain(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("any", meta, c[0], None, c[1])

    def q_all_domain(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("all", meta, c[0], None, c[1])

    def q_count_domain(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("count", meta, c[0], None, c[1])

    def q_set_domain(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("set", meta, c[0], None, c[1])

    def q_set_in(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("set", meta, c[0], c[1], c[2])

    def q_count_in(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("count", meta, c[0], c[1], c[2])

    def q_any_in(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("any", meta, c[0], c[1], c[2])

    def q_all_in(self, meta: Meta, c: list[object]) -> n.DomainQuery:
        return self._domain_query("all", meta, c[0], c[1], c[2])

    def cq_set(self, meta: Meta, c: list[object]) -> n.CardQuery:
        return n.CardQuery(
            kind="set", source=_as_expr(c[0]), where=_as_expr(c[1]), span=self._span(meta)
        )

    def cq_count(self, meta: Meta, c: list[object]) -> n.CardQuery:
        where = _as_expr(c[1]) if len(c) > 1 and c[1] is not None else None
        return n.CardQuery(
            kind="count", source=_as_expr(c[0]), where=where, span=self._span(meta)
        )

    def cq_any(self, meta: Meta, c: list[object]) -> n.CardQuery:
        return n.CardQuery(
            kind="any", source=_as_expr(c[0]), where=_as_expr(c[1]), span=self._span(meta)
        )

    def cq_all(self, meta: Meta, c: list[object]) -> n.CardQuery:
        return n.CardQuery(
            kind="all", source=_as_expr(c[0]), where=_as_expr(c[1]), span=self._span(meta)
        )

    # --- the subset register ------------------------------------------------

    def subset_exact(self, meta: Meta, c: list[object]) -> tuple[str, object]:
        return (n.SUBSET_SIZE_EXACT, _as_expr(c[0]))

    def subset_floor(self, meta: Meta, c: list[object]) -> tuple[str, object]:
        return (n.SUBSET_SIZE_FLOOR, _as_expr(c[0]))

    def subset_source(self, meta: Meta, c: list[object]) -> tuple[object, ...]:
        return tuple(_as_expr(m) for m in c)

    def subset_of(self, meta: Meta, c: list[object]) -> _SubsetOf:
        mode, count = cast(tuple[str, object], c[0])
        return _SubsetOf(size_mode=mode, count=count, source=cast(tuple[object, ...], c[1]))

    def _subset_source_reject(self, meta: Meta, written: str) -> None:
        """Several zones joined bare, with a comma or an operator. The
        spelling is real, so the message names the list the language uses
        rather than dying at the token (the `collection_type_reject`
        precedent)."""
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"a subset source that names several zones lists them in "
                f"brackets — write `... cards in [table, hand[p]] where ...`, "
                f"not `{written}`",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def subset_comma_reject(self, meta: Meta, c: list[object]) -> None:
        self._subset_source_reject(meta, "table, hand[p]")

    def subset_plus_reject(self, meta: Meta, c: list[object]) -> None:
        self._subset_source_reject(meta, "table + hand[p]")

    def subset_and_reject(self, meta: Meta, c: list[object]) -> None:
        self._subset_source_reject(meta, "table and hand[p]")

    def subset_source_single_reject(self, meta: Meta, c: list[object]) -> None:
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "one zone is written bare — `... cards in table where ...`; "
                "brackets list two or more zones",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def card_source_list_reject(self, meta: Meta, c: list[object]) -> None:
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                "a card query or fold ranges over one zone; only a subset query "
                "lists several (`any subset of 2 cards in [table, hand[p]] where "
                "...`) — ask each zone on its own and combine the answers: add "
                "the counts or sums, `or` the anys, `and` the alls",
                self._span(meta),
                code=Code.NOT_YET_SUPPORTED,
            ), self._author)
        )

    def _subset_query(
        self, kind: str, meta: Meta, of: object, where: object
    ) -> n.SubsetQuery:
        phrase = cast(_SubsetOf, of)
        return n.SubsetQuery(
            kind=kind,
            agg=None,
            size_mode=phrase.size_mode,
            count=cast(n.Expr, phrase.count),
            source=cast(tuple[n.Expr, ...], phrase.source),
            binder=n.SUBSET_BINDER,
            where=_as_expr(where),
            span=self._span(meta),
        )

    def sq_any(self, meta: Meta, c: list[object]) -> n.SubsetQuery:
        return self._subset_query(n.SUBSET_KIND_ANY, meta, c[0], c[1])

    def sq_all(self, meta: Meta, c: list[object]) -> n.SubsetQuery:
        return self._subset_query(n.SUBSET_KIND_ALL, meta, c[0], c[1])

    def sq_count(self, meta: Meta, c: list[object]) -> n.SubsetQuery:
        return self._subset_query(n.SUBSET_KIND_COUNT, meta, c[0], c[1])

    def agg_subset_sum(self, meta: Meta, c: list[object]) -> n.SubsetQuery:
        # c: [body, subset_of, where?]
        phrase = cast(_SubsetOf, c[1])
        return n.SubsetQuery(
            kind=None,
            agg=n.SUBSET_AGG_SUM,
            size_mode=phrase.size_mode,
            count=cast(n.Expr, phrase.count),
            source=cast(tuple[n.Expr, ...], phrase.source),
            binder=n.SUBSET_BINDER,
            body=_as_expr(c[0]),
            where=_as_expr(c[2]) if len(c) > 2 and c[2] is not None else None,
            span=self._span(meta),
        )

    def agg_subset_order(self, meta: Meta, c: list[object]) -> n.SubsetQuery:
        # c: [RANK_DIR, body, subset_of, where?, default]
        direction = str(c[0])
        if direction not in RANK_DIRECTIONS:
            # Internal invariant, not a user diagnostic: the grammar's RANK_DIR
            # terminal and this set are out of sync.
            raise AssertionError(
                f"agg_subset_order: unhandled RANK_DIR token {direction!r} — add "
                "it to RANK_DIRECTIONS"
            )
        phrase = cast(_SubsetOf, c[2])
        return n.SubsetQuery(
            kind=None,
            agg=direction,
            size_mode=phrase.size_mode,
            count=cast(n.Expr, phrase.count),
            source=cast(tuple[n.Expr, ...], phrase.source),
            binder=n.SUBSET_BINDER,
            body=_as_expr(c[1]),
            where=_as_expr(c[3]) if c[3] is not None else None,
            default=_as_expr(c[4]),
            span=self._span(meta),
        )

    def agg_sum(self, meta: Meta, c: list[object]) -> n.Comprehension:
        # c: [body, zone_expr, where?]
        filt = _as_expr(c[2]) if len(c) > 2 and c[2] is not None else None
        return n.Comprehension(
            agg="sum",
            source=_as_expr(c[1]),
            binder="card",
            body=_as_expr(c[0]),
            where=filt,
            span=self._span(meta),
        )

    def agg_order(self, meta: Meta, c: list[object]) -> n.Comprehension:
        # c: [RANK_DIR, body, zone_expr, where?, default]
        filt = _as_expr(c[3]) if c[3] is not None else None
        direction = str(c[0])
        if direction not in RANK_DIRECTIONS:
            # Internal invariant, not a user diagnostic: the grammar's
            # RANK_DIR terminal and this set are out of sync.
            raise AssertionError(
                f"agg_order: unhandled RANK_DIR token {direction!r} — add it to "
                "RANK_DIRECTIONS"
            )
        return n.Comprehension(
            agg=direction,
            source=_as_expr(c[2]),
            binder="card",
            body=_as_expr(c[1]),
            where=filt,
            default=_as_expr(c[4]),
            span=self._span(meta),
        )

    def elif_clause(self, meta: Meta, c: list[object]) -> _Elif:
        return _Elif(_as_expr(c[0]), _as_expr(c[1]))

    def if_expr(self, meta: Meta, c: list[object]) -> n.IfExpr:
        elifs = tuple((e.cond, e.then) for e in c if isinstance(e, _Elif))
        exprs = [x for x in c if not isinstance(x, _Elif)]
        return n.IfExpr(
            cond=_as_expr(exprs[0]),
            then=_as_expr(exprs[1]),
            elifs=elifs,  # type: ignore[arg-type]
            otherwise=_as_expr(exprs[2]),
            span=self._span(meta),
        )

    def or_op(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp("or", _as_expr(c[0]), _as_expr(c[1]), span=self._span(meta))

    def and_op(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp("and", _as_expr(c[0]), _as_expr(c[1]), span=self._span(meta))

    def logical_not(self, meta: Meta, c: list[object]) -> n.Not:
        return n.Not(_as_expr(c[0]), span=self._span(meta))

    # The right-hand keywords of `is` / `is not` are a closed set: `none` and
    # `empty` dispatch to the absence/emptiness checks; anything else is
    # ordinary equality (BinOp, the same node `==` used to build).

    def compare_is(self, meta: Meta, c: list[object]) -> n.IsCheck | n.BinOp:
        rhs = c[1]
        if isinstance(rhs, n.NameRef) and rhs.name in ("none", "empty"):
            kind = "none" if rhs.name == "none" else "empty"
            return n.IsCheck(_as_expr(c[0]), kind, span=self._span(meta))
        return n.BinOp("is", _as_expr(c[0]), _as_expr(rhs), span=self._span(meta))

    def compare_is_not(self, meta: Meta, c: list[object]) -> n.IsCheck | n.BinOp:
        rhs = c[1]
        if isinstance(rhs, n.NameRef) and rhs.name in ("none", "empty"):
            kind = "not_none" if rhs.name == "none" else "not_empty"
            return n.IsCheck(_as_expr(c[0]), kind, span=self._span(meta))
        return n.BinOp("is_not", _as_expr(c[0]), _as_expr(rhs), span=self._span(meta))

    def players_where(self, meta: Meta, c: list[object]) -> n.PlayerQuery:
        return n.PlayerQuery(kind="set", where=_as_expr(c[0]), span=self._span(meta))

    def the_player_where(self, meta: Meta, c: list[object]) -> n.PlayerQuery:
        return n.PlayerQuery(kind="pick", where=_as_expr(c[0]), span=self._span(meta))

    def the_first_player_from_where(
        self, meta: Meta, c: list[object]
    ) -> n.PlayerQuery:
        # c: [start (sum-level), where]. The ring search: one inclusive lap
        # from `start` in the game's direction (nodes.PlayerQuery docstring).
        return n.PlayerQuery(
            kind="first_from",
            where=_as_expr(c[1]),
            start=_as_expr(c[0]),
            span=self._span(meta),
        )

    def number_players_where(self, meta: Meta, c: list[object]) -> n.PlayerQuery:
        return n.PlayerQuery(kind="count", where=_as_expr(c[0]), span=self._span(meta))

    def comp_op(self, meta: Meta, c: list[Token]) -> str:
        return str(c[0])

    def compare(self, meta: Meta, c: list[object]) -> n.BinOp:
        op = str(c[1])
        if op in ("==", "!="):
            # Retired spellings (decisions.md "The expression register"): the
            # diagnostic grammar owns the tokens so the rejection can name the fix.
            word = "is" if op == "==" else "is not"
            raise DiagnosticError(
                Told(Diagnostic(
                    Severity.ERROR,
                    f"`{op}` is not an operator in this language — equality "
                    f"is the word form: write `{word}`",
                    self._span(meta),
                    code=Code.WRONG_SPELLING,
                ), self._author)
            )
        return n.BinOp(op, _as_expr(c[0]), _as_expr(c[2]), span=self._span(meta))

    def membership(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp("in", _as_expr(c[0]), _as_expr(c[1]), span=self._span(meta))

    def add(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp("+", _as_expr(c[0]), _as_expr(c[1]), span=self._span(meta))

    def sub(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp("-", _as_expr(c[0]), _as_expr(c[1]), span=self._span(meta))

    def mul(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp("*", _as_expr(c[0]), _as_expr(c[1]), span=self._span(meta))

    def offset_by(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp(
            "offset_by", _as_expr(c[0]), _as_expr(c[1]), span=self._span(meta)
        )

    def divided_by_rounded_up(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp(
            "divided_by_rounded_up",
            _as_expr(c[0]),
            _as_expr(c[1]),
            span=self._span(meta),
        )

    def divided_by_rounded_down(self, meta: Meta, c: list[object]) -> n.BinOp:
        return n.BinOp(
            "divided_by_rounded_down",
            _as_expr(c[0]),
            _as_expr(c[1]),
            span=self._span(meta),
        )

    def div_symbol(self, meta: Meta, c: list[object]) -> n.BinOp:
        # Retired spellings (decisions.md "The expression register"): the
        # diagnostic grammar owns the tokens so the rejection can name the fix.
        # `//` is absent by necessity, not oversight — it introduces a
        # comment, so no builder can ever see it (the grammar's factor
        # comment and tests/test_divided_by.py's characterization).
        symbol = str(c[1])
        if symbol == "/":
            hint = (
                "division names its rounding: write "
                "`a divided by b rounded down` (floor) or "
                "`a divided by b rounded up` (ceiling)"
            )
        else:  # "%"
            hint = (
                "there is no remainder form; write "
                "`a - (a divided by b rounded down) * b`"
            )
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"`{symbol}` is not an operator in this language — {hint}",
                self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def arg_list(self, meta: Meta, c: list[object]) -> tuple[object, ...]:
        return tuple(c)

    def member(self, meta: Meta, c: list[object]) -> n.Member:
        return n.Member(obj=_as_expr(c[0]), field=str(c[1]), span=self._span(meta))

    def subscript(self, meta: Meta, c: list[object]) -> n.Subscript:
        return n.Subscript(
            obj=_as_expr(c[0]), index=_as_expr(c[1]), span=self._span(meta)
        )


    def card_literal(self, meta: Meta, c: list[object]) -> n.CardLiteral:
        return n.CardLiteral(rank=str(c[0]), suit=str(c[1]), span=self._span(meta))

    def all_players(self, meta: Meta, c: list[object]) -> n.AllPlayers:
        return n.AllPlayers(span=self._span(meta))

    def choose_integer(self, meta: Meta, c: list[object]) -> n.Choose:
        # `up to N` and `excluding e` are optional; with maybe_placeholders
        # each group always fills its slot (c[2] the INT token, c[3] the
        # exclusion expression, None when absent), so a plain None-check does
        # it — matching the unconditional-index convention at `round_stmt`.
        ceiling: int | None = None
        if c[2] is not None:
            assert isinstance(c[2], Token)
            ceiling = int(c[2])
        return n.Choose(
            domain="integer",
            lo=_as_expr(c[0]),
            hi=_as_expr(c[1]),
            ceiling=ceiling,
            excluding=None if c[3] is None else _as_expr(c[3]),
            span=self._span(meta),
        )

    def call(self, meta: Meta, c: list[object]) -> n.Call:
        args = c[1] if len(c) > 1 and c[1] is not None else ()
        assert isinstance(args, tuple)
        return n.Call(func=str(c[0]), args=args, span=self._span(meta))

    def int_lit(self, meta: Meta, c: list[Token]) -> n.IntLit:
        return n.IntLit(int(c[0]), span=self._span(meta))

    def neg_int_lit(self, meta: Meta, c: list[Token]) -> n.IntLit:
        return n.IntLit(-int(c[0]), span=self._span(meta))

    def list_lit(self, meta: Meta, c: list[object]) -> n.ListLit:
        return n.ListLit(
            elements=tuple(_as_expr(x) for x in c), span=self._span(meta)
        )

    def str_lit(self, meta: Meta, c: list[Token]) -> n.StrLit:
        return n.StrLit(str(c[0])[1:-1], span=self._span(meta))

    def name_ref(self, meta: Meta, c: list[Token]) -> n.NameRef:
        return n.NameRef(str(c[0]), span=self._span(meta))

    def index_expr(self, meta: Meta, c: list[object]) -> object:
        return _as_expr(c[0])

    def zone_expr(self, meta: Meta, c: list[object]) -> object:
        assert isinstance(c[0], Token)
        base: object = self._name(c[0])
        if len(c) > 1 and c[1] is not None:
            return n.Subscript(obj=base, index=_as_expr(c[1]), span=self._span(meta))  # type: ignore[arg-type]
        return base

    # --- top level ---

    def game(self, meta: Meta, c: list[object]) -> n.Game:
        name = str(c[0])
        players: n.PlayersSpec | None = None
        deck: _Deck | None = None
        pieces: _Pieces | None = None
        direction: str | None = None
        ranking: tuple[str, ...] = ()
        ranking_convention: str | None = None
        suit_ranking: n.SuitRanking | None = None
        rank_sequence: n.RankSequence | None = None
        # The answers the block spellings lower to, in source order.
        lowered: list[n.FunctionDef] = []
        primitives: n.PrimitivesBlock | None = None
        teams: tuple[tuple[int, ...], ...] = ()
        max_length: int | None = None
        positions: tuple[n.PositionDecl, ...] = ()
        board: n.BoardDecl | None = None
        zones: tuple[n.ZoneDecl, ...] = ()
        state: n.StateBlock | None = None
        phases: list[n.Phase] = []
        uses: list[n.UsesDecl] = []
        winner: n.Winner | None = None
        loser: n.Loser | None = None
        stop_result: n.StopResult | None = None

        # Every game clause except `phase` is single-valued; the grammar
        # (`game_item*`) accepts repeats, so keeping the last one would
        # silently discard the first (decisions.md "Surface totality"):
        # reject at the repeated clause. `merge_hint` distinguishes the
        # block clauses (whose declarations merge) from the scalar ones.
        seen: set[str] = set()

        # `span` is Optional only because AST nodes type it so; every node
        # this builder constructs carries one.
        def once(clause: str, span: Span | None, merge_hint: bool = False) -> None:
            if clause in seen:
                what, fix = (
                    (f"`{clause}` block", "merge the declarations into it")
                    if merge_hint
                    else (
                        f"`{clause}`",
                        "the repeat would silently replace the first; keep one",
                    )
                )
                raise DiagnosticError(
                    Told(Diagnostic(
                        Severity.ERROR,
                        f"a game declares one {what} — {fix}",
                        span,
                        code=Code.WRITTEN_TWICE,
                    ), self._author)
                )
            seen.add(clause)

        for item in c[1:]:
            if isinstance(item, n.PlayersSpec):
                once("players:", item.span)
                players = item
            elif isinstance(item, _Deck):
                once("cards:", item.span)
                deck = item
            elif isinstance(item, _Pieces):
                once("pieces:", item.span)
                pieces = item
            elif isinstance(item, _Direction):
                once("direction:", item.span)
                direction = item.value
            elif isinstance(item, _Ranking):
                once("ranking:", item.span)
                ranking = item.ranks
                ranking_convention = item.convention
            elif isinstance(item, n.SuitRanking):
                once("suit ranking:", item.span)
                suit_ranking = item
            elif isinstance(item, n.RankSequence):
                once("sequence:", item.span)
                rank_sequence = item
            elif isinstance(item, _CardPointsTable):
                once("card_points { }", item.span, merge_hint=True)
                lowered.append(_lower_card_points(item))
            elif isinstance(item, n.PrimitivesBlock):
                once("primitives { }", item.span, merge_hint=True)
                primitives = item
            elif isinstance(item, _Teams):
                once("teams:", item.span)
                teams = item.teams
            elif isinstance(item, _MaxLength):
                once("max_length:", item.span)
                max_length = item.value
            elif isinstance(item, _Positions):
                once("positions { }", item.span, merge_hint=True)
                positions = item.positions
            elif isinstance(item, n.BoardDecl):
                once("board:", item.span)
                board = item
            elif isinstance(item, _Zones):
                once("zones { }", item.span, merge_hint=True)
                zones = item.zones
            elif isinstance(item, n.StateBlock):
                once("state { }", item.span, merge_hint=True)
                state = item
            elif isinstance(item, n.UsesDecl):
                # No `once`: a game uses as many libraries as it draws on. A
                # REPEATED name is still a defect (the second import is a no-op),
                # and is guarded in resolve, where the library names are known.
                uses.append(item)
            elif isinstance(item, n.Phase):
                phases.append(item)
            elif isinstance(item, n.Winner):
                once("winner:", item.span)
                winner = item
            elif isinstance(item, n.Loser):
                once("loser:", item.span)
                loser = item
            elif isinstance(item, n.StopResult):
                once("at max_length:", item.span)
                stop_result = item
            else:
                raise AssertionError(f"unexpected game item: {item!r}")

        # `players:` and a content clause (`cards:`/`pieces:`) are the
        # clauses the AST itself makes mandatory (`Game.players` /
        # `Game.deck` are non-optional), so this builder is the last layer
        # where their absence exists to report — the optionally-representable
        # mandatory clauses (`max_length:`, `winner:`/`loser:`) are guarded in
        # resolve instead. Bag-first so a game missing both hears about both
        # at once (`attribution.raise_if_errors`' idiom).
        bag = DiagnosticBag()
        game_span = self._span(meta)
        if players is None:
            bag.error(
                f"game '{name}' must declare `players: <n>` (or `players: "
                f"<lo> .. <hi>`) — the seat count that sizes every per-player "
                f"zone and the turn ring",
                game_span,
                code=Code.MISSING_DECLARATION,
            )
        if deck is not None and pieces is not None:
            # Span on whichever clause appears later, as `once()` points at
            # the repeat.
            bag.error(
                "a game declares `cards:` or `pieces:`, not both — no game "
                "has witnessed needing both",
                pieces.span if pieces.span.start > deck.span.start else deck.span,
                code=Code.CONFLICTING_CLAUSES,
            )
        elif deck is None and pieces is None:
            bag.error(
                f"game '{name}' must declare `cards: <deck>` or `pieces: "
                f"<set>` — the components it is played with (e.g. `cards: "
                f"standard52`)",
                game_span,
                code=Code.MISSING_DECLARATION,
            )
        if bag.has_errors:
            raise DiagnosticError(*(Told(d, self._author) for d in bag.items))
        # Shadow Guard for mypy narrowing only: the bag raise above is the
        # Owner Guard (players present, and exactly one content clause).
        assert players is not None
        content: _Deck | _Pieces | None = deck if deck is not None else pieces
        assert content is not None
        return n.Game(
            name=name,
            players=players,
            deck=content.name,
            content_flavor="card" if isinstance(content, _Deck) else "piece",
            zones=zones,
            direction=direction,
            ranking=ranking,
            ranking_convention=ranking_convention,
            suit_ranking=suit_ranking,
            rank_sequence=rank_sequence,
            primitives=primitives,
            functions=tuple(lowered),
            teams=teams,
            positions=positions,
            board=board,
            max_length=max_length,
            state=state,
            phases=tuple(phases),
            winner=winner,
            loser=loser,
            stop_result=stop_result,
            rules=(),
            uses=tuple(uses),
            span=self._span(meta),
        )

    def parameter(self, meta: Meta, c: list[object]) -> n.Parameter:
        # c: NAME(param), payload_type string (carries a trailing `?` if nullable).
        # One builder for all four parameter-bearing constructs — move types,
        # functions, procedures, rules — because the grammar now has one
        # production for them. Per-construct type constraints stay in each
        # construct's own Owner Guard, not here.
        return n.Parameter(
            name=str(c[0]), type_name=str(c[1]), span=self._span(meta)
        )

    def move_when(self, meta: Meta, c: list[object]) -> _MoveWhen:
        return _MoveWhen(c[0])

    def move_effect(self, meta: Meta, c: list[object]) -> _MoveEffect:
        return _MoveEffect(tuple(_as_stmt(s) for s in c))

    def payload_plain(self, meta: Meta, c: list[object]) -> str:
        return str(c[0])

    def payload_optional(self, meta: Meta, c: list[object]) -> str:
        # A nullable payload type keeps its `?` in the name string; the type
        # registry strips it and resolves the inner type as optional.
        return str(c[0]) + "?"

    def outcome_case(self, meta: Meta, c: list[object]) -> n.OutcomeCase:
        # c: NAME(tag), then 0+ payload-type strings (a None placeholder stands in
        # for the absent optional group — filter to the real payload strings).
        payloads = tuple(x for x in c[1:] if isinstance(x, str) and not isinstance(x, Token))
        return n.OutcomeCase(tag=str(c[0]), payload_types=payloads, span=self._span(meta))

    def outcome_set(
        self, meta: Meta, c: list[n.OutcomeCase]
    ) -> tuple[n.OutcomeCase, ...]:
        return tuple(c)

    def produce_stmt(self, meta: Meta, c: list[object]) -> n.Produce:
        # The optional payload group may leave a None placeholder; drop it.
        payloads = tuple(_as_expr(x) for x in c[1:] if x is not None)
        return n.Produce(tag=str(c[0]), payloads=payloads, span=self._span(meta))

    def produce_arm(self, meta: Meta, c: list[object]) -> n.ProduceArm:
        # c: NAME(tag), 0+ NAME binder tokens (or a None placeholder), then 0+
        # lowered statements. Binders are Tokens; body statements are nodes.
        tag = str(c[0])
        binders = tuple(str(x) for x in c[1:] if isinstance(x, Token))
        body = tuple(
            _as_stmt(s) for s in c[1:] if s is not None and not isinstance(s, Token)
        )
        return n.ProduceArm(tag=tag, binders=binders, body=body, span=self._span(meta))

    def produces_stmt(self, meta: Meta, c: list[object]) -> n.Produces:
        return n.Produces(
            phase=str(c[0]),
            arms=tuple(x for x in c[1:] if isinstance(x, n.ProduceArm)),
            span=self._span(meta),
        )

    def continue_to(self, meta: Meta, c: list[object]) -> n.ContinueTo:
        return n.ContinueTo(phase=str(c[0]), span=self._span(meta))

    def skip_stmt(self, meta: Meta, c: list[object]) -> n.SkipToNextHand:
        return n.SkipToNextHand(span=self._span(meta))

    def move_params(self, meta: Meta, c: list[object]) -> tuple[n.Parameter, ...]:
        return tuple(x for x in c if isinstance(x, n.Parameter))

    def stake_wager(self, meta: Meta, c: list[object]) -> _MoveStake:
        return _MoveStake("wager", self._span(meta))

    def stake_concession(self, meta: Meta, c: list[object]) -> _MoveStake:
        return _MoveStake("concession", self._span(meta))

    def move_stake_flag_reject(self, meta: Meta, c: list[object]) -> None:
        # The flag habit: every scalar clause a designer has met takes a colon.
        # The diagnostic grammar owns the shape so the rejection can name the fix.
        row = next(x for x in c if isinstance(x, _MoveStake))
        raise DiagnosticError(
            Told(Diagnostic(
                Severity.ERROR,
                f"`{row.stake}` is a row, not a flag — write `{row.stake}` alone "
                f"under the move's name; a move that stakes nothing is written "
                f"by leaving the row out",
                row.span or self._span(meta),
                code=Code.WRONG_SPELLING,
            ), self._author)
        )

    def move_stake_after_when_reject(self, meta: Meta, c: list[object]) -> None:
        rows = [x for x in c if isinstance(x, _MoveStake)]
        late = rows[-1]
        flagged = any(isinstance(x, Token) and x.type == "STAKE_FLAG_COLON" for x in c)
        if len(rows) == 2:
            message = (
                f"a move type carries one Stake row — `{rows[0].stake}` stands "
                f"under its name, so delete the `{late.stake}` after `when:`"
            )
        elif flagged:
            message = (
                f"`{late.stake}` is a row, not a flag, and it stands with the "
                f"move's name, before `when:` — write `{late.stake}` alone there"
            )
        else:
            message = (
                f"`{late.stake}` stands with the move's name, before `when:` — "
                f"it says what the move is, not when it is legal"
            )
        raise DiagnosticError(Told(Diagnostic(Severity.ERROR, message, late.span or self._span(meta), code=Code.OUT_OF_PLACE), self._author))

    def move_type_def(self, meta: Meta, c: list[object]) -> n.MoveTypeDef:
        name = str(c[0])
        when_pred: object | None = None
        effect: tuple[object, ...] = ()
        stake: n.Stake | None = None
        params: tuple[n.Parameter, ...] = ()
        for item in c[1:]:
            match item:
                case _MoveWhen():
                    when_pred = _as_expr(item.pred)
                case _MoveEffect():
                    effect = item.body
                case _MoveStake():
                    stake = item.stake
                case tuple():
                    params = item
                case None:
                    pass  # an absent optional group
                case _:
                    raise AssertionError(f"move_type_def: unexpected child {item!r}")
        return n.MoveTypeDef(
            name=name,
            when=when_pred,  # type: ignore[arg-type]
            effect=effect,  # type: ignore[arg-type]
            params=params,
            stake=stake,
            span=self._span(meta),
        )

    def function_def(self, meta: Meta, c: list[object]) -> n.FunctionDef:
        # c: NAME, parameter* (n.Parameter), expr(body). The body is the last child.
        name = str(c[0])
        params = tuple(x for x in c if isinstance(x, n.Parameter))
        return n.FunctionDef(
            name=name, params=params, body=_as_expr(c[-1]), span=self._span(meta)
        )

    def procedure_def(self, meta: Meta, c: list[object]) -> n.ProcedureDef:
        # c: NAME, move_param* (n.Parameter), statement*. `maybe_placeholders`
        # leaves a None for an absent optional group; `_as_stmt` never sees it
        # because the params filter is by type and the body filter drops it.
        name = str(c[0])
        params = tuple(x for x in c if isinstance(x, n.Parameter))
        body = tuple(
            _as_stmt(s)
            for s in c[1:]
            if s is not None and not isinstance(s, n.Parameter)
        )
        return n.ProcedureDef(
            name=name, params=params, body=body, span=self._span(meta)
        )

    def run_stmt(self, meta: Meta, c: list[object]) -> n.RunStmt:
        name = str(c[0])
        args = tuple(_as_expr(a) for a in c[1:] if a is not None)
        return n.RunStmt(name=name, args=args, span=self._span(meta))

    def start(self, meta: Meta, c: list[object]) -> n.Game:
        # `start: top_item+` accepts any mix of definitions, so game-count
        # errors are reachable from source: without these Owner Guards a source
        # with no game would fail as an index error rather than a diagnostic,
        # and a second game would be silently discarded (decisions.md "Surface
        # totality"). One game per source.
        games = [x for x in c if isinstance(x, n.Game)]
        if not games:
            raise DiagnosticError(
                Told(Diagnostic(
                    Severity.ERROR,
                    "source declares no `game { }` block — a cardlang source "
                    "is one game plus its supporting definitions",
                    self._span(meta),
                    code=Code.ONE_GAME_PER_FILE,
                ), self._author)
            )
        if len(games) > 1:
            raise DiagnosticError(
                Told(Diagnostic(
                    Severity.ERROR,
                    f"source declares {len(games)} `game {{ }}` blocks — a "
                    "cardlang source is one game; move the others to their "
                    "own files",
                    games[1].span,
                    code=Code.ONE_GAME_PER_FILE,
                ), self._author)
            )
        game = games[0]
        rules: list[n.RuleDef] = []
        move_types: list[n.MoveTypeDef] = []
        written: list[n.FunctionDef] = []
        procedures: list[n.ProcedureDef] = []
        catalogues: list[n.CombinationCatalogue] = []
        # Exhaustive over `?top_item`'s builders: an item this arm is not
        # taught about would otherwise vanish from the game unread.
        for item in c:
            if isinstance(item, n.Game):
                continue
            if isinstance(item, n.RuleDef):
                rules.append(item)
            elif isinstance(item, n.MoveTypeDef):
                move_types.append(item)
            elif isinstance(item, n.FunctionDef):
                written.append(item)
            elif isinstance(item, n.ProcedureDef):
                procedures.append(item)
            elif isinstance(item, n.CombinationCatalogue):
                catalogues.append(item)
            else:
                raise AssertionError(f"unexpected top-level item: {item!r}")
        # The game block's lowered answers first, then the written functions,
        # each in source order.
        return replace(
            game,
            rules=tuple(rules),
            move_types=tuple(move_types),
            functions=game.functions + tuple(written),
            procedures=tuple(procedures),
            catalogues=tuple(catalogues),
        )


def _lower_card_points(table: _CardPointsTable) -> n.FunctionDef:
    """The `card_points { }` table as the `card_points` answer a designer would
    write: `function card_points(card : Card) = if card.rank is <k> then <v>
    elif ... else <else value, or 0>`, its arms in row order. A digit key is a
    numeric rank, written as a string (`card.rank is "10"`); any other key is
    the bare rank value."""

    def rank_is(entry: n.CardPointsEntry) -> n.Expr:
        span = entry.span
        key: n.Expr = (
            n.StrLit(entry.rank, span=span)
            if entry.rank.isdigit()
            else n.NameRef(entry.rank, span=span)
        )
        rank = n.Member(n.NameRef("card", span=span), "rank", span=span)
        return n.BinOp("is", rank, key, span=span)

    first, *rest = table.entries
    body = n.IfExpr(
        cond=rank_is(first),
        then=n.IntLit(first.value, span=first.span),
        elifs=tuple((rank_is(e), n.IntLit(e.value, span=e.span)) for e in rest),
        otherwise=n.IntLit(table.else_value or 0, span=table.span),
        span=table.span,
    )
    return n.FunctionDef(
        name="card_points",
        params=(n.Parameter("card", "Card", span=table.span),),
        body=body,
        span=table.span,
        spelled_as=n.LoweredSpelling(
            "card_points_table", "card_points", table.entries, table.else_value, table.span
        ),
    )


def _as_expr(value: object) -> n.Expr:
    """Assert a transformer child is an expression node (helps mypy + catches
    transform gaps loudly)."""
    assert not isinstance(value, (Tree, Token)), f"unlowered node: {value!r}"
    return value  # type: ignore[return-value]


def _as_stmt(value: object) -> n.Stmt:
    assert not isinstance(value, (Tree, Token)), f"unlowered node: {value!r}"
    return value  # type: ignore[return-value]


class UnrenderableTerminal(Exception):
    """A grammar terminal with no word a designer could have typed.

    The Author is the engine maintainer who edited `cardlang.lark`, never a
    designer, so this is loud in the maintainer's channel rather than folded
    into a diagnostic. It is raised where the parser is BUILT, so every parse
    crosses it — a check reached only from an error path can go unrun.
    """


#: Terminals whose pattern spells no word a designer would recognize, mapped to
#: what they are called in `docs/`. Everything else renders from the pattern
#: itself (`_render_terminal`), so a keyword added to the grammar needs no row
#: here; only a terminal that matches a CLASS of text does, because a class has
#: a name the regex does not carry.
_WORD_OVERRIDES: dict[str, str] = {
    "NAME": "a name",
    "QNOUN": "a name",
    "CARD_POINTS_KEY": "a name",
    "CARD_RANK_NAME": "a rank name",
    "SUIT_RANKING_NAME": "a suit name",
    "RESULT_VAR_NAME": "a state variable name",
    "OF_A_KIND": "`of a kind`",
    "INT": "a whole number",
    "STRING": "a quoted string",
    "LINE_COMMENT": "a `//` comment",
    "WS": "a space or line break",
    # The braces carry a word as well as the character: a designer chasing an
    # unclosed block is looking for the end of something, not for a glyph.
    "LBRACE": "an opening `{`",
    "RBRACE": "a closing `}`",
}

# A trailing `(?!...)` is the keyword-anchoring guard (tests/test_keyword_anchoring.py),
# not part of the spelling.
_TRAILING_ANCHOR = re.compile(r"\(\?\![^)]*\)$")
# A regex source that matches exactly one literal string: ordinary characters
# and backslash escapes, and none of the metacharacters that would make it a
# class, a repetition or a group.
_ONE_LITERAL = re.compile(r"(?:[^\\\[\]().*+?{}|^$]|\\.)+")


def _literal(source: str) -> str | None:
    """The single string `source` matches, or None if it matches more than one."""
    return re.sub(r"\\(.)", r"\1", source) if _ONE_LITERAL.fullmatch(source) else None


def _render_terminal(terminal: object) -> str | None:
    """The designer's word for one terminal, derived from its own pattern.

    Three rules cover the grammar's whole table bar the classes named in
    `_WORD_OVERRIDES`: a plain string literal quotes itself; a regex that
    spells one literal (every `_<WORD>_KW`, plus `RANK_CONV`) quotes that
    literal; and a regex that is an alternation of literals (`COMP_OP`,
    `TRANSFER_VERB`, …) lists them in the order the grammar writes them.
    Deriving rather than listing is what keeps the words from drifting from
    the grammar (design-notes/architect-principles.md, P9).
    """
    name = getattr(terminal, "name", "")
    override = _WORD_OVERRIDES.get(name)
    if override is not None:
        return override
    pattern = terminal.pattern  # type: ignore[attr-defined]
    source = pattern.value
    if type(pattern).__name__ == "PatternStr":
        return f"`{source}`"
    body = _TRAILING_ANCHOR.sub("", source)
    single = _literal(body)
    if single is not None:
        return f"`{single}`"
    if body.startswith("(?:") and body.endswith(")"):
        parts = [_literal(part) for part in body[3:-1].split("|")]
        if parts and all(part is not None for part in parts):
            return _join(f"`{part}`" for part in parts if part is not None)
    return None


def _join(words: Iterable[str]) -> str:
    """`a`, `b` or `c` — the language's own list voice, not a Python repr."""
    items = list(words)
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} or {items[-1]}"


def _check_every_terminal_renders(terminals: Iterable[object]) -> None:
    """Refuse a grammar whose terminals cannot all be spoken to a designer.

    The runtime half of the closed-domain pin (decisions.md "Closed-domain
    completeness"); the static half is
    tests/test_parse_diagnostics.py::test_every_terminal_has_a_designer_word.
    """
    unrenderable = sorted(
        str(getattr(t, "name", t)) for t in terminals if _render_terminal(t) is None
    )
    if unrenderable:
        raise UnrenderableTerminal(
            f"grammar terminal(s) {', '.join(unrenderable)} have no word a "
            "designer could have typed, so a syntax error naming one would "
            "leak a grammar name — add a row to `_WORD_OVERRIDES` in "
            "cardlang/parse.py giving each the name it has in docs/"
        )


@lru_cache(maxsize=1)
def _terminal_words() -> dict[str, str]:
    """Every terminal's designer word, keyed by terminal name. Total by
    construction: `_parser()` refuses to build a grammar with a gap in it."""
    return {t.name: _render_terminal(t) or "" for t in _parser().terminals}


def _designer_word(name: str) -> str:
    """The designer's word for a terminal name; empty for a name the grammar
    does not define, which a rendered expectation drops rather than shows."""
    return _terminal_words().get(name, "")


def _spelling(word: str) -> str:
    """The literal inside a rendered word, for comparing against what was typed.

    Ranking on the whole rendering would score its English — "a closing `}`"
    resembles a misspelled keyword through the article, not through the brace.
    """
    quoted = re.search(r"`([^`]*)`", word)
    return quoted.group(1) if quoted else ""


@cache
def _brace_terminals() -> tuple[str, str]:
    """The terminal names for `{` and `}`, read from the compiled table.

    They are the one pair a context-free scan can trust: no other terminal of
    this grammar matches either character.
    """
    named = {
        str(getattr(t.pattern, "value", "")): t.name
        for t in _parser().terminals
        if getattr(t.pattern, "value", None) in ("{", "}")
    }
    return named["{"], named["}"]


@cache
def _block_opener_words() -> frozenset[str]:
    """Every word a block can begin with, derived from the grammar's own rules.

    A block-opening production leads with its keyword and carries `{`, so the
    set is the first symbol of each such rule spoken through
    ``_designer_word``. Deriving rather than listing is what lets a block
    construct added to the grammar name itself: a listed set would leave the
    new one nameless and nothing would say so. A first symbol that spells a
    CLASS of text rather than one word — the name of a `produces` arm — renders to prose with no literal
    in it and so is not a word a header can be recognised by.
    """
    lbrace, _ = _brace_terminals()
    words: set[str] = set()
    for rule in _parser().rules:
        names = [symbol.name for symbol in rule.expansion]
        if lbrace not in names:
            continue
        word = _spelling(_designer_word(str(names[0])))
        if word and word.replace("_", "").isalnum():
            words.add(word)
    return frozenset(words)


def _expected_words(exc: UnexpectedInput, typed: str) -> tuple[str, ...]:
    """What the grammar accepts at the failure point, in the designer's words.

    Ranked by resemblance to what was actually typed, so a misspelled clause
    keyword meets its own spelling first. Where nothing resembles it — a stray
    keystroke resembles no word — a spelled alternative outranks a punctuation
    one, because a designer at a clause position is reaching for a word. Ties
    break on the word itself, so the order is stable and a golden can pin it.
    """
    names = getattr(exc, "allowed", None) or getattr(exc, "expected", None) or ()
    words = {
        word
        for word in (_designer_word(str(getattr(t, "name", t))) for t in names)
        if word
    }

    def rank(word: str) -> tuple[float, bool, str]:
        spelling = _spelling(word)
        return (
            -resemblance(typed, spelling),
            not spelling[:1].isalpha(),
            word,
        )

    return tuple(sorted(words, key=rank))


#: How many alternatives a designer is asked to read before the clause
#: summarizes instead. Past this the set is the grammar's shape, not advice.
_MAX_EXPECTED_SHOWN = 3


def _expected_clause(exc: UnexpectedInput, typed: str) -> str:
    words = _expected_words(exc, typed)
    if not words:
        return ""
    if len(words) <= _MAX_EXPECTED_SHOWN:
        return f"; expected {_join(words)}"
    shown = _join(words[:_MAX_EXPECTED_SHOWN])
    return f"; expected {shown}, among others"


#: A run of word characters. No lexeme of this grammar can end inside one —
#: the identifier-shaped terminals run to the end of the run and every other
#: word-shaped terminal refuses a word character after it
#: (tests/test_keyword_anchoring.py) — so the run is one word both to the
#: lexer and to the designer, and quoting less of it would show them a
#: fragment their file does not contain.
_WORD_RUN = re.compile(r"[A-Za-z0-9_]+")


def _offending_lexeme(text: str, pos: int) -> str:
    """What the designer wrote at the failure point, quoted whole.

    The dynamic lexer reports the first CHARACTER it cannot place, so a
    misspelled keyword surfaces as its initial letter — as opaque to a
    designer as a terminal name — and `2foo` surfaces as the digit, which
    hides the suffix that is the whole mistake. A word run is quoted entire,
    because the word is what they can find in their file.

    A character outside printable ASCII is named as well as quoted. The ones
    that reach a game file arrive by paste — a byte-order mark, a non-breaking
    space, a smart quote — and each is either invisible in an editor or
    indistinguishable from the ASCII character it replaces, so quoting it
    alone shows the designer nothing to look for.
    """
    if pos >= len(text):
        return "end of file"
    rest = text[pos:]
    word = _WORD_RUN.match(rest)
    if word:
        return f"`{word.group()}`"
    char = rest[0]
    if char.isascii() and char.isprintable():
        return f"`{char}`"
    return f"`{char}` ({_character_name(char)})"


def _character_name(char: str) -> str:
    """A character's own name, so an invisible one can still be searched for.

    Unicode's name is the designer's handle on it — it is what an editor's
    "show invisibles" and a web search both use — and taking it from
    `unicodedata` rather than a table means a paste this language has not seen
    before is still named rather than shown as a blank.
    """
    try:
        return f"{unicodedata.name(char).lower()}, U+{ord(char):04X}"
    except ValueError:
        return f"U+{ord(char):04X}"


def _words_of(names: Iterable[object]) -> frozenset[str]:
    """The one-word spellings of the terminals in `names`, each read from its
    designer's word."""
    return frozenset(
        spelling
        for name in names
        for spelling in re.findall(r"`([^`]*)`", _designer_word(str(getattr(name, "name", name))))
        if _WORD_RUN.fullmatch(spelling) and spelling[:1].isalpha()
    )


@cache
def _keyword_words() -> frozenset[str]:
    """Every one-word spelling the grammar has."""
    return _words_of(_parser().terminals)


def _is_word(token: Token) -> bool:
    value = str(token.value)
    return _WORD_RUN.fullmatch(value) is not None and value[:1].isalpha()


#: The most parses one refusal's search for a misspelled keyword makes past
#: the parse that refused, beyond the word it refused at and the word just
#: before it: one to read what the grammar accepts at a word, one for each
#: keyword tried in its place, and those that check where a kept offer's next
#: refusal is told. A designed bound, so the search costs the same whatever
#: the file's size: a slip it does not reach within the bound is refused as
#: the parser refused it.
SLIP_PARSES = 6

#: The most words farther back than the word just before a refusal the search
#: tries as the slip, nearest first. A slip read as a name ends the item before
#: the failure a few words back, never a block back.
SLIP_WORDS = 4


class _Spent(Exception):
    """A search's parses are spent."""


@dataclass(slots=True)
class _Parses:
    """The parses left to one part of a search, and the one door every parse
    of it passes through."""

    left: int

    def parse(self, text: str, start: str) -> Tree[Token] | UnexpectedInput:
        """The main grammar's tree of `text`, or its refusal."""
        if self.left <= 0:
            raise _Spent
        self.left -= 1
        try:
            tree = _parser().parse(text, start=start)
        except UnexpectedInput as refused:
            return refused
        assert isinstance(tree, Tree)
        return tree


def _offset_of(refused: UnexpectedInput, text: str) -> int:
    reported = getattr(refused, "pos_in_stream", None)
    return len(text) if reported is None or reported < 0 else int(reported)


def _past_with(
    text: str,
    start: str,
    word: Token,
    past: int,
    names: Iterable[object],
    parses: _Parses,
    checks: _Parses | None,
) -> tuple[str, ...]:
    """The keywords among `names` that `word` nearly spells and that, written
    in its place, carry the main grammar's parse beyond offset `past` --
    and, where `checks` is given, whose next refusal, as this module would
    tell it, stands after the word, `checks` paying for finding out; an
    offer whose check `checks` cannot pay for is kept.

    A keyword whose reading is refused at the same place is no fix for the
    refusal, so it is not offered; nor is one whose next refusal would be
    told standing on the word or before it, which sends the designer back;
    nor a spelling only a twin of the Diagnostic Grammar takes there, which
    the main grammar refuses."""
    begin, end = int(word.start_pos or 0), int(word.end_pos or 0)
    offered: list[str] = []
    for keyword in near_misses(str(word.value), _words_of(names)):
        fixed = text[:begin] + keyword + text[end:]
        refused = parses.parse(fixed, start)
        if not isinstance(refused, UnexpectedInput):
            offered.append(keyword)
            continue
        at = _offset_of(refused, fixed)
        if at <= past + len(keyword) - (end - begin):
            continue
        if checks is not None:
            try:
                if _told_by_then(refused, fixed, start, at, begin, checks):
                    continue
            except _Spent:
                pass
        offered.append(keyword)
    return tuple(offered)


def _told_by_then(
    refused: UnexpectedInput, text: str, start: str, pos: int, by: int, parses: _Parses
) -> bool:
    """Whether a refusal of `text` at `pos` would be told standing on a word
    that begins at offset `by` or before it, the offers of the words before
    the refusal judged by where the parse is refused alone."""
    tokens = _scan(text).tokens
    for word in (*_just_before(tokens, pos), *_read_before(refused, tokens, pos)):
        if int(word.start_pos or 0) > by:
            continue
        names = _accepted_at(text, start, word, parses)
        if _past_with(text, start, word, pos, names, parses, None):
            return True
    return False


def _accepted_at(text: str, start: str, word: Token, parses: _Parses) -> tuple[object, ...]:
    """The terminals the main grammar accepts where `word` stands, for a word
    that nearly spells some keyword; none for any other. The text before
    the word is a prefix the grammar accepts, so the parse is refused at the
    word's offset."""
    if not near_misses(str(word.value), _keyword_words()):
        return ()
    at_word = parses.parse(text[: word.start_pos] + "\x00", start)
    if not isinstance(at_word, UnexpectedInput):
        return ()
    return tuple(getattr(at_word, "allowed", None) or getattr(at_word, "expected", None) or ())


def _in_a_clause(item: object) -> bool:
    """Whether an Earley item is part of the statement or clause the parser
    is in, not the block holding it: it has read no `{` and it is not a
    repetition taking its next element."""
    rule = getattr(item, "rule", None)
    ptr = getattr(item, "ptr", None)
    if rule is None or not isinstance(ptr, int):
        return False
    lbrace, _ = _brace_terminals()
    read = rule.expansion[:ptr]
    repeating = bool(read) and read[0].name == rule.origin.name
    return not repeating and all(symbol.name != lbrace for symbol in read)


def _just_before(tokens: tuple[Token, ...], pos: int) -> list[Token]:
    """The word just before a refusal at `pos`, where a word stands there."""
    before = [t for t in tokens if (t.end_pos or 0) <= pos]
    return [t for t in before[-1:] if _is_word(t)]


def _read_before(exc: UnexpectedInput, tokens: tuple[Token, ...], pos: int) -> list[Token]:
    """The words farther back than the one just before a refusal at `pos`
    that the parser may have read as a name, nearest first and at most
    `SLIP_WORDS`: those inside the statement or clause it was in there (the
    Earley items the refusal reports that ``_in_a_clause``, from the earliest
    one's start) and the word that ends the item before them, which a slip
    read as a name completes. A word that spells a keyword is the keyword
    written, and a word the text writes twice is a name the designer means
    (``_written_once``): neither is a slip this far back."""
    before = [t for t in tokens if (t.end_pos or 0) <= pos]
    items = getattr(exc, "considered_tokens", None) or ()
    starts = [int(item.start) for item in items if _in_a_clause(item)]
    earliest = min(starts, default=pos)
    inside = [t for t in before[:-1] if (t.start_pos or 0) >= earliest]
    ending = [t for t in before[:-1] if (t.end_pos or 0) <= earliest][-1:]
    farther = reversed(ending + inside)
    return [t for t in farther if _a_slip_this_far_back(tokens, t)][:SLIP_WORDS]


def _a_slip_this_far_back(tokens: tuple[Token, ...], word: Token) -> bool:
    """Whether `word` may be a slip searched for farther back than the
    refusal: a word that spells no keyword and that the text writes once."""
    return _is_word(word) and str(word.value) not in _keyword_words() and _written_once(tokens, word)


def _written_once(tokens: tuple[Token, ...], word: Token) -> bool:
    """Whether the text spells `word` nowhere else."""
    return sum(1 for t in tokens if t.value == word.value) == 1


def _misspelled_keyword(
    exc: UnexpectedInput, text: str, pos: int, start: str
) -> tuple[Token, tuple[str, ...]] | None:
    """The word a refusal at `pos` stands on when it is a misspelled keyword,
    with the keywords it is offered.

    The slip is the word AT the refusal where the grammar takes no name
    there, the word just BEFORE it where the grammar read the slip as a name
    and refused what follows (`shufle deck` is refused at `deck`), or a word
    farther back (`let n = al players where x` is refused at `where`;
    ``_read_before``). Each is offered the keywords the grammar accepts in
    its place that it nearly spells and that carry the parse past the
    refusal. The word refused at is offered first, but where the text
    writes it elsewhere, a slip before it the text writes once that is
    offered its keyword is told instead. The first two words cost at most
    their own keywords' parses and one to read the word before; the words
    farther back, and every check of where an offer's next refusal is told,
    share `SLIP_PARSES`."""
    parses = _Parses(SLIP_PARSES)
    tokens = _scan(text).tokens
    held: tuple[Token, tuple[str, ...]] | None = None
    after = [t for t in tokens if (t.start_pos or 0) >= pos]
    if after and after[0].start_pos == pos and _is_word(after[0]):
        following = int(after[1].start_pos or 0) if len(after) > 1 else len(text)
        names = getattr(exc, "allowed", None) or getattr(exc, "expected", None) or ()
        offered = _past_with(text, start, after[0], following, names, _Parses(NEAR_MISS_LIMIT), parses)
        if offered and _written_once(tokens, after[0]):
            return after[0], offered
        held = (after[0], offered) if offered else None
    for word in _just_before(tokens, pos):
        if held is not None and not _a_slip_this_far_back(tokens, word):
            break
        own = _Parses(1 + NEAR_MISS_LIMIT)
        offered = _past_with(text, start, word, pos, _accepted_at(text, start, word, own), own, parses)
        if offered:
            return word, offered
    try:
        for word in _read_before(exc, tokens, pos):
            offered = _past_with(text, start, word, pos, _accepted_at(text, start, word, parses), parses, parses)
            if offered:
                return word, offered
    except _Spent:
        return held
    return held


@dataclass(frozen=True, slots=True)
class SourceText:
    """The text a tree was parsed from, under its source name and the start
    symbol it was parsed under: what a refusal standing on a word reads to
    offer the keywords the grammar accepts there."""

    name: str
    text: str
    start: str = "start"


#: The most unresolved names one check looks up keywords for. A designed
#: bound, so a check costs the same parses whatever the number of names it
#: refuses: past it, a name is refused with its declared Near Misses alone.
KEYWORD_LOOKUPS = 3


@dataclass(slots=True)
class KeywordLookups:
    """The keyword lookups one check has left in the text it was parsed
    from (`KEYWORD_LOOKUPS`), each at most one parse to read what the
    grammar accepts at a word and one per keyword tried there."""

    source: SourceText
    left: int = KEYWORD_LOOKUPS


def keywords_in_place_of(lookups: KeywordLookups | None, span: Span | None) -> tuple[str, ...]:
    """The keywords the grammar accepts where the word at `span` stands in
    the looked-up text, that the word nearly spells and that, written in its
    place, give text the grammar derives reading them as those keywords;
    none for a span outside the text, for a word the text spells elsewhere
    (``_written_once``), and once the lookups are spent. A word nearly
    spelling no keyword costs no lookup."""
    if lookups is None or span is None or span.source_name != lookups.source.name:
        return ()
    source = lookups.source
    spelled = source.text[span.start : span.end]
    if _WORD_RUN.fullmatch(spelled) is None or not spelled[:1].isalpha():
        return ()
    word = Token("NAME", spelled, start_pos=span.start, end_pos=span.end)
    if not near_misses(spelled, _keyword_words()) or lookups.left <= 0:
        return ()
    if not _written_once(_scan(source.text).tokens, word):
        return ()
    lookups.left -= 1
    parses = _Parses(1 + NEAR_MISS_LIMIT)
    return tuple(
        keyword
        for keyword in near_misses(spelled, _words_of(_accepted_at(source.text, source.start, word, parses)))
        if _derives_reading(keyword, source, span, parses)
    )


def _derives_reading(keyword: str, source: SourceText, span: Span, parses: _Parses) -> bool:
    """Whether the main grammar derives `source` with `keyword` in place of
    the word at `span`, reading it as that keyword rather than as a name:
    the tree keeps a token there only where a terminal that does not spell
    the keyword read it."""
    tree = parses.parse(source.text[: span.start] + keyword + source.text[span.end :], source.start)
    if isinstance(tree, UnexpectedInput):
        return False
    read = [t for t in tree.scan_values(lambda v: isinstance(v, Token)) if t.start_pos == span.start]
    return all(keyword in _words_of([t.type]) for t in read)


#: How many characters no terminal admits a scan steps over before it gives
#: up. Each one costs a re-scan of the whole text, and past a handful the file
#: has a problem the failure's own sentence already names. A designed
#: constraint: the scan says it is incomplete and the diagnostic then claims
#: nothing about the file's structure, which is the honest answer.
_RESYNC_LIMIT = 8


@dataclass(frozen=True, slots=True)
class _Scan:
    """A source that does not parse, read as lexemes rather than as characters.

    `stops_at_string` is the offset of a `"` with no closing `"`: the STRING
    terminal is the only one that can begin there, so its own end is what the
    file is missing. A scan cannot step over it the way it steps over a
    character no terminal admits — everything after it is the string's body,
    and counting braces inside a text value would invent structure the
    designer did not write.

    `complete` is false wherever the scan stopped short, and every sentence
    about the file's structure is withheld when it is.
    """

    tokens: tuple[Token, ...]
    stops_at_string: int | None
    complete: bool


def _line_of(text: str, pos: int) -> int:
    """The 1-based line an offset falls on, in the DSL text's own numbering."""
    return text.count("\n", 0, pos) + 1


def _lex_as_far_as_possible(source: str) -> tuple[list[Token], int | None]:
    """Every lexeme of `source` up to the first character no terminal admits,
    with that character's offset."""
    tokens: list[Token] = []
    stream = _lexer().lex(source)
    while True:
        try:
            tokens.append(next(stream))
        except StopIteration:
            return tokens, None
        except UnexpectedCharacters as exc:
            return tokens, int(exc.pos_in_stream or 0)


@lru_cache(maxsize=8)
def _scan(text: str) -> _Scan:
    """`text` as lexemes, stepping over the characters no terminal admits.

    A character the lexer cannot place is BLANKED rather than sliced out, so
    every offset, line and column the rest of the scan reports is still the
    one in the designer's file. Slicing would leave two derivations of every
    position, which is the thing reading tokens exists to remove.
    """
    source = text
    tokens: list[Token] = []
    for _ in range(_RESYNC_LIMIT + 1):
        tokens, stopped = _lex_as_far_as_possible(source)
        if stopped is None:
            return _Scan(tuple(tokens), None, True)
        if source[stopped : stopped + 1] == '"':
            return _Scan(tuple(tokens), stopped, False)
        source = f"{source[:stopped]} {source[stopped + 1 :]}"
    return _Scan(tuple(tokens), None, False)


def _opener_word(header: list[Token]) -> str | None:
    """What a block is called, read from the lexemes between it and the brace
    that encloses it.

    Its own keyword where the header spells one: the first word of the line
    the header ends on when that word opens a block, so a `phase p repeat
    until X {` is the phase's; else the nearest opening keyword before the
    `{`, which is what names an `if` written after a `for each` on one line,
    or a condition carried over two lines. A header that spells no block
    keyword at all keeps its own first word, which is what a designer reads
    on a `produces` arm's line.
    """
    if not header:
        return None
    openers = _block_opener_words()
    head = next(token for token in header if token.line == header[-1].line)
    if head.value in openers:
        return str(head.value)
    for token in reversed(header):
        if token.value in openers:
            return str(token.value)
    return str(head.value)


@dataclass(frozen=True, slots=True)
class _Block:
    """An opening brace: the line it sits on, and what its block is called."""

    line: int
    word: str | None


def _open_blocks(scan: _Scan, pos: int) -> tuple[tuple[_Block, ...], int, int]:
    """The blocks open at `pos`, the shallowest depth reached from `pos` on,
    and the depth at the end of the scan.

    The shallowest depth is what says whether a block open AT the failure is
    ever closed: matching is last-opened-first-closed, so the blocks that
    survive are exactly the ones below every level the file returns to.
    """
    lbrace, rbrace = _brace_terminals()
    stack: list[_Block] = []
    headers: list[list[Token]] = [[]]
    closed: list[Token] = []
    depth = 0
    at_failure: tuple[_Block, ...] | None = None
    low: int | None = None
    for token in scan.tokens:
        if at_failure is None and (token.start_pos or 0) >= pos:
            at_failure, low = tuple(stack), depth
        if token.type == lbrace:
            stack.append(_Block(token.line or 1, _opener_word(headers[-1] or closed)))
            depth += 1
            closed = []
            headers.append([])
        elif token.type == rbrace:
            depth -= 1
            if stack:
                stack.pop()
            if len(headers) > 1:
                headers.pop()
            # A group that has closed leaves its own header standing, so a
            # phase body written under its outcome set is still the phase's.
            closed = headers[-1]
            headers[-1] = []
        else:
            headers[-1].append(token)
            closed = []
        if low is not None:
            low = min(low, depth)
    if at_failure is None or low is None:
        # The failure is past every lexeme: the blocks open there are the ones
        # the file ends inside, and none of them is ever closed.
        return tuple(stack), depth, depth
    return at_failure, low, depth


_StructuralVerdict = Literal[
    "balanced",
    "block_open_at_failure",
    "block_open_elsewhere",
    "surplus_close",
    "string_open_at_failure",
    "unscannable",
]


@dataclass(frozen=True, slots=True)
class _Structure:
    """What a failure's surroundings say about it, and whether that replaces
    the parser's own expectation."""

    verdict: _StructuralVerdict
    clause: str
    names_a_site: bool


def _structure(text: str, pos: int, line_offset: int) -> _Structure:
    """What a failure's surroundings earn the right to say about it.

    A block left open names a site only when the failure is INSIDE one: the
    innermost block open at the failure point that the file never closes,
    which is the one the designer was writing in. The innermost surviving to
    end of text is the wrong choice — matching is last-opened-first-closed, so
    a single missing `}` leaves the OUTERMOST block open, further from the
    mistake than the failure line itself. A block left open somewhere the
    failure is not says so and no more; naming it would send a designer to
    close a brace that has nothing to do with what they are reading.

    A surplus `}` names no line either. Which brace is surplus is not
    recoverable: every candidate matches equally well, so the count is all
    that can be said honestly.
    """
    scan = _scan(text)
    if scan.stops_at_string is not None:
        if scan.stops_at_string <= pos:
            line = _line_of(text, scan.stops_at_string) + line_offset
            return _Structure(
                "string_open_at_failure",
                f"; the quoted string opened on line {line} is never closed",
                True,
            )
        return _Structure("unscannable", "", False)
    if not scan.complete:
        return _Structure("unscannable", "", False)
    open_here, low, depth = _open_blocks(scan, pos)
    if depth < 0:
        return _Structure("surplus_close", "; this file has more `}` than `{`", False)
    if low > 0 and open_here:
        block = open_here[-1]
        named = f"the `{block.word} {{` block" if block.word else "the block"
        return _Structure(
            "block_open_at_failure",
            f"; {named} opened on line {block.line + line_offset} is never closed",
            True,
        )
    if depth > 0:
        return _Structure(
            "block_open_elsewhere", "; a block in this file is never closed", False
        )
    return _Structure("balanced", "", False)


def _aligned(expansion: tuple[str, ...], full: tuple[str, ...]) -> tuple[int, ...] | None:
    """Where each symbol of `expansion` stands in `full`, the production's
    expansion with every optional part written; None where `expansion` is
    not `full` with parts left out."""
    at: list[int] = []
    cursor = 0
    for symbol in expansion:
        while cursor < len(full) and full[cursor] != symbol:
            cursor += 1
        if cursor == len(full):
            return None
        at.append(cursor)
        cursor += 1
    return tuple(at)


@dataclass(frozen=True, slots=True)
class _ClauseForm:
    """A construct whose clauses keywords introduce, in the sequence its
    production fixes: `full` is the production with every optional part
    written, `words` the designer's spelling of each terminal in it (empty
    for an operand), `introducers` the positions where a keyword follows an
    operand, `optional` which positions some expansion leaves out, `repeats`
    the parts a designer may write any number of times, each spelled, and
    `variants` each expansion's positions in `full`."""

    full: tuple[str, ...]
    words: tuple[str, ...]
    introducers: tuple[int, ...]
    optional: tuple[bool, ...]
    repeats: dict[int, str]
    variants: dict[tuple[str, ...], tuple[int, ...]]

    def keyword(self, at: int) -> bool:
        return self.words[at] in _keyword_words()

    def first_word(self, at: int) -> str:
        return self.words[at]

    def clause(self, at: int) -> str:
        """The clause introduced at `at`, its keywords spelled and its
        operand an ellipsis."""
        words = []
        for here in range(at, len(self.full)):
            if not self.keyword(here):
                break
            words.append(self.words[here])
        return " ".join([*words, "..."])

    def written(self, lead: tuple[str, ...]) -> str:
        """The whole sequence as a designer writes it, `lead` standing for
        the keywords it opens with, a clause its production lets be left out
        in brackets, and a part that may be written any number of times
        bracketed as well."""
        pieces: list[str] = []
        bracketed = False
        for at in range(len(self.full)):
            if bracketed and (at in self.introducers or not self.optional[at] or at in self.repeats):
                pieces[-1] += "]"
                bracketed = False
            if at in self.repeats:
                pieces.append(f"[{self.repeats[at]}]")
                continue
            if at in self.introducers and self.optional[at]:
                pieces.append("[")
                bracketed = True
            piece = lead[at] if at < len(lead) else (self.words[at] or "...")
            if piece == "..." and pieces and pieces[-1].endswith("..."):
                continue
            if pieces and pieces[-1] == "[":
                pieces[-1] += piece
            else:
                pieces.append(piece)
        if bracketed:
            pieces[-1] += "]"
        return "`" + " ".join(pieces) + "`"

    @property
    def gloss(self) -> str:
        if self.repeats:
            return " (a clause in `[ ]` may be left out or written more than once)"
        if any(self.optional[at] for at in self.introducers):
            return " (a clause in `[ ]` may be left out)"
        return ""

    @property
    def stops(self) -> tuple[int, ...]:
        """Where a word refused after an operand names this construct: a
        clause's keyword, or the `{` that opens the construct's body, which
        no operand continues with either."""
        return tuple(
            at
            for at in range(1, len(self.full))
            if at in self.introducers
            or (self.words[at] == "{" and not self.words[at - 1])
        )

    @property
    def lead_count(self) -> int:
        count = 0
        while self.keyword(count):
            count += 1
        return count


def _parser_expansions(parser: Lark) -> dict[tuple[str, str | None], list[tuple[str, ...]]]:
    grouped: dict[tuple[str, str | None], list[tuple[str, ...]]] = {}
    for rule in parser.rules:
        alias = None if rule.alias is None else str(rule.alias)
        names = tuple(str(symbol.name) for symbol in rule.expansion)
        grouped.setdefault((str(rule.origin.name), alias), []).append(names)
    return grouped


@cache
def _clause_forms(parser: Lark | None = None) -> dict[tuple[str, str | None], _ClauseForm]:
    """Every construct whose clauses come in a fixed sequence, derived from
    a parser's compiled rules (the main parser's by default): a production
    that leads with a keyword and in which a keyword follows an operand at
    two places or more. Keyed by the production's rule and its
    alternative's name, which both parsers share; the symbols inside are
    the parser's own, since the names the parser generator gives a
    repeated part or an inline literal differ between the two. A part some
    of the production's expansions leave out is optional; a part written as
    a repetition of a rule that leads with a keyword is a repeatable clause.
    Deriving rather than listing is what lets a construct added to the
    grammar name its own sequence. A production only the Diagnostic Grammar
    writes is a refusal, not a construct of the language, and has no
    sequence to tell."""
    table = parser or _parser()
    spelled = {str(t.name): _spelling(_render_terminal(t) or "") for t in table.terminals}
    grouped = _parser_expansions(table)
    by_origin: dict[str, list[tuple[str, ...]]] = {}
    for (origin, _), expansions in grouped.items():
        by_origin.setdefault(origin, []).extend(expansions)

    def repeat_of(name: str) -> str | None:
        expansions = set(by_origin.get(name, ()))
        parts = {names[-1] for names in expansions}
        if len(parts) != 1 or expansions != {(part,) for part in parts} | {(name, part) for part in parts}:
            return None
        (part,) = parts
        longest = max(by_origin.get(part, [()]), key=len)
        if not longest or spelled.get(longest[0], "") not in _keyword_words():
            return None
        pieces: list[str] = []
        for symbol in longest:
            piece = spelled.get(symbol, "") or "..."
            if not (piece == "..." and pieces and pieces[-1] == "..."):
                pieces.append(piece)
        return " ".join(pieces)

    forms: dict[tuple[str, str | None], _ClauseForm] = {}
    for key, expansions in grouped.items():
        full = max(expansions, key=len)
        words = tuple(spelled.get(name, "") for name in full)
        if not full or words[0] not in _keyword_words():
            continue
        introducers = tuple(
            at
            for at in range(1, len(full))
            if words[at] in _keyword_words() and words[at - 1] not in _keyword_words()
        )
        if len(introducers) < 2:
            continue
        variants = {names: _aligned(names, full) for names in expansions}
        if any(at is None for at in variants.values()):
            continue
        kept = [set(at or ()) for at in variants.values()]
        optional = tuple(not all(at in each for each in kept) for at in range(len(full)))
        repeats = {at: part for at in range(len(full)) if (part := repeat_of(full[at])) is not None}
        forms[key] = _ClauseForm(
            full, words, introducers, optional, repeats,
            {k: v for k, v in variants.items() if v is not None},
        )
    if parser is not None and parser is not _parser():
        return {key: form for key, form in forms.items() if key in _clause_forms()}
    return forms


@cache
def _enclosable_forms() -> frozenset[tuple[str, str | None]]:
    """The constructs that can stand where an enclosing rule writes a keyword
    after them: every clause construct reachable from an operand that a
    keyword follows in any rule. A word refused after such a construct may
    be the enclosing rule's, which the parser's items do not show when the
    construct still owes a clause, so a repeat is never claimed for it."""
    grouped = _parser_expansions(_parser())
    spelled = {str(t.name): _spelling(_render_terminal(t) or "") for t in _parser().terminals}
    by_origin: dict[str, list[tuple[str, ...]]] = {}
    for (origin, _), expansions in grouped.items():
        by_origin.setdefault(origin, []).extend(expansions)
    todo = [
        names[at]
        for each in by_origin.values()
        for names in each
        for at in range(len(names) - 1)
        if names[at] in by_origin and spelled.get(names[at + 1], "") in _keyword_words()
    ]
    seen: set[str] = set()
    while todo:
        origin = todo.pop()
        if origin not in seen:
            seen.add(origin)
            todo.extend(name for names in by_origin[origin] for name in names if name in by_origin)
    return frozenset(key for key in _clause_forms() if key[0] in seen)


@dataclass(frozen=True, slots=True)
class _ClauseSentence:
    """What `_clause_sentence` tells: the sequence and, where the word
    repeats a clause already written, that clause; otherwise the clause owed
    before the word, or before which the word's clause belongs."""

    sequence: str
    repeated: str
    tail: str


def _clause_sentence(exc: UnexpectedInput, text: str, pos: int, parser: Lark) -> _ClauseSentence | None:
    """What to tell a designer whose keyword stands where the construct the
    parser holds open takes another clause, or None where no sentence about
    one construct is true.

    The construct is the innermost one the refusal's own Earley items hold
    between two of its clauses -- the item's next symbol one of the
    construct's clause keywords or the `{` opening its body -- where the
    word at `pos` is one of those. Only the parser's items say which
    construct a failure stands in: a construct with no braces leaves
    nothing in the text a scan of lexemes could match. A failure inside a
    clause's operand holds no such item, and is told as the parser refused
    it.
    """
    found = _WORD_RUN.match(text, pos)
    if found is None and not text.startswith("{", pos):
        return None
    word = "{" if found is None else found.group()
    forms = _clause_forms(parser)
    held: list[tuple[int, tuple[str, str | None], tuple[int, ...], int]] = []
    for item in getattr(exc, "considered_tokens", None) or ():
        rule = getattr(item, "rule", None)
        ptr = getattr(item, "ptr", None)
        if rule is None or not isinstance(ptr, int):
            continue
        key = (str(rule.origin.name), None if rule.alias is None else str(rule.alias))
        form = forms.get(key)
        names = tuple(str(symbol.name) for symbol in rule.expansion)
        at = None if form is None else form.variants.get(names)
        if form is None or at is None or not 0 < ptr < len(names) or at[ptr] not in form.stops:
            continue
        if word not in {form.first_word(i) for i in form.stops}:
            continue
        held.append((int(item.start), key, at[:ptr], at[ptr]))
    if not held:
        return None
    start = max(entry[0] for entry in held)
    innermost = {entry[1] for entry in held if entry[0] == start}
    keys = [key for key in forms if key in innermost]
    written_here = {
        str(token.value) for token in _scan(text).tokens if start <= (token.start_pos or 0) < pos
    }
    told = [
        _clause_tail(
            forms[key], key in _enclosable_forms(), word,
            [e for e in held if e[0] == start and e[1] == key], written_here,
        )
        for key in keys
    ]
    if any(tail is None for tail in told) or len({tail[0] for tail in told if tail}) != 1:
        return None
    tails = [tail for tail in told if tail is not None]
    first = forms[keys[0]]
    lead = tuple(
        str(token.value) for token in _scan(text).tokens if (token.start_pos or 0) >= start
    )[: first.lead_count]
    sequence = "; or as ".join(dict.fromkeys(forms[key].written(lead) for key in keys))
    whole = len({forms[k].clause(t[1]) for k, t in zip(keys, tails)}) == 1
    verb, named = tails[0]
    spelled = first.clause(named) if whole else f"{first.first_word(named)} ..."
    gloss = next((forms[key].gloss for key in keys if forms[key].gloss), "")
    stated = f"`{' '.join(lead)}` is written {sequence}{gloss}"
    if verb == "once":
        return _ClauseSentence(stated, spelled, "")
    # Where every clause the word begins stands before the one owed in the
    # sequence just printed, "comes before" would read as contradicting it.
    behind = all(
        (places := [i for i in forms[key].stops if forms[key].first_word(i) == word])
        and all(i < tail[1] for i in places)
        for key, tail in zip(keys, tails)
    )
    closing = f"is due where this `{word}` stands" if behind else f"comes before `{word}`"
    return _ClauseSentence(stated, "", f"so `{spelled}` {closing}")


def _clause_tail(
    form: _ClauseForm,
    enclosable: bool,
    word: str,
    held: list[tuple[int, tuple[str, str | None], tuple[int, ...], int]],
    written_here: set[str],
) -> tuple[str, int] | None:
    """Which true thing the construct's sequence says of `word`, or None.

    `owed`, a clause: the construct still owes a required clause, so the
    word stands where that clause is owed, whichever construct the designer
    meant the word for -- unless the word's own clause lies behind the one
    owed and an enclosing rule may take the word, or the clause owed is
    spelled earlier in the construct's text, where the parser read it as a
    name and a sentence asking for it would contradict the line. `once`, a
    clause: the word repeats a clause already written, said only of a
    construct no enclosing rule can follow with a keyword, since otherwise
    the repeat may be the enclosing rule's own clause."""
    read = set().union(*(set(entry[2]) for entry in held))
    due = min(entry[3] for entry in held)
    words = [i for i in form.stops if form.first_word(i) == word]
    ahead = [i for i in words if i >= due]
    owed = next((i for i in form.introducers if i >= due and not form.optional[i]), None)
    if owed is not None and (ahead or enclosable):
        if (ahead and ahead[0] <= owed) or form.first_word(owed) in written_here:
            return None
        return ("owed", owed)
    repeated = next((i for i in words if i in read), None)
    if enclosable or repeated is None:
        return None
    return ("once", repeated)


# A clause that is legal SOMEWHERE but not where it was written can only be
# reported by the parser as a character it cannot place, which names neither the
# mistake nor the fix. Keyed by the first word of the offending line, since
# that is what the designer has their cursor on.
#
# The hint states WHERE THE CLAUSE BELONGS. It deliberately does not say where
# the author currently is, because it cannot know: the parser reports a line,
# not an enclosing construct, so the same entry fires for a misplaced clause
# and for a clause in the right place with a bad argument list. An earlier
# wording asserted the container ("belongs to a `mode`, not a `phase`") and so
# told a designer already inside a phase to move the clause into a phase. Every
# entry must therefore read as true wherever it fires — a reminder of the
# clause's home, never a diagnosis of the author's position.
#: A clause keyword mapped to (the parse entry point whose text the hint's
#: sentence is TRUE of, or None for every one; the hint itself).
#:
#: The scope column is what keeps a hint from being read as a diagnosis of
#: something it cannot observe: the `primitives` sentence says a LIBRARY may
#: not declare the block, which is a fact about library text and false advice
#: appended to a game's own syntax error. A hint whose sentence holds
#: everywhere carries None and fires everywhere.
_PARSE_HINTS: dict[str, tuple[str | None, str]] = {
    "transition_to": (
        None,
        " — `transition_to:` is a mode clause: it declares an exit from a "
        "`mode NAME { }`, and its target is a sibling mode",
    ),
    "legal_moves": (
        None,
        " — `legal_moves:` is a phase clause: a mode toggles rules, never the "
        "move menu, so a mode body takes `active_rules:`/`transition_to:` only",
    ),
    "max_length": (
        None,
        " — `max_length:` takes a whole number and nothing more; what a game "
        "is worth when the engine stops it at its bound is a game clause of "
        "its own: `at max_length: tie`, `at max_length: as it stands`, or `at "
        "max_length: highest <variable>`",
    ),
    "primitives": (
        "library",
        " — `primitives { }` is a game clause: a Primitive's meaning belongs "
        "to ONE game, so a library — which several games import — may not "
        "declare one; write the block in the game",
    ),
}


@lru_cache(maxsize=1)
def _result_name_patterns() -> tuple[re.Pattern[str], re.Pattern[str]]:
    """The NAME terminal's pattern and RESULT_VAR_NAME's, read off the
    grammar: a word the first matches and the second refuses is one the
    game's clauses reserve."""
    terminals = {t.name: t for t in _parser().terminals}
    return (
        re.compile(terminals["NAME"].pattern.to_regexp()),
        re.compile(terminals["RESULT_VAR_NAME"].pattern.to_regexp()),
    )


def _reserved_result_name_hint(exc: UnexpectedInput, lexeme: str) -> str:
    """What to do when a result ranking's name is a word the game's clauses
    reserve. True at both of its sites: a state variable so named, and a
    ranking whose name is left off above the next clause."""
    names = getattr(exc, "allowed", None) or getattr(exc, "expected", None) or ()
    if "RESULT_VAR_NAME" not in {str(getattr(t, "name", t)) for t in names}:
        return ""
    word = lexeme.strip("`")
    name, result_name = _result_name_patterns()
    if not name.fullmatch(word) or result_name.fullmatch(word):
        return ""
    return (
        f" — `{word}` is reserved by the game's clauses, so it cannot be the "
        f"state variable a result ranks: if the variable is named `{word}`, "
        f"rename it (for example `{word}_left`); otherwise write the "
        f"variable's name before the next clause"
    )


def _parse_hint(text: str, pos: int, line: int, start: str) -> str:
    """Two probes, because Lark points at either end of the offending clause.

    A clause on its own line fails at the clause keyword itself; one written
    inline after `{` fails a few characters in. So try the lexeme AT the
    failure first, then fall back to the one the line begins with. Both are
    read as lexemes, so a clause keyword spelt inside a text value or a
    comment is not one and fires nothing.

    `start` is the entry point the text was parsed under, and a hint scoped to
    another one is withheld rather than qualified: a sentence a reader cannot
    act on is worse than no sentence.
    """

    def hint_for(keyword: str) -> str | None:
        row = _PARSE_HINTS.get(keyword)
        if row is None:
            return None
        scope, hint = row
        return hint if scope is None or scope == start else ""

    tokens = _scan(text).tokens
    at_failure = next(
        (t for t in tokens if (t.start_pos or 0) >= pos and t.line == line), None
    )
    if at_failure is not None:
        found = hint_for(str(at_failure.value))
        if found is not None:
            return found
    head = next((t for t in tokens if t.line == line), None)
    return (hint_for(str(head.value)) or "") if head is not None else ""


def parse_to_tree(
    text: str, source_name: str, line_offset: int = 0, start: str = "start"
) -> Tree[Token]:
    """Parse DSL ``text`` to a raw Lark tree, raising a span-located diagnostic
    on a syntax error. The grammar-acceptance entry point.

    The diagnostic is written in the designer's own words throughout: the
    lexeme they typed, the grammar's expectations as words from `docs/`, and
    the block they left open. Lark's own sentence is not carried, here or as a
    note — it addresses the engine maintainer, who has the chained exception
    and the grammar, and putting maintainer currency in a game author's channel
    is what `docs/glossary/author.md` forbids.

    A refused text is parsed once more under the grammar composed with the
    Diagnostic Grammar (``DIAGNOSTIC_GRAMMAR``, the reject-with-replacement
    twins). A twin that derives it hands the
    builder its ``*_reject`` node, and the builder's refusal — the fix in the
    designer's words — is what the designer meets. A text no twin derives
    meets a syntax error: the main parser's, or, where the composed parser
    read past a twin's slip before failing, that later failure, since it is
    a second mistake the slip was hiding; either is rendered in the main
    grammar's words, so nothing it lists is a retired spelling, and the
    slip's own teaching follows once the later mistake is fixed.
    """
    try:
        tree = _parser().parse(text, start=start)
    except UnexpectedInput as exc:
        try:
            composed = _diagnostic_parser().parse(text, start=start)
        except UnexpectedInput as later:
            told, refusing = (
                (later, _diagnostic_parser())
                if _offset_of(later, text) > _offset_of(exc, text)
                else (exc, _parser())
            )
            error = _syntax_error(told, text, source_name, line_offset, start, refusing)
            raise DiagnosticError(Told(error, author_of(start))) from exc
        # Every twin's builder method raises, and `compare` raises on the
        # operators `COMP_OP` gains (tools.dead_surface.refusing_methods and
        # the operator goldens, pinned by tests/test_diagnostic_grammar.py); a
        # composed tree the builder accepts is a defect there, and the main
        # error still stands.
        _transform(_Builder(source_name, line_offset, text, author=author_of(start)), composed)
        error = _syntax_error(exc, text, source_name, line_offset, start, _parser())
        raise DiagnosticError(Told(error, author_of(start))) from exc
    assert isinstance(tree, Tree)
    return tree


def author_of(start: str) -> Author:
    """Whose file a text parsed from `start` is: a library's under the
    `library` start symbol, a game's under any other."""
    return Author.LIBRARY if start == "library" else Author.GAME


def _syntax_error(
    exc: UnexpectedInput, text: str, source_name: str, line_offset: int, start: str, parser: Lark
) -> Diagnostic:
    """The designer's syntax error for ``exc``.

    The expectations are rendered through the MAIN grammar's terminal table
    whichever parser raised ``exc``: a terminal only the diagnostic grammar
    knows has no designer's word there and so is never listed.

    A misspelled keyword (``_misspelled_keyword``) is refused at the word the
    designer wrote, with the keywords it nearly spells as its Near Misses and
    nothing else: each one is shown to carry the parse past this refusal, so
    the parser's expectation, the file's structure and a clause's reminder
    all describe a failure the offer already answers.

    A word spelling exactly a clause keyword of the construct held open
    (``_clause_sentence``) is that keyword, so the clause sequence is told
    before any near miss is sought, and in place of the expectation and the
    clause reminder: both name what continues the operand already finished."""
    # End of input is not a position: lark reports line and column as -1
    # there, so the end of the text is the honest span.
    reported: int | None = getattr(exc, "pos_in_stream", None)
    at_end = reported is None or reported < 0
    pos: int = len(text) if at_end else int(reported or 0)
    told = None if at_end else _clause_sentence(exc, text, pos, parser)
    if told is not None:
        raw = int(getattr(exc, "line", 1))
        at = Span(source_name, pos, pos, raw + line_offset, int(getattr(exc, "column", 1)))
        lexeme = _offending_lexeme(text, pos)
        opened = _structure(text, pos, line_offset).clause
        if told.repeated:
            return Diagnostic(
                Severity.ERROR,
                f"syntax error: unexpected {lexeme}{opened}; {told.sequence}, and `{told.repeated}` is written once",
                at,
                code=Code.WRITTEN_TWICE,
            )
        return Diagnostic(
            Severity.ERROR,
            f"syntax error: unexpected {lexeme}{opened}; {told.sequence}, {told.tail}",
            at,
            code=Code.CLAUSE_OUT_OF_PLACE,
        )
    slip = _misspelled_keyword(exc, text, pos, start)
    if slip is not None:
        word, offered = slip
        begin = int(word.start_pos or 0)
        at = Span(
            source_name,
            begin,
            int(word.end_pos or begin),
            int(word.line or 1) + line_offset,
            int(word.column or 1),
        )
        message = f"syntax error: unexpected `{word.value}`"
        return Diagnostic(Severity.ERROR, message, at, near_misses=offered, code=Code.MISSPELLED_KEYWORD)
    raw_line: int = _line_of(text, pos) if at_end else int(getattr(exc, "line", 1))
    column: int = (
        pos - text.rfind("\n", 0, pos) if at_end else int(getattr(exc, "column", 1))
    )
    span = Span(source_name, pos, pos, raw_line + line_offset, column)
    lexeme = _offending_lexeme(text, pos)
    structure = _structure(text, pos, line_offset)
    structural, names_a_site = structure.clause, structure.names_a_site
    # A clause naming the block to close IS the instruction; the parser's
    # own expectation, computed under a bracket context the missing `}`
    # already broke, would invite exactly the wrong edit beside it.
    expected = "" if names_a_site else _expected_clause(exc, lexeme.strip("`"))
    # The reserved-name hint answers the failure position itself, so it
    # outranks a clause keyword's reminder of where its clause belongs.
    hint = _reserved_result_name_hint(exc, lexeme) or _parse_hint(text, pos, raw_line, start)
    message = f"syntax error: unexpected {lexeme}{structural}{expected}{hint}"
    return Diagnostic(Severity.ERROR, message, span, code=Code.SYNTAX_ERROR)


def _transform(builder: _Builder, tree: Tree[Token]) -> object:
    """Run ``builder`` over ``tree``, unwrapping Lark's ``VisitError`` so a
    builder-raised diagnostic (e.g. a duplicate `state { }` block, or the
    `==`-rejection) surfaces as itself rather than as an opaque wrapper."""
    try:
        return builder.transform(tree)
    except VisitError as exc:
        if isinstance(exc.orig_exc, DiagnosticError):
            raise exc.orig_exc from None
        raise


def parse_library(text: str, source_name: str) -> n.Library:
    """Parse a library file (`library <name> { ... }`, no enclosing game) — a
    family library or the standard library — into a Library node, spans mapped to ``source_name`` — so a diagnostic raised
    inside library text names the library file, not the game that used it."""
    tree = parse_to_tree(text, source_name, start="library")
    result = _transform(_Builder(source_name, 0, author=Author.LIBRARY), tree)
    assert isinstance(result, n.Library)
    return result


@cache
def _parse_text_cached(text: str, source_name: str, line_offset: int) -> n.Game:
    """The memoized body of :func:`parse_text`. Takes ``line_offset``
    positionally and without a default so one call site cannot miss another's
    entry over an argument spelling (``lru_cache`` keys on the call shape).

    Unbounded deliberately: a corpus game is re-parsed dozens of times across
    a suite run, interleaved with far more one-shot snippets from the
    rejection and typecheck-error tests, so any small bound would let that
    churn evict exactly the entries worth keeping. That trade suits every
    caller this has today — suite, CLI, harnesses — because all are
    short-lived. It would NOT suit a long-lived one: a caller that re-parses
    edited text (an editor session, a watch mode) mints a fresh entry per
    edit and never reuses it, so it must bound or clear this cache."""
    tree = parse_to_tree(text, source_name, line_offset)
    result = _transform(_Builder(source_name, line_offset, text, author=Author.GAME), tree)
    assert isinstance(result, n.Game)
    return result


def parse_text(text: str, source_name: str, line_offset: int = 0) -> n.Game:
    """Parse DSL ``text`` into a :class:`~cardlang.ast.nodes.Game` AST."""
    return _parse_text_cached(text, source_name, line_offset)


def parse_block(block: FencedBlock) -> n.Game:
    """Parse a :class:`FencedBlock`, mapping spans back to its file."""
    return parse_text(block.text, block.source_name, line_offset=block.start_line - 1)
