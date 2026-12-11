"""Native function and value-callback names, by the home that implements each.

The name resolver checks bare-name references (a [[round]]'s [[winner]] /
`early` function, a climbing round's `combinations` / `follows` query) and
`f(...)` calls against these sets, so the IR can mark them as
functions and unknown names are caught. There is no zone-method namespace here:
the expression layer has no method register (decisions.md "The expression
register"). Seeded for the formalized corpus; extended corpus-first.

`BUILTIN_*` names a generic function the language ships ([[builtins]]);
`PRIMITIVE_*` names sanctioned game-local Python ([[primitive]]; issue #200).
Nothing here is the **[[stdlib]]**, which is the layer written in the language
(`cardlang/stdlib/`).
"""

from __future__ import annotations

import typing
from collections.abc import Mapping
from types import MappingProxyType
from typing import Literal

from cardlang import kernel_contracts as K

# Value callbacks referenced by bare name (a `round`'s `winner` callback):
#
# - a *trick* winner function, under one of TWO contracts keyed by
#   `TRICK_ORDER_GATED_WINNERS` below and dispatched by the one
#   `runtime/primitives.py::value_function`:
#     * the uniform contract, (played, led_suit, trump, rank_index) -> Player,
#       which every winner that reads the ROUND's configuration answers (which
#       members READ `trump` is `TRUMP_READING_WINNERS` below, and which read
#       `rank_index` is typecheck's `RANKING_GATED_WINNERS`);
#     * the Trick Order contract, (played, ctx) -> Player, which the gated
#       winner answers because its led suit, its trumps and its strengths are
#       the GAME's Trick Order answers, materialized once at load, not the
#       round's arguments (`runtime/trick_order.py::TrickOrderWinner`).
#   Two contracts rather than a fifth argument on one: handing a live Ctx to
#   every game-local winner would widen what a Primitive may read, against the
#   narrowing contract (issue #200).
# A name has ONE home, and the home is its CLASSIFICATION — generic
# (Builtin) or game-local (Primitive) — never its syntactic position: the
# registry's own first line draws the Builtin/Primitive split by genericity,
# and the two standard trick comparisons are the language's, not any game's
# (Bridge, Hearts, Spades, Oh Hell, and the Getaway/Schnapsen forms all name
# them). They were filed under PRIMITIVE_TRICK_WINNERS from before the split
# was drawn; the `highest_trump_or_led_suit` CALL form (issue #256) is what
# forced the finer cut, because one name would otherwise have sat in both
# halves. Both sets validate the winner slot through their union below.
#
# Each home is a read-only table of its winners and what each is for, told
# to a designer whose `winner` names none of them; the name sets derive from
# the tables, so a winner has its purpose wherever it has a name.
BUILTIN_TRICK_WINNER_PURPOSES: Mapping[str, str] = MappingProxyType({
    "highest_of_led_suit": "the highest card of the suit led takes the trick; no trumps",
    "highest_trump_or_led_suit": (
        "the highest trump takes the trick, else the highest card of the suit "
        "led; write the trump suit on the round, `trump <suit>`"
    ),
    "highest_by_trick_order": (
        f"the game's own Trick Order decides; after the game's closing brace, "
        f"{K.ANSWER_IS_TRUMP}; and answer `follow_class` or `card_strength` the "
        f"same way where a card follows or ranks other than by its printed suit "
        f"and rank"
    ),
})
BUILTIN_TRICK_WINNERS: frozenset[str] = frozenset(BUILTIN_TRICK_WINNER_PURPOSES)
# EMPTY, and kept: no corpus game names a game-local trick winner. The table
# stays because the SPLIT is the classification rule above, not a count —
# the winner slot's namespace is a union of two homes, and collapsing it to
# one would say a winner can only ever be generic, which is the opposite of
# what the rule says. A game whose winner genuinely cannot be spelled by a
# declaration files here, with its purpose.
PRIMITIVE_TRICK_WINNER_PURPOSES: Mapping[str, str] = MappingProxyType({})
PRIMITIVE_TRICK_WINNERS: frozenset[str] = frozenset(PRIMITIVE_TRICK_WINNER_PURPOSES)
# The winner slot's namespace: what a `round … winner <name>` may name.
TRICK_WINNER_NAMES: frozenset[str] = BUILTIN_TRICK_WINNERS | PRIMITIVE_TRICK_WINNERS
TRICK_WINNER_PURPOSES: Mapping[str, str] = MappingProxyType({
    **BUILTIN_TRICK_WINNER_PURPOSES,
    **PRIMITIVE_TRICK_WINNER_PURPOSES,
})
# The winners whose BODY reads the `trump` argument of the winner contract
# above. The other half accepts the argument and ignores it (a no-trump
# winner), so a round's `trump` clause on one of those would be accepted
# and silently dropped: resolve refuses it against this set (the winner-slot
# arm of `_validate_refs`). Classification by body, not name:
# tests/test_trump_slot_class.py executes every registered winner on one
# pile with and without a trump and reconciles this set against the answer,
# so a winner filed on the wrong side fails there. A new winner not listed
# here is treated as trump-blind -- its trump clause is REFUSED, loudly,
# rather than admitted on trust.
# `highest_by_trick_order` is deliberately NOT a member: its trumps are the
# game's `is_trump` answer, not the round's `trump` argument,
# which it never receives (the other contract). A round `trump` clause beside
# it is refused by the presence partition (`_check_trick_order_partition`, R2),
# whose message names the functions -- so the two guards divide the case rather
# than co-reporting on it.
TRUMP_READING_WINNERS: frozenset[str] = frozenset({"highest_trump_or_led_suit"})

