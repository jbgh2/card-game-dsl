"""Runtime game state and the evaluation/execution context.

`RuntimeState` is the live, mutable [[world]]: zones holding cards and a stack
of scope frames holding [[state-variable]]s. `Ctx` is the (immutable) context
threaded through expression evaluation and statement execution — the acting
player, the local bindings (lambda/comprehension/for-each [[binder]]s), and the
bound `outcome` / `action` / mechanic state.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Mapping
import dataclasses
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, assert_never

from cardlang.ast import nodes as n
from cardlang.domains import (
    ZONE_INDEX_ROLES,
    DomainSources,
    role_of,
    role_static_members,
)
from cardlang.runtime.errors import Located, OwnerGuardError, ShadowGuardError
from cardlang.runtime.values import Card, Combination, Player, Seating, TeamOf

if TYPE_CHECKING:  # pragma: no cover - typing only
    from cardlang.builtins.signatures import Sig
    from cardlang.runtime.observe import ObservationEvent, ObservationLogs
    from cardlang.runtime.primitives import Declared
    from cardlang.runtime.trick_order import TrickOrderTable
    from cardlang.stdlib.boards import BoardEntry


class IllegalMove(Located, Exception):
    """Raised by the `error(...)` fallback — the attempted move is refused.

    Outside the `GameDescriptionError` tree, and `runtime/errors.py` holds the
    argument for both that and what the same refusal means once it escapes a
    playout with no player to tell.
    """


class _ProduceSignal(Exception):
    """Carries a `produce`d outcome (tag + payloads) up to the define runner or
    the enclosing outcome-declaring phase."""

    def __init__(self, tag: str, payloads: list[Any]) -> None:
        super().__init__(f"produced {tag}")
        self.tag = tag
        self.payloads = payloads


class _ContinueTo(Exception):
    """`continue to <phase>` — unwinds to the enclosing phase body, which resumes
    the phase sequence at the named sibling."""

    def __init__(self, target: str) -> None:
        super().__init__(f"continue to {target}")
        self.target = target


class _SkipHand(Exception):
    """`skip to next hand` — unwinds to the enclosing `repeat until`
    [[hand-loop]], which proceeds to its next iteration (after_each still
    runs)."""


class ChooserAbort(Exception):
    """Raised by a [[chooser]] to suspend a playout at a decision point.

    The steppable-adapter seam (e.g. the OpenSpiel adapter): a chooser may abort
    the run instead of returning a choice, carrying the deciding ``player`` and
    the ``legal`` candidates. ``play_game`` attaches the live :class:`RuntimeState`
    as ``rs`` before re-raising, so the caller can inspect the paused world.
    """

    def __init__(self, player: Player, legal: object) -> None:
        super().__init__("chooser aborted the playout (steppable adapter)")
        self.player = player
        self.legal = legal
        self.rs: RuntimeState | None = None


class LengthStop(Exception):
    """Raised by `chooser.decide` when a pick would carry the run past the
    game's `max_length`: the game ends there, a [[length-stop]].

    A signal, not a refusal: reaching the bound is an end the game meets, so
    the class sits outside `runtime/errors.py`'s defect tree, and only
    `driver.play_game` catches it, to read the result at the stopped pick.
    """

    def __init__(self, made: int) -> None:
        super().__init__(f"the game reached its max_length at {made} decisions")
        self.made = made


# The signals that halt a run at a decision with every phase frame standing:
# a Chooser suspending the run, and the run reaching its bound. Every site
# that would otherwise run code on the way out of a frame (an `after_each`, a
# frame pop, a `turns` flag reset) holds it back for both, so the world the
# caller is handed is the one standing at the decision.
HALTS: tuple[type[Exception], ...] = (ChooserAbort, LengthStop)


@dataclass(frozen=True, slots=True)
class Arrival:
    """One entry of a zone's [[arrival-record]]: the attributed [[actor]], the
    card VALUE, and the source [[zone-address]] (`None` for out-of-game
    seeding). Under Delegated Play the attributed seat is the SOURCE's owner,
    never the [[decider]] — every observer derives a play's seat from the
    movement's source label, and the `chose` event is the decider's alone,
    so a decider stored here would be provenance no observer's stream
    entails (issue #256's no-leak criterion). Outside a round the actor is
    the chooser's seat for a chosen selection, else
    whatever seat the movement ran under (`ctx.current_player`) — `None`
    when none is bound, which is every engine deal and every corpus gather
    today (they run in phase bodies); a gather or dealt movement inside an
    `as` block or a move effect records that bound seat. Values only,
    deliberately: two duplicate-pack copies produce EQUAL entries, so the
    record cannot express a distinction no observer could draw (issue
    #256's no-leak invariance, by construction)."""

    actor: Player | None
    card: Card
    src: tuple[str, Player | str | None] | None


class Zone:
    """An ordered, mutable collection of cards, carrying its Arrival Record.

    The record retains, per card now in the zone, who moved it in and from
    where — the fact the kernel performs every movement with and used to
    discard (issue #256; decisions.md "Knowledge, visibility, and the
    projection model", the arrival-record paragraph). Maintenance is total
    over this class's own mutators: arrivals enter with `add_all` (called
    during play by `execute.deposit` alone, which tells each seat),
    leave with `remove`/`take_all`/`take_top` (oldest equal-valued entry
    first — value-matching IS the observational equivalence of duplicate
    copies), so multiset(record cards) == multiset(cards) at every statement
    boundary (the walker in tests/test_arrival_record.py is the executable
    census). Direct `cards` surgery bypasses the record and is sanctioned
    only where it preserves the multiset (shuffle's in-place permutation;
    the proof harness's mutate-and-restore probes)."""

    def __init__(self, cards: Iterable[Card] = ()) -> None:
        self.cards: list[Card] = list(cards)
        self.arrivals: list[Arrival] = [
            Arrival(None, c, None) for c in self.cards
        ]

    def add_all(
        self,
        cards: Iterable[Card],
        actor: Player | None = None,
        src: tuple[str, Player | str | None] | None = None,
    ) -> None:
        for card in cards:
            self.cards.append(card)
            self.arrivals.append(Arrival(actor, card, src))

    def _drop_arrival(self, card: Card) -> None:
        # The oldest equal-valued entry leaves with its card. A card with no
        # matching entry is left to the walker (tests/test_arrival_record.py),
        # which reports the divergence at the next decision boundary — closer
        # to the missed maintenance site than a raise here could name.
        for i, a in enumerate(self.arrivals):
            if a.card == card:
                del self.arrivals[i]
                return

    def remove(self, card: Card) -> None:
        self.cards.remove(card)
        self._drop_arrival(card)

    def take_all(self) -> list[Card]:
        taken = self.cards
        self.cards = []
        self.arrivals = []
        return taken

    def take_top(self, count: int) -> list[Card]:
        """The top `count` cards, off the front — the dealt-N departure,
        routed through the class so the record stays maintained (the
        `del cards[:count]` surgery this replaces bypassed it)."""
        taken = self.cards[:count]
        del self.cards[:count]
        for card in taken:
            self._drop_arrival(card)
        return taken

    @property
    def empty(self) -> bool:
        return not self.cards

    def __len__(self) -> int:
        return len(self.cards)


def elements(value: Any) -> Any:
    """The Zone -> ordered-elements coercion shared by every raw-Python site
    that accepts either a Zone or an already-evaluated collection — the two
    runtime shapes of a collection-typed expression.  The evaluator applies
    it at its own consuming sites (card-query and comprehension sources, the
    right-hand side of `in`, rule fallbacks, `turns` participants), and
    `reads.coerce_args` applies it to every argument at its entry, so bare-Python
    adapters never see a Zone handle.  A Zone yields its `.cards` list
    (already a materialized, multi-pass `list`); anything else passes
    through unchanged, since a `[...]` literal, a nested query or
    comprehension result, and every other collection-typed expression
    already evaluate to a concrete `list`.  Callers that need a fresh,
    independent list (card-query, comprehension) wrap the result in
    `list(...)` themselves; single-pass consumers use it as-is. A climbing
    play (`values.Combination`) yields its cards likewise."""
    return value.cards if isinstance(value, (Zone, Combination)) else value


class ZoneStore:
    """All [[zone]] instances. Singleton zones map to one Zone; an indexed
    family maps to one Zone per index value — per player for `hand[player]`,
    per team for `captured[team]`."""

    def __init__(
        self,
        decls: Iterable[n.ZoneDecl],
        players: tuple[Player, ...],
        teams: tuple[int, ...] = (),
        positions: Mapping[str, tuple[int, ...] | tuple[str, ...]] | None = None,
    ) -> None:
        self.singles: dict[str, Zone] = {}
        self.families: dict[str, dict[int | str, Zone]] = {}
        # The declared library type and index kind per zone, so the observation
        # emitter and info-state builder can look up any zone's projection.
        self.zone_type: dict[str, str] = {}
        self.zone_index: dict[str, str | None] = {}
        positions = positions or {}
        for decl in decls:
            self.zone_type[decl.name] = decl.type_ref.name
            self.zone_index[decl.name] = decl.index
            if decl.index is None:
                self.singles[decl.name] = Zone()
            else:
                # The family's key set is the index domain's member set, read
                # from the domain table (or the game's declared position
                # domains — decisions.md "Position domains and positional
                # zones"). A `teams if index == "team" else players` rule
                # would silently key ANY other role by players. The gate
                # below is what makes the Shadow Guard REAL: an unknown role
                # raises inside `role_static_members`, but a known
                # non-indexable row (suit/rank) would quietly enumerate the
                # deliberately-empty () sources and build a zero-instance
                # family — every later access would then be refused for a
                # missing key, far from the declaration that caused it.
                # `resolve._resolve_zone` is the Owner Guard for these
                # declarations; reaching this raise means a construction path
                # bypassed it. Typed as a Shadow Guard rather than asserted so
                # the suite-wide Pin can see it — an assert is invisible to
                # both that Pin and the site census, which would leave a
                # self-described Shadow Guard that no check could observe.
                if (
                    role_of(decl.index) not in ZONE_INDEX_ROLES
                    and decl.index not in positions
                ):
                    raise ShadowGuardError(
                        "resolve._resolve_zone",
                        f"zone family '{decl.name}' is indexed by "
                        f"'{decl.index}', which is not a zone-index role or a "
                        f"declared position domain",
                    )
                keys = role_static_members(
                    decl.index,
                    DomainSources(
                        suits=(),
                        ranks=(),
                        players=players,
                        teams=teams,
                        positions=positions,
                    ),
                )
                self.families[decl.name] = {k: Zone() for k in keys}
        # The reverse index `locate` answers from. Built once: the store's
        # zone set is fixed at construction (families key by their index
        # domain's static members), so id-keying cannot go stale. Movements
        # locate their source unconditionally for the Arrival Record, which
        # is why this is a map rather than the linear scan it replaced.
        self._addr: dict[int, tuple[str, Player | str | None]] = {
            id(z): (name, None) for name, z in self.singles.items()
        }
        self._addr.update(
            {
                id(z): (name, key)
                for name, family in self.families.items()
                for key, z in family.items()
            }
        )

    def is_family(self, name: str) -> bool:
        return name in self.families

    def single(self, name: str) -> Zone:
        if name not in self.singles:
            raise OwnerGuardError(
                f"no single zone '{name}' in this game — this asks for a zone "
                f"the game never declared"
            )
        return self.singles[name]

    def instance(
        self, name: str, key: int | str | None, *, optional_key: str | None = None
    ) -> Zone:
        # Both lookups fail in the runtime's typed channel, never as a bare
        # KeyError — the name and the key are equally capable of missing, so
        # neither is left to the raw dict.
        #
        # Names arriving here are engine-core's: read off the resolved AST,
        # or the language-wide magic `hand` that `mechanics.py`/`rules.py`
        # spell literally (resolve's Card-parameter hand-family rule is the
        # Owner Guard, not an AST provenance). Game-local primitives do not reach
        # here at all — cardlang/runtime/reads.py is their sanctioned path,
        # holding both lookups to this same channel against its
        # declared-reads registry.
        #
        # KEYS, by contrast, are author-reachable: a zone-family subscript's
        # index is checked with `types.coercible`, which admits a bare
        # Integer literal, so `hand[9]` in a 4-player game type-checks and
        # arrives here (a boundary tests/test_zone_family_typing.py's ledger
        # states in its `domain:`). That boundary is what makes this an
        # Owner Guard rather than a Shadow Guard, and why the key branch owes
        # a typed error. A board-minted family keys by a cell name (str), and
        # an optional key (a `cell?` or `Player?`) may be none, since
        # `types.coercible` admits an optional where its base is wanted and
        # flow narrowing is issue #990. `optional_key` is the key's spelling
        # when the key is that optional itself, so the refusal can name it.
        if name not in self.families:
            raise OwnerGuardError(
                f"no zone family '{name}' in this game — this asks for a "
                f"family the game never declared"
            )
        family = self.families[name]
        if key is None:
            if optional_key is not None:
                raise OwnerGuardError(
                    f"zone family '{name}' is {self._indexed(name)}, and its key "
                    f"`{optional_key}` is none here -- test `{optional_key} is not "
                    f"none` before naming `{name}[{optional_key}]`"
                )
            raise OwnerGuardError(
                f"zone family '{name}' is {self._indexed(name)}, and its key is "
                f"none here: an optional value is none -- test it with `is not "
                f"none` where it is read, before it names `{name}[...]` or is "
                f"passed to a function that does"
            )
        if isinstance(key, bool) or key not in family:
            raise OwnerGuardError(
                f"zone family '{name}' is {self._indexed(name)} and has no instance "
                f"keyed {key!r} — its instances are keyed "
                f"{sorted(family)}"
            )
        return family[key]

    def _indexed(self, name: str) -> str:
        role = self.zone_index.get(name)
        return f"indexed by '{role}'" if role else "indexed"

    def locate(self, zone: Zone) -> tuple[str, Player | str | None]:
        """The (name, instance-key) of a zone object — the reverse lookup the
        observation emitter and the Arrival Record need when a movement holds
        only the Zone value. O(1) via the construction-time reverse index."""
        addr = self._addr.get(id(zone))
        if addr is None:
            raise KeyError("zone object is not in this store")
        return addr


class RuntimeState:
    """The live [[world]]: zones plus a stack of variable scope frames."""

    def __init__(self, seating: Seating, zones: ZoneStore, rng: random.Random) -> None:
        # Annotated explicitly: `state` and `domains` are now a module cycle
        # (domains TYPE_CHECKING-imports RuntimeState; ZoneStore reads the
        # domain table), and mypy's within-SCC inference needs the type stated
        # rather than inferred from the parameter.
        self.seating: Seating = seating
        self.zones = zones
        self.rng = rng
        self.frames: list[dict[str, Any]] = []
        # The table's Observation Logs, made by `play_game` when the run is
        # observed; None for a run no seat's log is kept of.
        self.observations: ObservationLogs | None = None
        self.indexed: set[str] = set()  # variable names that are per-player
        self.mech_state: list[dict[str, Any]] = []  # active mechanic state (`state.`)
        # The most recently completed round's terminal state, so the surrounding
        # body can read `state.x` after a `round` returns (round-state exposure;
        # see runtime.mechanics.run_trick / the `state` pronoun in evaluate).
        # `None` means no round has completed yet — reading `state` then is an
        # error, not a silent empty frame.
        self.last_round_state: dict[str, Any] | None = None
        # The frame depth of the phase whose round left `last_round_state`:
        # when that phase ends, so does the window (`end_round_window`).
        self.last_round_depth: int = 0
        # True while a Hosted Poll's body runs (`mechanics._run_hosted_poll`):
        # the climbing round's frame is live and unpublished, and the Shadow
        # Guards in cardlang/stdlib/hosted_poll.py's docstring refuse what the
        # body may not execute.
        self.hosting: bool = False
        # Mode transition targets reached since the phase declaring each was
        # entered (`driver.run_phase` discards a phase's own on entry).
        self.fired_transitions: set[str] = set()
        self.rule_index: dict[str, n.RuleDef] = {}  # rule name -> definition
        self.move_type_index: dict[str, n.MoveTypeDef] = {}  # name -> definition
        self.function_index: dict[str, n.FunctionDef] = {}  # function name -> definition
        # Outcome a phase produced as it ran, keyed by phase name; consumed (and
        # cleared) by a later-sibling `produces:` block.
        self.phase_outcomes: dict[str, tuple[str, list[Any]]] = {}
        self.deck_zone: str = ""  # the Deck-typed zone (initialized full at start)
        self.deck_name: str = ""  # the `cards:` deck, which a catalogue's universe ranges over
        # The game's Combination Catalogues by name, and its Rank Sequence
        # (empty for a game declaring none); read by a Declared Engine.
        self.catalogues: dict[str, n.CombinationCatalogue] = {}
        self.rank_sequence: tuple[str, ...] = ()
        # Each Declared Engine's cached follows answers, by follows function,
        # for the whole game: an answer's key holds everything it reads
        # (`runtime.declared`), so it outlives the round that asked it.
        self.follows_answers: dict[str, dict[tuple[object, ...], bool]] = {}
        self.score_var: str | None = None  # the winner's score var (None for loser games)
        self.teams: tuple[int, ...] = ()  # team ids (empty for teamless games)
        self.team_of: TeamOf = TeamOf({})  # player -> their team id
        self.rank_index: dict[str, int] = {}  # rank -> strength (higher = stronger)
        # suit -> strength under the game's `suit ranking:` (weakest listed 0);
        # empty for a game declaring none.
        self.suit_values: dict[str, int] = {}
        # The game's answers to the Kernel Definition Contract rows, one
        # callable per answered row plus the Trick Order's defaults
        # (`runtime/driver.py`, `declared_kernel_answers`); empty for a game
        # answering none.
        self.kernel_answers: dict[str, Callable[[Card, Ctx], Any]] = {}
        # The game's [[trick-order]], read once off `kernel_answers`
        # (`runtime/driver.py`); None for a game answering no `is_trump`,
        # where resolve's presence partition admits no reader of one.
        self.trick_order: TrickOrderTable | None = None
        # The game's declared [[primitive]]s, materialized once from its
        # `primitives { }` clause (`runtime/driver.py`); None for a game
        # declaring no block, which is a game that borrows no Python at a
        # call position.
        # `None` and an EMPTY dict are different states: an empty block
        # declares that the game borrows no Python, so every Primitive call in
        # it is refused.
        self.declared_primitives: dict[str, Declared] | None = None
        # The declared signatures those entries carry, materialized by the
        # type pass (`typecheck.declared_primitive_sigs`). `coerce_args` is
        # signature-driven, and for a declared Primitive the signature is the
        # DECLARATION's — so the freeze a game file describes is the freeze the
        # implementation gets.
        self.declared_sigs: dict[str, Sig] = {}
        self.suits: tuple[str, ...] = ()  # the deck's actual card suits (move-param domains)
        self.ranks: tuple[str, ...] = ()  # rank iteration order: ranking: if declared, else deck order
        # Declared position domains, name -> ordered members (decisions.md
        # "Position domains and positional zones"); set by the driver from
        # `game.positions`, read by `zone_observer_key` (unowned families)
        # and `mechanics.param_domain` (position move parameters).
        self.position_domains: dict[str, tuple[int, ...] | tuple[str, ...]] = {}
        # The board-direction domain the `board:` clause mints, name -> ordered
        # members (decisions.md "Boards and cells", rung-2 movement); set by the
        # driver from `board_domains.directions_of`. A SEPARATE map from
        # `position_domains` (the `dir` domain is not a position), read by
        # `mechanics.param_domain` for a `dir` move parameter and by
        # `evaluate._domain_query` for a bare `dir` quantifier.
        self.direction_domains: dict[str, tuple[str, ...]] = {}
        # The instantiated `board:` entry (cells + lines), or None for a
        # boardless game; the driver builds it from `game.board`. The cell/line
        # query verbs read it (decisions.md "Boards and cells").
        self.board: BoardEntry | None = None
        self.max_length: int = 0  # the game's declared bound: a game ends at it
        self.decisions_made: int = 0  # every pick made, counted by `chooser.decide`
        # The public state as the previous decision node showed it, slot by
        # slot (`observe.shown_slots`), or None before the first: the State
        # Delta `observe.state_delta` delivers at each node is the diff against
        # it, and that function is its one writer.
        self.shown_slots: dict[tuple[str, str | None], str] | None = None
        # Content flavor ("card"/"piece") and the axis->Card-attribute map for a
        # piece set (identity for a card deck): the driver sets both from the
        # game's component set; `_card_pred`/`_select_joint` bind the flavor noun,
        # `_member_eval` translates `piece.side` -> `Card.suit` (values.py).
        self.content_flavor: str = "card"
        self.axis_attr: dict[str, str] = {"suit": "suit", "rank": "rank"}

    # --- scope frames ---

    def end_round_window(self) -> None:
        """A finished round's frame is read only until a decision other than a
        round's is asked, or the phase that ran the round ends; a read after
        that is `evaluate._pronoun`'s no-frame refusal, never the old frame.
        A live round's frame (`mech_state`) is untouched, so a decision inside
        a round reads its own trick."""
        if not self.mech_state:
            self.last_round_state = None

    def push_frame(self) -> None:
        self.frames.append({})

    def pop_frame(self) -> None:
        self.frames.pop()

    def declare(self, name: str, indexed: bool, value: Any) -> None:
        if indexed:
            self.indexed.add(name)
        self.frames[-1][name] = value

    def _frame_of(self, name: str) -> dict[str, Any]:
        # Indexed: mypy >= 2.4 infers a `reversed()` element of this list as Any,
        # and mypy >= 2.5 narrows a declared loop variable to it.
        for depth in range(len(self.frames) - 1, -1, -1):
            frame = self.frames[depth]
            if name in frame:
                return frame
        raise KeyError(f"variable '{name}' not in scope")

    def get(self, name: str) -> Any:
        return self._frame_of(name)[name]

    def set(self, name: str, value: Any) -> None:
        self._frame_of(name)[name] = value


# Where a `DecisionlessSpin` stands between two of its loop's heads: the pick
# count at the last head, and how many bodies have completed since a pick was
# last made. The first head has no completed body behind it.
SpinMark = tuple[int, int]
SPIN_START: SpinMark = (-1, 0)
_SPIN_REMEDY = "non-termination, or raise max_length if this game genuinely runs this long"

# The loops whose `until` can fail to hold, each keeping a `DecisionlessSpin`:
# a closed set, so a loop that keeps one names its member here, and
# `tests/test_length_stop.py` holds every member to a row of its grid.
SpinSite = Literal["phase repeat until", "statement repeat until", "turns", "climbing ring"]


def _spin_words(site: SpinSite) -> tuple[str, str]:
    """The loop a site's refusal names, and the remedy it offers."""
    match site:
        case "phase repeat until":
            return "a phase's `repeat until` loop", _SPIN_REMEDY
        case "statement repeat until":
            return "a `repeat until` loop", _SPIN_REMEDY
        case "turns":
            return "a `turns` ring", _SPIN_REMEDY
        case "climbing ring":
            return (
                "a climbing round's ring",
                "make the `until` predicate reachable, or drop players who can "
                "never play from the `over` clause",
            )
        case _ as unreachable:
            assert_never(unreachable)


class DecisionlessSpin:
    """The iteration guards' count: how many bodies a loop has completed with
    no pick made in them, taken at the loop's head once its `until` has been
    read false, and started again whenever a body makes a pick.

    A loop that makes picks cannot be refused for running long -- its picks
    reach `max_length`, and the game ends there (`chooser.decide`, a
    [[length-stop]]). What only a guard on the loop sees is a loop that makes
    none: at a head whose `until` does not hold, more than `max_length`
    completed bodies with no pick in them is its author's defect. Every loop
    whose `until` can fail to hold keeps one and names itself by its member
    of `SpinSite`. `mark` is the count as two integers, for a loop whose
    working memory is a round-state frame, which holds no live object."""

    def __init__(self, rs: RuntimeState, site: SpinSite, mark: SpinMark = SPIN_START) -> None:
        self.rs = rs
        self.site: SpinSite = site
        self.made, self.count = mark

    @property
    def mark(self) -> SpinMark:
        return (self.made, self.count)

    def boundary(self) -> bool:
        """One head of the loop, its `until` read false; True once more than
        `max_length` bodies have completed since a pick was made."""
        if self.rs.decisions_made != self.made:
            self.made = self.rs.decisions_made
            self.count = 0
        else:
            self.count += 1
        return bool(self.count > self.rs.max_length)

    def refusal(self, loop: str | None = None) -> str:
        """The refusal's sentence, which the guard raises as an
        `OwnerGuardError`: the loop is its author's to fix. `loop` names the
        loop more closely than its site's word does, where a site can."""
        words, remedy = _spin_words(self.site)
        loop = words if loop is None else loop
        return (
            f"{loop} completed {self.count} times with no decision made and its "
            f"`until` still does not hold, more than the game's declared "
            f"max_length ({self.rs.max_length}) — {remedy}"
        )


@dataclass(frozen=True, slots=True)
class Move:
    """A play [[move]], as inspected by `action.card` / `action.actor`
    predicates."""

    card: Card
    actor: Player


# A chooser picks a subset from a candidate list (random playout: uniform). The
# candidates are usually cards, but the same interface resolves any value
# decision — an integer bid, a suit choice — so the element type is open.
Chooser = Callable[[Player, list[Any], int], list[Any]]


@dataclass(frozen=True, slots=True)
class Ctx:
    """The immutable evaluation/execution [[context]] threaded through the
    interpreter."""

    rs: RuntimeState
    chooser: Chooser
    tracer: Callable[[str, Any], None] | None = None
    locals: dict[str, Any] = field(default_factory=dict)
    current_player: Player | None = None
    current_phase: n.Phase | None = None
    # The phases enclosing the current one, outermost first, ending with it:
    # the chain a trick round's rules and modes are built down.
    phase_chain: tuple[n.Phase, ...] = ()
    winner: Player | None = None
    action: Move | None = None
    active_rules: tuple[n.RuleDef, ...] = ()
    # Delegated Play (decisions.md "Delegated play"): the acting seat's
    # effective trick source — (declared family name, the zone the seat
    # actually plays from) — bound by the trick form for the scope of one
    # seat's turn so rule bodies read the routed pool. The Decider itself
    # never rides the Ctx: its record is the decision node and its private
    # `chose` recall, and the Arrival Record stays the attributed seat's.
    round_source: "tuple[str, Zone] | None" = None

    def derive(self, **changes: Any) -> Ctx:
        """This context with `changes` applied, every other field carried.

        The one way a context is derived, so every derivation copies the same
        field list: `_CTX_FIELDS`, taken from `dataclasses.fields(Ctx)` once
        at import, never written by hand. It does what `dataclasses.replace`
        does for a class with no `__post_init__` and no `init=False` field,
        which `Ctx` is, without `replace`'s per-call introspection; the copy
        is on the interpreter's hot path (every query binder, every function
        call). A name that is not a field is refused by the slots."""
        new = _NEW(Ctx)
        for name in _CTX_FIELDS:
            _SET(new, name, getattr(self, name))
        for name, value in changes.items():
            _SET(new, name, value)
        return new

    def trace(self, event: str, data: Any) -> None:
        if self.tracer is not None:
            self.tracer(event, data)

    @property
    def observing(self) -> bool:
        """Whether this run keeps the seats' logs: the one predicate an
        emitter reads before it builds an event, so an unobserved playout
        builds none."""
        return self.rs.observations is not None

    def observe(self, player: Player, event: ObservationEvent) -> None:
        """Deliver an [[observation-event]] to `player`'s log, the one write a
        log takes. An unobserved run keeps no log and the event goes nowhere."""
        if self.rs.observations is not None:
            self.rs.observations.append(player, event)

    def with_local(self, name: str, value: Any) -> Ctx:
        return self.derive(locals={**self.locals, name: value})

    def acting_as(self, player: Player) -> Ctx:
        """Bind the acting player for a body. The player MUST be a real seat.
        `as <expr>` and `offer to <expr>` evaluate an arbitrary expression here,
        and a player expression is runtime data: an off-by-one at a ring's edge,
        or a non-player value the checker leaves deliberately loose (`TAny` —
        `as active_rules`, `as winner` before a round has produced one, `as 5`
        in a two-player game), would otherwise reach the chooser as a phantom
        decider and silently corrupt the decision node's information set. This is
        the acting-player analogue of the phantom-key write [[owner-guard]] in
        `RuntimeState.set`, and it is what keeps `as` from being *more* dangerous
        than the guarded loop it replaces (a `for each player p: if p is <who>`
        guard never matches a non-seat, so it drops the decision; `as` binds
        unconditionally, so the seat check moves here). The trusted callers
        (`for each`, the simultaneous pass, move effects) always pass a real
        seat, so this never fires for them."""
        if not self.rs.seating.is_seat(player):
            raise OwnerGuardError(
                f"cannot act as {player!r}: not a seat of this "
                f"{len(self.rs.seating.players)}-player game — the player "
                f"expression bound a non-player value"
            )
        return self.derive(current_player=player)

    def require_actor(self, what: str) -> Player:
        """The acting player at a decision point — never an implicit default. A
        choice with no acting player is a malformed game (who is choosing?), so
        fail loudly rather than silently attributing it to player 0. (Seat
        validity is enforced upstream, when the player is bound — `acting_as`.)"""
        if self.current_player is None:
            raise OwnerGuardError(
                f"{what} with no acting player; make it part of a per-player "
                f"context (`as <player>` for one decider, `for each player p` "
                f"for all) so the chooser knows who decides"
            )
        return self.current_player

    def in_phase(self, phase: n.Phase) -> Ctx:
        return self.derive(current_phase=phase, phase_chain=self.phase_chain + (phase,))

    def with_winner(self, player: Player) -> Ctx:
        return self.derive(winner=player)

    def with_action(self, action: Move) -> Ctx:
        return self.derive(action=action)

    def with_rules(self, rules: tuple[n.RuleDef, ...]) -> Ctx:
        return self.derive(active_rules=rules)


_CTX_FIELDS: tuple[str, ...] = tuple(f.name for f in dataclasses.fields(Ctx))
_NEW = object.__new__
_SET = object.__setattr__