# The union is the bare-name function namespace (for NameRef classification)
# and the surface the signature tables must cover — every slot callback of
# EITHER home, which is why it carries neither home's prefix (it was
# `PRIMITIVE_VALUE_NAMES` while every member was a Primitive; a Builtin
# member under that prefix would mislabel by name — the CALL_FUNCS pattern,
# the neutral union of the two homes' call sets, is the precedent).
VALUE_NAMES: frozenset[str] = TRICK_WINNER_NAMES

# Early-termination predicates a `round`'s `early` clause may name. Distinct from
# the callbacks above — a different signature, (card, led_suit) -> Boolean —
# so they validate against their own set, not the winner/outcome namespaces.
# Slot-only, deliberately outside VALUE_NAMES: an early predicate is
# unreachable as a bare NameRef and rejected in a `winner` slot, even though
# the runtime dispatches both through `value_function`. Sharing the dispatcher
# is an implementation detail of the runtime, not a shared namespace.
# Each with what it is for, told as the winners' purposes are.
PRIMITIVE_EARLY_PREDICATE_PURPOSES: Mapping[str, str] = MappingProxyType({
    # Getaway's tochoo.
    "on_play_off_led_suit": "a card played off the suit led ends the trick at once",
})
PRIMITIVE_EARLY_PREDICATES: frozenset[str] = frozenset(PRIMITIVE_EARLY_PREDICATE_PURPOSES)

# Combination-engine queries the climbing form of `round` names. Two signatures,
# validated against separate sets so a follow query named as the lead query (or
# vice versa) is rejected at resolve time:
#
# - a *lead* query    (`combinations`): (hand, ctx) -> list[Play]
# - a *follows* query (`follows`)     : (hand, current, ctx) -> list[Play]
#
# A climbing game declares its plays in its own file (a Combination
# Catalogue and a follows function; decisions.md "Combination Catalogues");
# an engine here serves a game whose plays no catalogue declares yet
# (issue #989).
PRIMITIVE_CLIMB_ENGINES: dict[str, str] = {
    # Tichu: every combination + the special-card lead singles / same kind and
    # length and higher, any bomb, Dragon/Phoenix answers
    "tichu_lead_options": "tichu_follows",
}
"""Each climb engine as its lead query -> its follows query: the one table
both registries below derive from, so a follows query exists only beside the
lead it pairs with. Resolve refuses a round naming two engines' queries; the
runtime keys an engine by its lead query alone."""
PRIMITIVE_CLIMB_LEADS: frozenset[str] = frozenset(PRIMITIVE_CLIMB_ENGINES)
PRIMITIVE_CLIMB_FOLLOWS: frozenset[str] = frozenset(PRIMITIVE_CLIMB_ENGINES.values())

# Native functions invoked with arguments: `f(...)`, declared in two sets by
# the home that implements each (issue #200's ruling; the implementation split
# is `runtime/builtins.py` vs `runtime/primitives.py`). Stated as two sets
# rather than one union plus a hand-listed half, so the declaration side can
# SAY which home a name belongs to: the arm-home grid
# (tests/test_native_dispatch_split.py) reads its expected column from here
# rather than restating it, and a new call landing in neither set is a name
# resolve refuses rather than a name that quietly defaults to game-local.

# BUILTINS — generic: the meaning is the language's, not one game's.
BUILTIN_CALL_FUNCS: frozenset[str] = frozenset(
    {
        "lines",  # the board's length-k lines (cell-name tuples); reads the `board:`
        "neighbor",  # rung-2 movement: the cell one step along a dir in a player's frame
        "has_step",  # rung-2 movement: whether that step stays on the board (gates neighbor)
        "is_diagonal",  # rung-2 movement: whether a dir captures (changes file)
        "is_forward",  # rung-2 movement: whether a dir advances toward the far rank
        "home",  # rung-2 movement: a player's back-ranks setup region (Collection<Cell>)
        "far_row",  # rung-2 movement: the opponent's back row, the reach-to-win goal
        "neighbors",  # the cells a board's declared adjacency joins to a cell
        "near_edge",  # the board edge a seat starts from (Collection<Cell>)
        "far_edge",  # the board edge a seat joins its near edge to (Collection<Cell>)
        "connected",  # whether two cell sets join through a third along the declared adjacency
        "player_holding",
        "team_of",  # the team a player belongs to
        "suit_of",  # the suit of a card, or of a single-card zone (trump indicator)
        "suit_value",  # a suit's strength under the game's `suit ranking:` (weakest listed 0)
        "error",  # the if_impossible fallback that rejects the move
        "rank_value",  # a card's rank strength under the game's `ranking:` (higher = stronger)
        "top_of",  # the top card of an ordered zone/collection (the sequence end)
        "bottom_of",  # the bottom card of an ordered zone/collection (the sequence front)
        # The standard trump-game trick winner, callable over a fully public
        # pile's Arrival Record (issue #256) — the SAME Builtin winner the
        # trick form's `winner` clause names bare (BUILTIN_TRICK_WINNERS
        # above), in its second position: one name, one home, two syntactic
        # positions, each resolved against its own namespace.
        "highest_trump_or_led_suit",
        # The two Builtins over a game's Trick Order (decisions.md "Trick
        # Order"; issue #250): the winner (also in BUILTIN_TRICK_WINNERS above,
        # the same two-position shape as `highest_trump_or_led_suit`) and the
        # candidate test the winner uses, made callable so a follow filter can
        # ask it. Both are gated on the Trick Order's presence in BOTH
        # directions (`TRICK_ORDER_GATED_FUNCS`). The Trick Order's three
        # facts are not Builtins: they are Kernel Definition Contracts the game
        # answers (`cardlang.kernel_contracts`).
        "highest_by_trick_order",
        "follows_lead",
    }
)

# PRIMITIVES — game-local: sanctioned Python whose meaning belongs to one game.
# This set is the elimination metric's declaration side; it shrinks as
# `design-notes/primitive-inventory.md`'s constructs land in the language.
#
# Every member is reached by DECLARATION and by nothing else: a game names it
# in its `primitives { }` block and the dispatch derives from that
# (`runtime/primitives.py`, `Declared`). This set is therefore also what
# resolve refuses a blockless game by (`_validate_refs`, the declared-only
# arm): the name is a Primitive, so the corpus-wide namespace admits it, and a
# declaration is its only route to Python.
PRIMITIVE_CALL_FUNCS: frozenset[str] = frozenset(
    {
        "pot_share",  # Stud: the chips a player collects at showdown (side-pot layering)
        "holdem_pot_share",  # Hold'em: the chips a player collects at showdown (side-pot layering)
        "holdem_heads_up_pot_share",  # Heads-up Hold'em: the same query for the two-seat variant
        "pinochle_meld_value",  # Pinochle: a player's hand's meld points under the declared trump
        "pinochle_meld_size",  # Pinochle: how many cards a seat lays face up (showing bound)
        "pinochle_meld_slot",  # Pinochle: is a card the k-th laid face up (the showing's reveal predicate)?
        "tarot_excuse_player",  # French Tarot: who played the Excuse in the trick just completed
        "tarot_per_opp",  # French Tarot: the zero-sum per-opponent settlement amount
        "skat_next_bid",  # Skat: the next Reizen ladder value (0 = exhausted)
        "skat_bid_at",  # Skat: the Reizen ladder value at a rung (0 = no bid)
        "skat_matadors",  # Skat: the with/without matador count (hand + skat)
        "tichu_dragon_won",  # Tichu: did the Dragon capture the trick just completed?
        "tichu_wish_after_trick",  # Tichu: the Mahjong's wish in force once the trick is folded in (0 = none)
        "peg_pair_points",  # Cribbage: pairs points at the tail of the live pegging count
        "peg_run_points",  # Cribbage: run points at the tail of the live pegging count
        "peg_origin_of",  # Cribbage: which player played a live pegging-pile card
        "gin_deadwood",  # Gin: optimal-partition deadwood of a hand
        "gin_can_knock",  # Gin: some discard leaves a <= 10 arrangement
        "gin_knock_ok",  # Gin: knock legality after a specific discard
        "gin_valid_meld",  # Gin: joint meld validity (set / ace-low run)
        "gin_arrange_ok",  # Gin: valid meld AND the rest still arranges to <= 10
        "gin_can_declare",  # Gin: some declarable meld exists (knocker)
        "gin_can_declare_free",  # Gin: some valid meld exists (defender)
        "gin_lay_ok_a",  # Gin: card extends the knocker's meld A
        "gin_lay_ok_b",  # Gin: card extends the knocker's meld B
        "gin_lay_ok_c",  # Gin: card extends the knocker's meld C
        "five_hundred_next_bid",  # 500: cheapest bid ordinal in a strain beating the standing bid
        "five_hundred_bid_value",  # 500: a contract ordinal's score value (misère 250, open 500)
        "five_hundred_bid_level",  # 500: a suit/NT contract ordinal's trick target (6..10)
        "belote_royal_player",  # Belote: who played a trump K/Q in the trick just completed
        "belote_best_is",  # Belote: is the stated (class, rank, trump) the actor's best combination?
        "belote_decl_points",  # Belote: the best combination's points under trump
        "belote_decl_class",  # Belote: the best combination's class (carré > quinte > quarte > tierce)
        "belote_decl_height",  # Belote: the best combination's height (top card / carré rank)
        "belote_decl_trump",  # Belote: is the best combination a trump-suit sequence?
        "belote_decl_size",  # Belote: how many cards the declarations comprise (showing bound)
        "belote_decl_slot",  # Belote: is a card the k-th declared card (the showing's reveal predicate)?
        "canasta_can_take_pile",  # Canasta: a complete legal pile take exists
        "canasta_must_take_pile",  # Canasta: the no-stock forced take applies
        "canasta_can_start",  # Canasta: a new meld of the rank is completable from hand
        "canasta_stage_ok",  # Canasta: card joins the open attempt, close stays reachable
        "canasta_close_ok",  # Canasta: the open attempt closes legally as it stands
        "canasta_canasta_bonus",  # Canasta: 500 per natural / 300 per mixed canasta
        "salvo_combos",  # Salvo: an army's combo bonus at one location
        "scopa_sums_to",  # Scopa: joint sum-capture validity (two or more cards, exact sum)
    }
)


# The whole call namespace: what resolve accepts as a known `f(...)` name.
# DERIVED from the two homes, so a name can never be in the namespace without
# a home having claimed it. Each home states its own signatures — `CALL_SIGS`
# the Builtins', the implementation index's `sig` column the Primitives'.
CALL_FUNCS: frozenset[str] = BUILTIN_CALL_FUNCS | PRIMITIVE_CALL_FUNCS


# --- The Trick Order (decisions.md "Trick Order"; issue #250) ----------------
#
# A game's Trick Order is three per-card facts -- is the card a trump, what
# class does it follow as, how strong is it within its class -- which the game
# answers as Kernel Definition Contracts (`cardlang.kernel_contracts`), and two
# Builtins over them. These tables are the ONE source for which names the
# Trick Order gates and which names it excludes.

# The winner that reads the Trick Order, and the Builtins it gates. Both
# directions of the presence partition key on these: with a Trick Order,
# everything OUTSIDE them is refused; without one, everything INSIDE them is.
TRICK_ORDER_GATED_WINNERS: frozenset[str] = frozenset({"highest_by_trick_order"})
TRICK_ORDER_GATED_FUNCS: frozenset[str] = frozenset(
    {"highest_by_trick_order", "follows_lead"}
)
# The complements, BY SUBTRACTION: a winner or call added to the language later
# lands on the excluded side automatically rather than being silently admitted
# beside a block by an out-of-date hand-listing.
TRICK_ORDER_EXCLUDED_WINNERS: frozenset[str] = TRICK_WINNER_NAMES - TRICK_ORDER_GATED_WINNERS
TRICK_ORDER_EXCLUDED_FUNCS: frozenset[str] = (
    BUILTIN_TRICK_WINNERS & BUILTIN_CALL_FUNCS
) - TRICK_ORDER_GATED_FUNCS

# What a Kernel Definition Contract's answer may call among the Builtins. An
# answer is HERMETIC -- a pure function of the card and public state, asked
# from the legality filter, the winner slot, a hand-rolled body and the
# end-of-game census under different live frames -- so the callable surface is
# an ALLOW-LIST, and its complement is listed explicitly rather than derived, so a
# newly registered Builtin lands unclassified and the partition test names it
# (tests/test_trick_order.py::test_row_callable_partition_is_total) instead of
# being absorbed silently into either side. Only the Builtin half is
# partitioned here because a row calls no game-local Python at all: every
# `PRIMITIVE_CALL_FUNCS` member is uncallable because this allow-list admits
# none of it, and a [[primitive]] a game's own `primitives { }` block declares
# — which is in no registry here — is refused by name at
# `resolve._check_answer_call`. The reason is one for both halves: a row is
# HERMETIC, and a Primitive reads whatever its `reads` clause names.
TRICK_ORDER_ROW_CALLS: frozenset[str] = frozenset(
    {
        "rank_value",  # the declared `ranking:` order -- what strength defaults to
        "suit_of",  # the suit of its card argument
        "suit_value",  # the declared `suit ranking:` table
        "team_of",  # the seating's team map (public, fixed)
        "top_of",  # a position read of the collection its argument names
        "bottom_of",
    }
)
TRICK_ORDER_ROW_UNCALLABLE: frozenset[str] = frozenset(
    {
        "player_holding",  # walks every hand -- a concealed read the argument does not name
        "error",  # not a value: a row is a fact, and may not refuse a move
        "lines",  # the board verbs: a Trick Order orders a deck, not a board
        "neighbor",
        "has_step",
        "is_diagonal",
        "is_forward",
        "home",
        "far_row",
        "neighbors",
        "near_edge",
        "far_edge",
        "connected",
        "highest_trump_or_led_suit",  # the standard winner, excluded beside a block anyway
        "highest_by_trick_order",  # a consumer: reads every row of the order it would define
        "follows_lead",  # a consumer, likewise
    }
)

# The calls that read a pile's [[arrival-record]], name -> the index of the
# PILE argument. One registry beneath two consumers: resolve's static
# pile-argument guard (`_check_arrival_record_pile_args`, which decides BOTH
# that the argument is a zone reference and that its declared type projects
# identity to every observer), and the proof harness's provenance derivation
# (tests/openspiel_ready/harness.py), which walks the checked AST for these
# calls rather than reading a hand-listed zone name off each game's row --
# sound only because that guard makes the argument statically a name.
# Every member is in `BUILTIN_CALL_FUNCS` with a `TAny` parameter at its index
# (the runtime needs the Zone handle, not coerced elements); that the two sets
# agree is pinned by
# tests/test_trick_order.py::test_every_arrival_record_call_takes_a_top_pile.
ARRIVAL_RECORD_CALLS: dict[str, int] = {
    "highest_by_trick_order": 0,
    "follows_lead": 1,
    "highest_trump_or_led_suit": 0,
}

# How each Builtin reads zones, for the Hidden Read Owner Guard (resolve,
# `_check_hidden_reads`). Three sets partition `BUILTIN_CALL_FUNCS`, pinned by
# tests/test_hidden_reads.py::test_the_builtin_zone_read_partition_is_total,
# each member listed explicitly so a newly registered Builtin lands in none and
# the pin names it.
#
# Reads its arguments: name -> the need its ZONE argument carries (a
# `stdlib.zones.READ_NEEDS` member). A position read is an order read.
# The three `ARRIVAL_RECORD_CALLS` read their pile's Arrival Record, and
# `_check_arrival_record_pile_args` owns that argument in every position.
BUILTIN_ARGUMENT_READS: dict[str, str] = {
    "top_of": "order",
    "bottom_of": "order",
    "suit_of": "order",  # over a zone: the suit of its first card
    "highest_by_trick_order": "order",
    "follows_lead": "order",
    "highest_trump_or_led_suit": "order",
}
# Reads nothing beyond its argument values: the seating, the declared tables,
# the board.
BUILTIN_READS_NOTHING: frozenset[str] = frozenset(
    {
        "lines",
        "neighbor",
        "has_step",
        "is_diagonal",
        "is_forward",
        "home",
        "far_row",
        "neighbors",
        "near_edge",
        "far_edge",
        "connected",
        "team_of",
        "suit_value",
        "error",
        "rank_value",
    }
)
# Reads zones no argument names: name -> (the zone family, the need). Every
# instance of the family is read.
BUILTIN_IMPLICIT_READS: dict[str, tuple[str, str]] = {
    "player_holding": ("hand", "identity"),  # finds the card in every hand
}

# The `early` predicates admitted beside a Trick Order winner: none. An early
# predicate reads the LITERAL led suit, and a Trick Order's follow class may
# differ from it (a class-remapped trump, a class-less Excuse), so the two
# would disagree about when a trick ends. Empty rather than absent so the
# refusal is a subtraction from `PRIMITIVE_EARLY_PREDICATES` -- a predicate
# added later is refused beside the block until someone puts it here with a
# witness (issue #250 PR 1, ruled point 6).
TRICK_ORDER_EARLY_PREDICATES: frozenset[str] = frozenset()



# The classification of every CALL_FUNCS member by the game feature its
# semantics READ. A call that reads a card's suit or rank, the ranking order,
# card-point values, or follow/trump/lead machinery cannot mean anything in a
# piece game (no suit/rank/points), so it is a resolve-time FLAVOR Owner Guard
# (DECK_ONLY_CALL_FUNCS); a call that reads the `board:` entry cannot mean
# anything in a boardless game, so it is a resolve-time BOARD Owner Guard
# (BOARD_ONLY_CALL_FUNCS -- the deck-only classification's board twin, keyed on
# `game.board is None` rather than the flavor); ANY_FLAVOR_CALL_FUNCS -- functions
# This partition is ORTHOGONAL to the Builtin/Primitive split above and does not
# refine it: it asks which game FLAVORS a call can mean anything in, not whose
# meaning it carries. Most of ANY_FLAVOR_CALL_FUNCS is game-named but
# content-blind (`skat_next_bid` reads only the standing bid, never a card),
# so it is a Primitive that is nonetheless legal in a piece game.
# that touch only players/teams/seats/zone counts or ordered-collection POSITION
# (top_of/bottom_of), never a card's content or a board -- stay legal
# everywhere. The three sets partition the registry, pinned by
# tests/test_piece_content_guards.py so a newly registered call cannot land
# unclassified (the "vacuously green" guard) and tests/test_signatures.py.
# Derived by an audit that read every implementation; membership IS the
# classification rationale (decisions.md "Closed-domain completeness"). The
# organizing rule for the boundary: locating an OPAQUE caller-supplied token is
# generic (`player_holding` matches a card by identity); privileging a
# SPECIFIC rank/suit -- by `.rank`/
# `.suit`, `rs.rank_index`, `rs.card_points`, a point table, or an internal
# card literal -- is deck-only.
ANY_FLAVOR_CALL_FUNCS: frozenset[str] = frozenset(
    {
        "bottom_of",
        "error",
        "five_hundred_bid_level",
        "peg_origin_of",
        "player_holding",
        "skat_bid_at",
        "skat_next_bid",
        "team_of",
        "top_of",
    }
)

# The complement, listed explicitly (not `CALL_FUNCS - GENERIC...`) so
# the partition test can FAIL: a newly registered call absent from both sets is
# unclassified, and the test names it rather than silently defaulting it here.
DECK_ONLY_CALL_FUNCS: frozenset[str] = frozenset(
    {
        "belote_best_is",
        "belote_decl_class",
        "belote_decl_height",
        "belote_decl_points",
        "belote_decl_size",
        "belote_decl_slot",
        "belote_decl_trump",
        "belote_royal_player",
        "canasta_can_start",
        "canasta_can_take_pile",
        "canasta_canasta_bonus",
        "canasta_close_ok",
        "canasta_must_take_pile",
        "canasta_stage_ok",
        "five_hundred_bid_value",
        "five_hundred_next_bid",
        "follows_lead",
        "gin_arrange_ok",
        "gin_can_declare",
        "gin_can_declare_free",
        "gin_can_knock",
        "gin_deadwood",
        "gin_knock_ok",
        "gin_lay_ok_a",
        "gin_lay_ok_b",
        "gin_lay_ok_c",
        "gin_valid_meld",
        "highest_by_trick_order",
        "highest_trump_or_led_suit",
        "holdem_heads_up_pot_share",
        "holdem_pot_share",
        "peg_pair_points",
        "peg_run_points",
        "pinochle_meld_size",
        "pinochle_meld_slot",
        "pinochle_meld_value",
        "pot_share",
        "rank_value",
        "salvo_combos",
        "scopa_sums_to",
        "skat_matadors",
        "suit_of",
        "suit_value",
        "tarot_excuse_player",
        "tarot_per_opp",
        "tichu_dragon_won",
        "tichu_wish_after_trick",
    }
)

# Board-reading calls: rejected in a boardless game (no `board:` to read), the
# board twin of DECK_ONLY above. Listed explicitly (not derived by subtraction)
# so the partition test can name a newly registered board call that nobody
# classified, rather than silently absorbing it here.
BOARD_ONLY_CALL_FUNCS: frozenset[str] = frozenset(
    {
        "lines",  # the board's length-k lines -- reads ctx.rs.board
        "neighbor",  # the destination cell one step along a dir -- reads ctx.rs.board
        "has_step",  # whether a step stays on the board -- reads ctx.rs.board
        "is_diagonal",  # whether a dir captures -- reads the board's direction data
        "is_forward",  # whether a dir advances -- reads the board's direction data
        "home",  # a player's home region -- reads ctx.rs.board
        "far_row",  # the far rank (reach goal) -- reads ctx.rs.board
        "neighbors",  # the cells joined to a cell -- reads ctx.rs.board
        "near_edge",  # a seat's starting border -- reads ctx.rs.board
        "far_edge",  # a seat's goal border -- reads ctx.rs.board
        "connected",  # reachability along the declared adjacency -- reads ctx.rs.board
    }
)

# What a board verb reads off its board's entry: the line lengths it answers,
# its declared adjacency, its movement frame, or each seat's borders.
# `stdlib.boards.BoardEntry.answers` says whether an entry declares each.
BoardNeed = Literal["lines", "edges", "frame", "borders"]
BOARD_NEEDS: tuple[BoardNeed, ...] = typing.get_args(BoardNeed)

# What each board verb reads off its board's `BoardEntry` (`BoardNeed`): the
# line lengths the family answers, its declared adjacency, its movement
# frame, or each seat's borders. A family that does not declare a verb's need does not answer the
# verb: resolve refuses the call naming the family (`resolve._BOARD_NEED_GATES`)
# and the runtime's `_board_of` stands behind it as the Shadow Guard. Keyed
# exactly by BOARD_ONLY_CALL_FUNCS (tests/test_board_verb_availability.py).
BOARD_VERB_NEEDS: dict[str, BoardNeed] = {
    "lines": "lines",
    "neighbors": "edges",
    "connected": "edges",
    "neighbor": "frame",
    "has_step": "frame",
    "is_diagonal": "frame",
    "is_forward": "frame",
    "home": "frame",
    "far_row": "frame",
    "near_edge": "borders",
    "far_edge": "borders",
}
