# Standard library

The named compositions that have emerged from the five-game corpus. Most users
write only in this layer; the primitives in [model.md](model.md) are for the
10% pushing the edges.

## The trick: a `round` configuration

A trick is the kernel `round` construct ([model.md](model.md)), not a built-in
mechanic. Each participant in turn order from the leader plays one card; the
lead sets the led suit; an optional early-termination predicate may end the pass
before everyone has played; then a winner function selects a player, bound as
`winner` for the surrounding body, which does the routing.

A round's `trump <expr>` names the trump for the pass. A game whose trumps are
not a suit — Doppelkopf's queens and jacks, Skat's jacks, 500's joker and
bowers — declares a Trick Order instead (decisions.md "Trick Order"),
`function is_trump(card : Card) = …` with `follow_class` and `card_strength` where
the defaults are not the answer, and names `highest_by_trick_order`; such a
round writes no `trump` clause at all. Every
trick round's play zone must project identity to every observer: the plays are
the provenance every winner reads.

```text
round <move_type> from <leader> over <participants>
      source <zone> into <zone> winner <fn> [trump <expr>] [early <predicate>]
```

Key design notes:

- **`winner` names the player, not the routing.** The round computes which player
  the play selects; what happens to the cards is a routing concern. In Hearts the
  winner takes the cards into their captured pile; in Getaway the winner picks up
  the pile only when the trick terminated early. The word is reserved for this
  player sense — a tagged `(tag, payloads)` result is an **outcome**
  ([glossary.md](glossary.md)).

- **Routing is the surrounding body, not a parameter.** After the round returns,
  the body relocates the played cards: Hearts routes unconditionally
  (`move all cards from trick_pile to captured[winner]`); Getaway branches on
  the round's terminal state (`if state.trick_terminated_early { … } else { … }`).
  A finished round's terminal state stays readable as `state.x` until the next
  round runs.

- **`early <predicate>` is optional.** Most games omit it (the pass proceeds until
  all participants have played). Getaway uses `early on_play_off_led_suit`: an
  off-led-suit play (only possible when void — the game's *tochoo*) ends the trick.

- **`trump <expr>` names the trump.** A fixed trump is a suit (Spades:
  `trump spades`); a changing one is a state variable the game sets (Oh Hell
  turns one up each deal; Bridge's contract sets it, none for no-trump). The
  expression is `Suit?` (a suit of the declared deck, or `none` for no trump),
  and only a winner whose body reads a trump may carry the clause —
  `highest_trump_or_led_suit` (`TRUMP_READING_WINNERS`,
  cardlang/builtins/functions.py); on `highest_of_led_suit` it would be silently
  ignored, so the checker refuses it. A round whose winner reads a trump and
  that names none is refused, wherever it is written; a library's round names a
  suit the game supplies through its `requires`. Beside a Trick Order the
  clause is refused outright, whatever the winner: the game's `is_trump` is the
  trump.

- **The round emits observation events** for each play, with visibility derived
  from the zones. Hidden-info and perfect-info games use the same construct; the
  difference is zone visibility.

- **The next leader is the body's choice.** The round does not assume
  "winner-leads-next"; the surrounding phase sets `leader := winner` (or not).

## The climb: a `round` configuration

A climbing trick (Big Two, Tichu) is the kernel `round`
construct in its **climbing form** — one trick where each play is a *combination*,
not a single card. The leader leads a combination drawn from the engine, then each
participant beats the standing play with a higher one **of the same size** or
passes; a pass does not drop a player. The trick ends when action returns to the
last player who played (everyone else passed one full lap), when the `until`
predicate holds (a player has shed out), or at once when the lead itself ends
the trick (the engine marks the play `ends_trick` — Tichu's Dog — and the
followers draw nothing). The last player to play is bound as
`winner` for the surrounding body, which routes the pile and the next lead.

```text
round climb <move_type> from <leader> over <participants>
      source <zone> into <zone>
      combinations <lead_query> follows <follows_query>
      until <predicate>
      [before asking <binder> { <statement>* }]
```

The optional trailing clause is the round's Hosted Poll: the game's own
statements, run before every turn and bomb ask of the trick with the
binder bound to the seat about to be asked — how Tichu polls small tichu
inside a trick ([decisions.md](decisions.md) "Off-the-clock windows").

Key design notes:

- **The combination engine is named, not built in.** `combinations` names a
  lead-options query (every combination a hand may lead) and `follows` a
  legal-follows query (those that beat the standing play). They are **game-local Primitive** ([decisions.md](decisions.md) "The climbing form of `round`"): Big Two's
  and Tichu's combination rules genuinely differ (suit tie-breaks, flushes and
  quads, cross-type five-card beating vs. bombs and special cards), so the engines
  stay per-game until a third instance. The construct depends only on their
  interface — a sequence of plays conforming to `primitives.ClimbPlay`.

- **No winner function.** Unlike the trick form, the winner is not a function of
  the cards — it is the loop's last player to play, returned directly and bound as
  `winner`. A combination play moves a *computed card-set*, which the transfer
  grammar (cards by count) cannot name, so the construct performs the transfer
  itself ([decisions.md](decisions.md) "The climbing form of `round`").

- **`until <predicate>` ends the trick — and, when the game wants it, the
  hand.** It is the shed-out gate: Big Two's `any player where hand[player] is empty`
  stops the trick the instant a player empties (matching the rule that the
  hand ends on the first shed). It is checked after each play, so the rest of
  that trick is not offered. Tichu's ends the trick the instant the third
  player goes out or a double victory is complete, reading the round's own
  `state.shed_first` / `state.shed_second` beside the hand's finishing order.

- **Two regimes beside the ring** ([decisions.md](decisions.md) "The
  climbing form of `round`"): a play whose `announce` names tokens is
  followed by one decision of the same seat over them (the Play
  Announcement — Tichu's Mahjong wish), and an engine that declares an
  interrupt decline has every seat asked in turn after each ordinary
  turn (the Interrupt Window — Tichu's bombs out of turn). A play a rule
  compels is marked by the query and offered alone, with no pass.

- **The form exposes its terminal state to the body** (the trick form's
  `mech_state` → `last_round_state` pattern, read as `state.x`):
  `state.lead_ended_trick` (did an `ends_trick` lead close it?) and
  `state.shed_first` / `state.shed_second` (the first two players who played
  their last cards this trick, in play order — Tichu's finishing order, which
  double victory and the call payouts key on). Big Two reads none of these.

- **Routing is the surrounding body, not a parameter** (as for the trick). Big Two
  routes the spent pile to the discard (`move all cards from trick_pile to discard`)
  and passes the lead to the winner (`leader := winner`); Tichu routes to the
  winner's own pile (`captured[winner]`) — or to the opponent's the winner
  names on a Dragon win, or to the discard with the lead passing to the
  partner on the Dog.

## The turn loop: the `turns` form

The loop beneath the round forms, for games whose turn is a *body of
statements* (draw-then-discard, ask-and-resolve) rather than one flat
candidate list — the full spec is [decisions.md](decisions.md) "The `turns`
form":

```text
turns <binder> from <leader> over <participants>
      until <pred> [again <state-var>] { <statements> }
```

Key design notes:

- **The binder is the turn-holder**, bound like a `for each player` binder
  (name + acting player), so the body's `offer`s and chosen transfers are
  attributed without a cursor state variable.
- **The form owns rotation and termination** — advance in game direction
  through the participants predicate (re-evaluated per advance, so
  elimination falls out); `until` checked at every turn boundary, the first
  included.
- **`again <state-var>` is the go-again axis**: the body's move effects
  write a declared Boolean on every path; a turn ending with it true
  repeats the same player. Go Fish's hit-or-matching-draw is the corpus
  anchor; Gin Rummy's strictly alternating draw-discard cycle is the plain
  form's.
- **A turn that is one flat candidate list is an `offer` body**: every
  auction, poll and betting street is this form with one `offer` as its
  turn ([decisions.md](decisions.md) "Auctions, polls and betting rings are
  `turns` plus `offer`"); a statement-structured turn is the general case.

## Move types

- `play_to_trick` — source: hand, destination: trick_pile
- `transfer_between_hands` — source: hand, destination: another hand
- `submit_bid` — source: nothing material, sets a state variable
- `pass` — source: nothing material, marks player as out of auction
- `declare_trump_suit` — source: nothing material, sets trump state
- `steal_left` — source: another player's hand, destination: own hand (Getaway)
- `check` / `bet` / `bet_big` / `call` / `raise` / `raise_big` — the poker
  family's betting vocabulary, **library** `move_type`s arriving by
  `uses poker_betting`, which write the betting accumulator phase state; the
  two `_big` moves are offered only on a street opened at two sizes. `fold` is
  **game-defined** in each consumer, because which cards a folder gives up, and
  where they go, is a property of the game. The bring-in is a forced effect,
  not a move
- `play_card(c : Card)` / `declare_marriage(s : Suit)` / `exchange_trump_jack` /
  `close_talon` — Schnapsen's lead vocabulary, **game-defined** `move_type`s in
  the same shape: one `offer` list per leader turn. `play_card`
  is the corpus's first Card-parameterized move ([decisions.md](decisions.md)
  "Declared parameter domains": candidates are the live hand, in hand order)
- `bid` / `yes` / `pass` / `play_at_eighteen` / `throw_in` / `pick_up_skat` /
  `declare_hand` / `choose_suit_game` / `declare_grand` / `declare_null` /
  `declare_suit(s : Suit)` — Skat's Reizen and declaration vocabulary,
  **game-defined** `move_type`s: `bid` and `yes` are role-guarded (the
  call-and-response ring, [decisions.md](decisions.md)
  "Auctions, polls and betting rings are `turns` plus `offer`"), and
  `declare_suit` runs the Suit domain in a single `offer`
- `income` / `foreign_aid` / `coup` / `tax` / `assassinate` / `steal` /
  `exchange` — Coup turn actions (general and character actions)
- `challenge` — contest a character claim during a challenge window (Coup)
- `block` — counteract an action by claiming a blocking character (Coup)

## Rules

**Library rules are shared definitions**, not a prose catalogue: the bodies
live in `cardlang/stdlib/rules.cardlang`, which is `library stdlib`, and a game
activates one by naming it in `active_rules:` without defining it or writing a
`uses` line — the resolver splices the body in where it is named
([decisions.md](decisions.md), "Family libraries"). The bodies read `hand`, the
cards the player on turn plays from, and `state.led_suit`, so they need
nothing from a game: a game whose trick round sources a family named anything
at all activates them unchanged ([decisions.md](decisions.md), "Rule demand
forms").
Defining a game-local rule under a library name is rejected (a local copy
would drift from the shared body silently). A parameterized rule is a
template: the reference passes arguments (`NoLeadingSuitUntilBroken(hearts)`)
and the resolver substitutes them into the body. Template parameter domains
are `Suit` only, corpus-first
([roadmap.md](roadmap.md), "Grammar surface deferred by the checker"); games may declare
their own parameterized rules with the same instantiation semantics.

The library:

- `MustFollowSuit` — constrains `play_to_trick`; the canonical follow-suit
  rule (Hearts, Getaway, Spades, Bridge, Oh Hell, Pinochle, Belote).
  French Tarot's
  follow rule is game-local under its own name (`MustFollowEffectiveSuit`):
  its demand reads `follows_lead(card, trick_pile)`, the Trick Order's own
  candidate test over the [[effective-lead]], not the raw `state.led_suit` —
  a genuinely different body, so it does not share this definition (see
  below).
- `NoLeadingSuitUntilBroken(suit: Suit)` — constrains `play_to_trick`; no
  leading the named suit until it has been played to a trick
  (Hearts activates `(hearts)`, Spades `(spades)`).

Game-local rules that recur as *names* but not as bodies:

- `MustHeadTrick` — constrains `play_to_trick`; must beat the highest card of
  the led suit played so far when following (Pinochle). Its guard is what
  carries the rule's real scope: the duty is to beat the card CONTROLLING the
  trick, so on a plain-suit lead that a trump has already taken it lapses —
  no card of the led suit can beat a trump — and only the follow obligation
  stands.
- `MustTrumpIfVoid` — constrains `play_to_trick`; must trump when void in the
  led suit (Pinochle, French Tarot — the bodies differ: Pinochle's declared
  `trump_suit` vs Tarot's `is_trump(card)`, its Trick Order's trump fact,
  and Tarot's guard asks for an [[effective-lead]] where Pinochle's asks for
  the led suit)
- `MustOverTrump` — constrains `play_to_trick`; must beat the highest trump
  played so far when trumping (Pinochle, French Tarot — the bodies differ:
  `rank_value` within the trump suit vs Tarot's `card_strength(card)` over
  the whole pile, which its atout band makes exact)
- `ExcuseIsExempt` — constrains `play_to_trick`; `exempts:` the Excuse from
  every obligation in the cascade (French Tarot). The corpus's first use of
  the rule `exempts:` clause ([decisions.md](decisions.md) "Rule exemption (`exempts:`)");
  see below.
- `MustFollowEffectiveSuit` — French Tarot's follow rule (see
  `MustFollowSuit` above)

Pinochle's four rules (`MustFollowSuit`/`MustHeadTrick`/`MustTrumpIfVoid`/
`MustOverTrump`) run as one `active_rules:` cascade, in this order (list order
is application order): follow suit and head the trick if able; if void, trump
and over-trump if able; else anything. Each rule's `if_impossible: hand`
intersects the *running* set with the whole hand — "keep the prior
narrowing" — so an inapplicable obligation falls through (`rules.legal_cards`'s
per-rule intersection, [decisions.md](decisions.md) "Rule demand forms").
Strict-trick legality recurs across the corpus, but not always as rules:
Schnapsen's endgame is the same follow-and-head shape expressed as an in-file
predicate (`follow_ok`) filtering a chosen transfer, because its follower
answers outside any trick `round` (see "Mechanics" below). The cascade rules
above stay game-local because their bodies genuinely diverge between Pinochle
and Tarot (trump vocabulary and height helper); a shared parameterized
cascade is a promotion candidate only if a third strict-trick game arrives
whose bodies match one of the existing pairs. Belote is that third game and
its bodies match neither: its cascade (`MustHeadTrumpLead` /
`MustTrumpIfVoidVsOpponents` / `MustOverTrumpVsOpponents` /
`NoUnderTrumpVsPartner`, [games/belote.cardlang](games/belote.cardlang)) is
the corpus's richest — the trump and over-trump obligations are GATED
team-relatively (`applies_when` reads the game's own `opp_winning(actor)`,
which takes `highest_by_trick_order(trick_pile)` — the winner SO FAR of the
live, partial trick — against the actor's team), the
over-trump target is the trick's best trump from either side, trump leads
must be beaten regardless of who is winning, and the fourth-player
exception (partner winning on a trump: discard or over-trump, never
under-trump) is its own demand — all inside the existing
`applies_when`/`demands`/`if_impossible` running-intersection form, with no
new rule surface.

French Tarot's four-rule cascade (`ExcuseIsExempt`/`MustFollowEffectiveSuit`/
`MustTrumpIfVoid`/`MustOverTrump`) is the same running-intersection shape,
with one addition: `ExcuseIsExempt`'s `exempts:` clause removes the Excuse
from the cascade before the other three rules run, and appends it after every
other legal card once they've narrowed the rest — the Excuse is never subject
to follow-suit/trump/over-trump and never counts toward satisfying them.
`MustFollowEffectiveSuit`'s demand reads the Builtin `follows_lead(card,
trick_pile)` — the [[effective-lead]]'s own candidate test — rather than the
kernel's own `state.led_suit` (the literal first card, "excuse" included).
The Excuse carries no follow class, so a trick led with it has no effective
lead at all: nothing follows it, and nothing is void in it either. So
`MustTrumpIfVoid` is guarded on an effective lead EXISTING rather than on
`state.led_suit`, whose literal value is "excuse" there — the seat after a
led Excuse is bound by nothing and plays any card, and its card sets the
class the rest of the trick follows.

## Winner functions

The trick form's `winner` slot names one of these bare. Two homes share the
slot (a name's home is its classification, never its syntactic position):

- `highest_of_led_suit` — the Builtin no-trump winner (reads no trump: a
  `trump` clause on it is refused)
- `highest_trump_or_led_suit` — the Builtin with-trump winner (the round's
  `trump` clause, which it requires); the same Builtin is also
  callable over a public pile's Arrival Record (see "Native functions")
- `highest_by_trick_order` — the Builtin winner of a game's declared Trick
  Order (decisions.md "Trick Order"): the strongest trump if any, else the
  strongest card of the Effective Lead's class, all three facts read from the
  game's Trick Order. Like `highest_trump_or_led_suit` it is also
  callable over a public pile's Arrival Record (see "Native functions"). It
  takes no `trump` clause — the game's `is_trump` is the trump.

A `winner` naming none of these is refused naming every one, each with what
it is for; those words are `TRICK_WINNER_PURPOSES`
(cardlang/builtins/functions.py), whose keys are the slot's names.

**The two vocabularies do not mix.** A game declaring a Trick Order names
`highest_by_trick_order` and nothing else: every other winner here, a
round's `trump` clause and
`highest_trump_or_led_suit(...)` are all refused beside a Trick Order,
because each describes a different order from the one it declares. A game
with no Trick Order may not name `highest_by_trick_order`. The partition is checked in both
directions, at resolve.

Which of the trump-argument winners reads it is `TRUMP_READING_WINNERS`
(cardlang/builtins/functions.py), reconciled against the bodies by execution
in tests/test_trump_slot_class.py.

## Mechanics

- The trick `round` (see above) — owns its own per-trick state (`led_suit`,
  played-cards, `trick_terminated_early`), readable as `state.x` during the pass
  and, for the just-finished round, in the surrounding body. Per
  [appendix.md](appendix.md) (corpus catalogue), this is where these variables
  live; games don't redeclare them.
- **Pinochle's strict-trick play** is the ordinary trick `round` with no new
  construct: legality narrows through the `active_rules:` cascade documented
  under "Rules" above. Meld settles in a plain statement around the
  `pinochle_meld_value(player)` Primitive query (see "Native functions") — a pure
  read of the live hand and the declared trump; `meld_score[team_of(p)] +=
  pinochle_meld_value(p)` is what credits it to the team. Not yet the shared
  combination model floated for Workstream 3 — game-local until a second
  melding game arrives.
- **Auctions are `turns` rings of offers** (see [decisions.md](decisions.md)
  "Auctions, polls and betting rings are `turns` plus `offer`") — a ring over
  a bid vocabulary with the standing bid threaded through the phase's own
  state, and the result `produce`d when the ring closes. Bridge's auction
  (see [games/bridge.md](games/bridge.md)) is one: the vocabulary is
  `[pass, submit_bid, double, redouble]`, and the phase body produces
  `contract_finalized | all_pass`, naming as declarer the first player of the
  high side to have bid the final strain, which each bid records as it is
  made. So are the ascending-bid auctions — Pinochle's opening-bid/increment
  ring over a shrinking participants set naming the high bidder, and Tarot's
  four levels — and Skat's Reizen call-and-response, a role-guarded
  two-participant ring ([decisions.md](decisions.md), the call-and-response
  paragraph of that section). Each is game-local, and stays so deliberately:
  a corpus comparison (Bridge, Pinochle, Tarot, Skat) found the four share
  only the ring itself — the accumulator variables, ring topology
  (continuous / shrinking / two-seat-twice), bid vocabulary and result all
  genuinely diverge — so the shared thing IS the `turns` ring, and a promoted
  `auction` definition would abstract over instances that agree on nothing it
  could parameterize. Spades and Oh Hell use *inline per-player bidding*
  instead — every player bids exactly once in turn, no ascending constraint.
  Schnapsen's leader is one seat asked until it leads, an `offer` inside
  `repeat until` (see "Mechanics" below).
- **Betting runs on the family library's street** — `poker_betting`'s
  `betting_street(first, bet_size, big_size)`, a `turns` ring over the seats
  still pending, which opens the street at its sizes on entry and clears the
  street's bookkeeping when its ring closes
  ([decisions.md](decisions.md) "The `turns` form"): a bet or raise re-opens
  the seats it passed, and the turn reaches the seats behind the aggressor
  first — poker's continuation order. The library owns the ring, its
  terminator and the whole betting vocabulary; a bet mutates chip/fold state
  directly, so the street produces nothing. Stud (see
  [games/seven-card-stud.md](games/seven-card-stud.md)) runs one street per
  deal over the non-folded, non-allin ring. The accumulator is the state
  `poker_betting`'s `requires` block makes the game declare, plus the
  library's own provided intra-street bookkeeping; action-legality is the
  move types' own `when:` guards (free-to-act → check/bet; facing a bet →
  call/fold/raise-if-uncapped), not separate rules; the bring-in seat and the
  seat a street opens on come from the `stud` family library's
  `bring_in_seat()` / `best_showing_seat()`, functions over the public
  `upcards`. `fold` is each game's own, because where a folder's
  cards go is a fact about the game's zones, and the library contracts for
  it (`requires { fold : Move }`) so its street can offer it.
  A whole street, verbatim from
  [games/leduc-poker.cardlang](games/leduc-poker.cardlang), whose streets open
  from a plain state variable rather than a selector:

  ```cardlang-fragment betting_street
  phase first_street {
    run betting_street(first_actor, 2, 0)
  }
  ```

  The ring's `over` filter and its `until` terminator are the library's, built
  from the three ring predicates, so a street is one `run`: the seat it opens
  from and the sizes it opens at. No sentence can run a street unopened, and
  none can leave one open: the street's sizes are set as it opens and its
  bookkeeping cleared as it closes, so between streets no bet stands. What a
  street varies is its sizes, the seat the ring starts from, whether a
  contender count guards the street at all, and whether a forced post is
  written before it (Hold'em's blinds, Stud's bring-in), which the street
  keeps. The vocabulary does
  not vary: every street offers the family's seven moves in one order, and a
  move a street cannot take is never legal there (Kuhn Poker's `raise`, a
  one-size street's big wagers), so a seat is asked exactly what the rules
  allow while every consumer whose `fold` is nullary mints the same action
  ids — the contract fixes the name, not the arity.
  Both arms are the ring's: the street closes when no seat is `pending` — the
  settled field, everyone who can act having acted and owing nothing — or when
  the seats able to act are down to one that owes nothing, the street that
  opens behind an all-in, where a fresh street's cleared `acted` would otherwise
  leave that seat `pending` with nobody to act against. A variant in which no
  seat can be all-in never reaches that second arm and writes it all the same.
  Of those variations the guard is the one with a cost in information: Leduc's
  second street runs only while more than one player is unfolded, and that is
  what keeps a folded hand's card unknowable even in hindsight. An unguarded
  street deals the board after a fold, and the board is what a live opponent
  reasons back from.
  The showdown settles in plain statements around the `pot_share(player)` Primitive
  query — the chips that player collects under the side-pot layering
  (committed-total levels, ties split with the odd chip to the first winner in
  seat order, uncalled remainder to the best contender), a pure read of the
  betting state and the live hands; `stack[p] := stack[p] + pot_share(p)` is
  what moves the chips. The shared `betting` core is the `poker_betting`
  family library ([decisions.md](decisions.md), "Family libraries"): check,
  bet, call, raise, the two big wagers a two-size street offers and the ring
  predicates arrive by `uses poker_betting`, while `fold` (the one betting move
  that touches cards) stays game-local.
  The side-pot arithmetic is family-wide (`cardlang/runtime/poker.py`), and
  so is the showdown query over it: a game whose showdown ranks holdings
  DECLARES one in its Primitives Block rather than writing Python for it,
  and which one it declares follows from where the holding sits.
  `pot_share` ranks each entrant's own cards, so it reads the zone families
  `hole` and `upcards` BY NAME; `holdem_pot_share` ranks private cards
  against a shared board, so it reads `hole` and `shown` plus the single
  zone `board`. Those are the two showdown shapes: the heads-up variant's
  `holdem_heads_up_pot_share` is neither a third shape nor a third read set
  but a duplicated BINDING, repeating `holdem_pot_share`'s query over the
  same zones — see issue #232. The game spells those zone names exactly,
  and reveals between the zones the query names rather than into a third —
  what a Transfer takes out of both is out of the settlement. The query
  concatenates them, so it is insensitive to how far a reveal has run; what
  the reveal buys is the observation, the flip into the `PublicHand`
  carrying the revealed identities the showdown's information sets derive
  from. The declaration is one colon-row —
  `pot_share(p : Player) : Integer reads committed, folded, in_hand, hole, upcards`
  — and that Reads Clause is itself the coupling declaration ("Native
  functions" below), so nothing in the engine changes for a game that
  declares one. A name a phase's own `state { }` declares takes a
  Phase-Scoped Read (`committed in play`, Stud's form); a game-level one
  takes none, and a tail naming a phase the game does not declare is
  refused, naming the phases the game does declare.
- **Cribbage's counting hand** runs entirely on ordinary statements — no `round`
  form fits pegging's per-play scoring plus forced-play flow (see
  [kernel-migration.md](kernel-migration.md), Workstream 4). Both players'
  discards and every pegging play are filtered card transfers (`move chosen …
  where …`); `repeat until` / `if`/`else` / `skip to next hand` reproduce the
  121-point cutoff one scoring rule at a time. The current sub-round's card
  provenance (who played each `play_pile` card) is carried by two `Integer` state
  variables (`seq_bits`/`seq_len`, public information — every player watched the
  count) and decoded by the `peg_origin_of` Primitive query. The per-card
  pegging value is the game's own `card_points { }` clause, and the show is
  written in the language — fifteens, pairs and runs as subset queries over
  `[played[p], starter]`, the flush and his nob as card queries; the game-local
  Primitives (see "Native functions") — `peg_pair_points`, `peg_run_points`,
  `peg_origin_of` — hold the pegging-count scorers and the provenance decoder,
  in the same game-local shape as Stud's `pot_share` and Pinochle's
  `pinochle_meld_value` — the designed shape for what the language cannot yet
  say about a hand.
- **Schnapsen's hand** runs on the kernel with no mechanic: the leader's mixed
  lead decision (play a card / declare a marriage / exchange the trump jack /
  close the talon) is one `offer` inside `repeat until trick_pile is not
  empty` — `offer to leader one of [play_card, declare_marriage,
  exchange_trump_jack, close_talon]`. The free actions (exchange/close) leave
  the condition false, so the leader is asked again; a lead (play or the
  marriage's queen) flips it. `play_card(c : Card)` enumerates the live hand in hand order
  ([decisions.md](decisions.md) "Declared parameter domains"). The
  follower's answer is a filtered chosen transfer over the in-file `follow_ok`
  cascade (strict follow-and-head once the talon is closed or exhausted,
  anything while open), and the trick, claim-at-66, and paired talon draws are
  plain statements around the engine-core `highest_trump_or_led_suit` call
  (see "Native functions" — the winner reads the trick pile's Arrival
  Record), with three `produce` sites for the typed
  `claimed | talon_closed | open_play` outcome.
- **Skat's hand** runs on the kernel with no mechanic: the Reizen is two
  sequential `turns` rings over role-guarded two-participant sets (the
  call-and-response configuration; the bid ladder lives in the
  `skat_next_bid` and `skat_bid_at` primitives — the `bid` guard asks for a
  rung left, and a bid chooses its rung), the contract
  declaration a pair of `offer`s plus a single-seat `declare_suit(s : Suit)`
  offer and, in a Suit or Grand hand game, an announcement offer, an open
  contract's exposure a movement into a `PublicHand` zone, and the ten
  tricks three single-actor
  filtered transfers per trick over the game's own `follow_ok`, which asks
  `follows_lead` of the hand first and admits any card when the player holds
  nothing in the led class — like Schnapsen's follower, the strict-follow
  legality is a filter predicate, not an `active_rules` cascade, because the
  reference draws from hand-ordered legality where the trick form's
  rules-driven candidate set is unordered.
  The three contracts' orders are the game's Trick Order, whose rows read the
  declared contract off the public state, so the jacks-plus-trump-suit class
  and Null's trumpless rank order are one declaration rather than two agreeing
  predicates.
  The matador count is the game-local primitive below; the winner is the
  Builtin `highest_by_trick_order` over the declared Trick Order, and the
  overbid arithmetic is rounded division written in the game text. Scoring
  writes `score[declarer]` directly (no typed outcome — the settlement is a
  plain two-armed statement).
- **Tichu's hand** runs on the kernel with no mechanic: each climbing trick is
  the climb `round` (above) over the `tichu_lead_options` / `tichu_follows`
  queries, with the Dog as the engine-marked `ends_trick` lead and the
  finishing order folded from the round's terminal `state.shed_first` /
  `state.shed_second`. The push is one chosen 3-card transfer per player into
  a per-player `gift` pile (simultaneous by construction — gifts land only
  after every pick), distributed giver-major by draw-free `deal` statements.
  The calls and the Dragon are real decisions: grand tichu is polled
  after each of the first eight cards, small tichu runs on the
  quiescence-lap poll before the push / after it, before anyone learns who
  leads / inside each trick once the first lead is made (the Hosted Poll), and a
  Dragon-won trick is given by an announced `dragon_to_left` /
  `dragon_to_right` choice into that opponent's own pile; the Mahjong's
  wish is the climb form's Play Announcement and bombs out of turn its
  Interrupt Window; the team/finishing lookups and card-point
  table are pure primitives. Scoring writes `score[team]` directly, and the
  playout harness derives its conservation audit from observation events
  (tests/playout_trace.py), not from the rules text.
- **Coup's game** runs on the kernel with no mechanic, at real interactive
  scope: each turn is one `offer` over the seven coin-guarded actions (the
  forced coup at ten coins falls out of the `when:` guards; `steal` /
  `assassinate` / `coup` carry a declared `target : Player` parameter),
  every response window is a poll of real decisions (`offer to <responder>
  one of [challenge, allow]` clockwise from the claimant, first challenge
  closing the window; blocks fold the claimed character into the vocabulary
  — `block_claiming_*`), every influence loss is a chosen transfer by the
  loser (the single-actor `as victim` block) flipped
  publicly into `revealed`, and the exchange is a deal-n + chosen-n +
  shuffle. A proven challenge `reveal`s the shown card publicly before
  returning it to the deck, reshuffling, and redrawing; window results
  (`challenge_stands` / `block_stands`) are public phase state.
- `MeldingPhase` — currently a placeholder; real definition deferred.

## Scoring

There is no scoring construct and no scoring library
([decisions.md](decisions.md), "Scoring has no constructs of its own"). A
game scores with its `card_points { }` clause, the general constructs, and
`winner:`; what the language cannot yet say about a hand is a game-local
Primitive declared in the game file (see "Native functions" below), which is
the shape Stud's `pot_share`, Pinochle's `pinochle_meld_value` and Cribbage's
show scorers all take. Skat is the pattern at its plainest: the game value's
multiplier arithmetic is plain statements in the game file over the
`skat_matadors` primitive, with the overbid rule's smallest-covering-multiple
written as rounded division (`divided by … rounded up`) in the game text.

## Phase types

- **Bookkeeping phases** — state mutation only, no rules, no legal moves.
  Examples: `setup` (all games), `reveal_dummy` (Bridge). Structurally a
  regular phase with empty `active_rules` and `legal_moves`; named so the
  file reads like a rulebook.

## Types

The language's type vocabulary, both stdlib (built into the language)
and library (named compositions of primitives). Full design background
in [decisions.md](decisions.md) "Typed object model" and "Knowledge,
visibility, and the projection model".

### Built-in types

- `Card` — individuated object: `{ suit, rank, attributes, optional facing }`.
- `Resource<Type>` — fungible quantity of the named type. Declared by
  the game's `resources { }` block.
- `Suit`, `Rank` — enumerable value types defined by the game's `cards`
  header.
- `Player` — bare identity.
- `Partnership` (alias: `Team`).
- `Seating` — derived from `players` + `teams`. The surface
  operator is `offset_by` (`dealer offset_by left` — seat arithmetic in
  the game's declared direction); team lookup is the
  `team_of(player)` native function. An English replacement for
  `offset_by` — the clunkiest-reading operator in the language — is a
  decided direction whose spelling is still open
  ([design-notes/lexical-cleanup.md](design-notes/lexical-cleanup.md) §7).
- `Zone<Contents>` — a container parameterized by what it holds.
  Carries a per-observer visibility declaration (see
  [decisions.md](decisions.md) "Knowledge, visibility, and the
  projection model"), ownership, and structural type (set, ordered,
  stack).
- Zone contents are read through the **English query surface**, never
  methods — the queries bind `card` per candidate ([decisions.md](decisions.md)
  "The expression register"):
  - `cards in <zone> where <pred>` — the matching cards;
  - `number of cards in <zone> [where <pred>]` — count (bare: zone size);
  - `any card in <zone> where <pred>` / `all cards in <zone> where <pred>`;
  - `sum of <expr> over cards in <zone> [where <pred>]`;
  - `highest/lowest <expr> over cards in <zone> [where <pred>] or <default>`;
  - emptiness is `<zone> is empty` / `is not empty`.
  Resource queries (`amount_of(type)`, `total_amount`, `types_present`)
  are unbuilt — the corpus keeps chips as Integer state
  ([roadmap.md](roadmap.md), "Grammar surface deferred by the checker" — resource transfers).

### Library zone types

The closed set of kernel zone types, each shown with the per-observer
projection it encodes. The `Zone<Contents> { composition: ... }`
notation is the model, not a surface a game writes — a game selects a
named type in its `zones {}` block (see [decisions.md](decisions.md),
"Per-observer visibility on zones"). Type parameters use angle
brackets; a parameter of type `Player`, `Team`, etc. is a domain-value
parameter that binds into the projection.

```text
type Hand<Owner: Player>             = Zone<Card>             { composition: identity to Owner, count_only to others }
type SharedHand<Group: Team>         = Zone<Card>             { composition: identity to Group.members, count_only to others }
type PublicHand<Owner: Player>       = Zone<Card>             { composition: identity to all }      // ownership without privacy (e.g. Bridge dummy)
type HiddenPile<Owner: Player>       = Zone<Card>             { composition: identity to Owner, count_only to others }  // a resting pile a player owns but conceals (French Tarot's chien discard) — same profile as Hand, distinct name for a zone that is no longer an active hand
type Deck                            = Zone<Card>             { composition: count_only to all, ordered: yes }
type FaceDownPile                    = Zone<Card>             { composition: count_only to all, ordered: yes }
type Discard                         = Zone<Card>             { composition: identity to all }       // face-up, PUBLIC pile (discards, capture piles, displayed melds, etc.) — contrast HiddenPile, above, for a discard that must stay concealed
type PlayerPile<Owner: Player>       = Zone<Card>             { composition: identity to all }       // face-up pile owned by a player
type TeamPile<Group: Team>           = Zone<Card>             { composition: identity to all }       // face-up pile owned by a team (captured tricks, displayed melds, etc.)
type TrickPile                       = Zone<Card>             { composition: identity to all, ordered: yes }   // current-trick play area
type Muck                            = Zone<Card>             { composition: trivial to all }       // contents not visible going forward; prior observations persist
type Burn                            = Zone<Card>             { composition: trivial to all }       // dealer's burn pile
type RandomizedPile                  = Zone<Card>             { composition: count_only to all, ordered: no }  // cards publicly entered but positionally shuffled (Getaway's waste; some discard variants)
type ChipStack<Owner: Player>        = Zone<Resource<chip>>   { composition: count_only to all }

// Positional-layout types (decisions.md "Position domains and positional
// zones"). Their index parameter is usually a declared position domain
// (`tableau_up[column] : Cascade<column>`) — an UNOWNED index, so both
// projection columns must agree (uniform); the checker rejects an
// owner-differentiated type (Hand, HiddenPile) on a position index.
type Cascade<At: position>           = Zone<Card>             { composition: identity to all, ordered: yes }   // a face-up ordered pile; order public via arrival events (tableau runs, FreeCell columns)
type HiddenStack<At: position>       = Zone<Card>             { composition: count_only to all, ordered: yes } // a face-down pile family (Klondike's tableau_down)
type Foundation<At: position>        = Zone<Card>             { composition: identity to all, ordered: yes }   // an ascending suit pile, A up to K
type Cell<At: position>              = Zone<Card>             { composition: identity to all, capacity: 1 }    // a one-card holding space (FreeCell's free cells) — the one capacity-bounded row

// A "pot" in poker is not just a chip zone — it carries an eligibility
// set determining who can win it. There is no library Pot type: the
// eligibility shape varies by game, and Seven-Card Stud models it with
// game-level state alongside its chip zones rather than a dedicated
// type.
```

Each type also carries a **capacity** (see [decisions.md](decisions.md),
"Zone capacity"): `Cell` holds one card, shown above; every other row is
unbounded and omits it. A transfer that would overfill a bounded
destination is a loud runtime error.

These get the corpus's zone declarations down to one line each, with
no loss of meaning. A game's `zones { }` block reads like the rulebook
would describe it:

```cardlang-fragment library_zones
zones {
  deck             : Deck
  hand[player]     : Hand<player>
  trick_pile       : TrickPile
  captured[player] : PlayerPile<player>
}
```

## Operations

The closed operation vocabulary, in the three families set out in
[decisions.md](decisions.md) "The operation vocabulary". Surface verbs are
sugar over a small set of primitives; this is the catalogue.

**Transfer** — one primitive; the verb supplies defaults. A transfer is a
statement; trick routing is ordinary body transfers after a `round` returns.

- `deal` — cards from a source (usually a deck) to recipients, per-recipient visibility; emits a semi-private observation to non-recipients (they see something moved)
- `move` — the generic relocation (`move all cards from X to Y`); the amount
  is an expression and the item names the unit, cards or resource units
  (`move chosen 3 cards from hand[p] to ...`, `move 5 chips from stack[A] to
  pot` — see [decisions.md](decisions.md) "Resource amount syntax"). The
  destination-only form `move all cards to <zone>` is a **gather**: it collects
  every card from all other zones into that zone (per-hand cleanup; see
  [decisions.md](decisions.md) "Loop lifecycle: `before_each` and `after_each`")
- `draw` — take from a pile into a hand

A burn or a muck is a `move` to the `Burn` or `Muck` zone: the zone's
projection, not a verb, is what makes the cards leave sight (mucked cards
land in a trivial-projection zone, prior observations persisting).

The `from <zone> … to <zone>` form additionally takes an optional `where
<lambda>` clause, narrowing the source pool to matching cards (in source
order) before the selection draws from it — see [decisions.md](decisions.md)
"The operation vocabulary" ("Transfer `where` filter"). French Tarot's chien
discard is the corpus's first use (`move chosen 6 cards from hand[p] where
is_pref_discard(card) to discard[p]`).

**Epistemic** — prose statements; no relocation. Signatures are shown below,
but the surface is prose (`shuffle deck`, `reveal proof to all`); call syntax
is for value-returning functions, not operations (see [decisions.md](decisions.md)
"The operation vocabulary"). Full semantics in [decisions.md](decisions.md)
"Knowledge, visibility, and the projection model".

- `peek(target, observer)` — private look (target is a card or zone).
  Catalogued, unbuilt; its forcing function is an epistemic event with no
  physical-zone counterpart (a private look moves nothing, so no projection
  can carry it).
- `reveal(target, observers = all)` — show to observers (default: all).
  BUILT in its public one-card form: `reveal one card from <zone> [where
  <predicate>]` publicly identifies the first matching card in place,
  emitting a `("reveal", zone, card)` observation to every player (Coup's
  proven challenge). The grammar admits only that form — multi-card
  reveals and observer subsets are not expressible until a game forces
  them (same forcing function as `peek`).
- `hide(target, hidden_from = all_except_owner)` — future visibility downgrade; prior knowledge persists under perfect recall
- `shuffle(zone)` — destroys per-card identity knowledge; preserves count-by-type. No-op on pure-resource zones.
- `announce(fact, observers = all)` — purely epistemic event; updates observers' candidate sets
- `expose_top(zone)` — shorthand for `reveal(zone.top, all)`
- `forget(observer, target)` — **breaks perfect recall**; compiler warns; CFR/IS-MCTS guarantees no longer apply

**State-cycle** — `rotate <var> through [<values>]` advances a state variable
through a list (touches no zone).

Card games use `peek` / `reveal` / `shuffle` / `deal` predominantly.
Stud Poker (see [games/seven-card-stud.md](games/seven-card-stud.md))
is the first game to exercise the full vocabulary in non-trivial ways.
Resource-using games (Catan and similar, when they enter scope) use
`move` with a resource noun as their primary verb.

## Built-in component sets

The component sets a game can name — the individuated content of its
zones (see [decisions.md](decisions.md), "Component sets: cards and
pieces"). A game names one directly in its `cards:` line (a card deck)
or `pieces:` line (a piece set) and does not compose or extend it in the
surface; each entry below shows the set's content, which lives in the
kernel `COMPONENT_SETS` registry. A **deck** is the card-flavored set, its two axes named
`suit` and `rank` (see also [decisions.md](decisions.md), "Deck
declaration"); these are the card entries:

- `standard52` = the 52-card Anglo-American deck.
  ```text
  { suits: { [S, H, D, C]: [2, 3, 4, 5, 6, 7, 8, 9, 10, J, Q, K, A] } }
  ```
  Used by Hearts, Getaway, Spades, Bridge, Seven-Card Stud, Cribbage,
  Oh Hell.

- `tichu56` = the standard 52 plus Tichu's four special cards.
  ```text
  { suits: { [S, H, D, C]: [2, 3, 4, 5, 6, 7, 8, 9, 10, J, Q, K, A] },
    specials: [Mahjong, Dog, Phoenix, Dragon] }
  ```
  Used by Tichu.

- `pinochle48` = double Pinochle deck, 6 ranks × 4 suits × 2 copies
  with 10 ranking above K.
  ```text
  { suits: { [S, H, D, C]: [9, J, Q, K, 10, A] }, copies_per_card: 2 }
  ```
  Used by Pinochle.

- `skat32` = 32-card German Skat deck, ace-ten order.
  ```text
  { suits: { [S, H, D, C]: [7, 8, 9, J, Q, K, 10, A] } }
  ```
  Used by Skat, Belote.

- `schnapsen20` = 20-card Schnapsen deck.
  ```text
  { suits: { [S, H, D, C]: [J, Q, K, 10, A] } }
  ```
  Used by Schnapsen.

- `tarot78` = 78-card Tarot deck.
  ```text
  { suits: { [S, H, D, C]: [1..10, J, Cavalier, Q, K], atouts: [1..21] },
    specials: [Excuse] }
  ```
  Used by French Tarot.

A **piece set** names its own two axes and carries none of the card
conventions:

- `xo_marks` = tic-tac-toe's nine marks: five X, four O. Axis `side`
  occupies a card's suit slot, axis `kind` its rank slot.
  ```text
  { side: [x, o], kind: [mark], copies: { x: 5, o: 4 } }
  ```
  Used by tic-tac-toe.

- `breakthrough_men` = breakthrough's thirty-two pawns: sixteen light,
  sixteen dark, all one kind. Same two-axis shape as `xo_marks`.
  ```text
  { side: [light, dark], kind: [man], copies: { light: 16, dark: 16 } }
  ```
  Used by breakthrough.

- `morris_men` = nine men's morris's eighteen men: nine white, nine black,
  all one kind. White is the first side, seat 0's. Same two-axis shape as
  `xo_marks`.
  ```text
  { side: [white, black], kind: [man], copies: { white: 9, black: 9 } }
  ```
  Used by nine-mens-morris.

- `hex_stones` = hex's stones, one per cell of the 11x11 board split by
  turn order: sixty-one black, sixty white, all one kind. Black is the
  first side, seat 0's. Same two-axis shape as `xo_marks`.
  ```text
  { side: [black, white], kind: [stone], copies: { black: 61, white: 60 } }
  ```
  Used by hex.

- `draughts_men` = English draughts' pieces: twelve men a side and a king
  for each, since every man may be crowned once. Red is the first side,
  seat 0's, as the WCDF's rules have Red move first. A game holds the
  kings in a pile of its own and crowns a man by two moves: the man off
  its square, a king from the pile onto it.
  ```text
  { side: [red, white], kind: [man, king],
    copies: { (red, man): 12, (red, king): 12, (white, man): 12, (white, king): 12 } }
  ```

Each entry captures a set's *composition* only. Card points
(`card_points { }`), ranking for play (`ranking:`), follow-suit
semantics, and trump status (`trump:`) are all per-game declarations
on a deck; a piece set carries none of them.

## Built-in boards

The spatial boards a game can name in its `board:` line (see
[decisions.md](decisions.md), "Boards and cells"). A game names a
[Board Family](glossary/board-family.md) with its integer arguments —
`board: grid(3, 3)` — or a fixed family by its bare name —
`board: morris9` — and the closed
`BOARDS` registry instantiates it into a fixed set of cells and the
topology the family declares over them: its lines, its adjacency, its
movement frame, each seat's borders. Unknown family, wrong arity, or
out-of-bounds arguments are rejected at resolve, and so is a board verb on
a family that does not declare what the verb reads.

- `grid(width, height)` = a rectangular board, `width` files (`a`, `b`,
  … from the left) by `height` ranks (`1`, `2`, … from the bottom),
  each argument in `1..16`. Cells are named file+rank, ordered row-major
  from `a1` (`a1 b1 c1 a2 …`); `lines(k)` returns every straight run of
  `k` consecutive cells along a row, a column, or either diagonal.
  `grid(3, 3)`'s `lines(3)` is the eight tic-tac-toe lines. A grid also
  carries the transfer data the class-1 verbs read: the three
  seat-relative forward **directions** `ahead`, `ahead_left`,
  `ahead_right` (its `dir` domain); the per-player **frame** (the second
  seat's is the first's 180-degree rotation); and the **regions**
  `home(player)` (the back two ranks) and `far_row(player)` (the opposite
  edge). A grid declares no adjacency, so `neighbors` is refused on it.
  Used by tic-tac-toe (placement only) and breakthrough (the full
  transfer set).

- `morris9` = the nine men's morris board: twenty-four points on three
  concentric squares, taking no arguments. Points are named in the WMD
  notation, the file letter from the left and the rank from the bottom,
  ordered row-major from `a1`:
  ```text
  a1 d1 g1 b2 d2 f2 c3 d3 e3 a4 b4 c4 e4 f4 g4 c5 d5 e5 b6 d6 f6 a7 d7 g7
  ```
  Its declared **adjacency** joins each square's corners and side
  midpoints around the square, and each side's midpoint to the next
  square's (`neighbors(c)` reads it):
  ```text
  outer:  a1-d1 d1-g1 g1-g4 g4-g7 g7-d7 d7-a7 a7-a4 a4-a1
  middle: b2-d2 d2-f2 f2-f4 f4-f6 f6-d6 d6-b6 b6-b4 b4-b2
  inner:  c3-d3 d3-e3 e3-e4 e4-e5 e5-d5 d5-c5 c5-c4 c4-c3
  spokes: d1-d2 d2-d3 g4-f4 f4-e4 d7-d6 d6-d5 a4-b4 b4-c4
  ```
  It answers `lines(3)` only: every straight run of three points along
  the adjacency within one file or one rank, which is the sixteen mills,
  each point in exactly two:
  ```text
  a1 d1 g1   b2 d2 f2   c3 d3 e3   a4 b4 c4   e4 f4 g4   c5 d5 e5
  b6 d6 f6   a7 d7 g7   a1 a4 a7   b2 b4 b6   c3 c4 c5   d1 d2 d3
  d5 d6 d7   e3 e4 e5   f2 f4 f6   g1 g4 g7
  ```
  It has no movement frame, so it mints no `dir` and answers none of
  `neighbor`, `has_step`, `is_diagonal`, `is_forward`, `home` and
  `far_row`; a move on
  it names its destination (`to : cell`) and tests `to in
  neighbors(from)`. Used by nine-mens-morris.

- `hex_rhombus(n)` = the Hex board: an n-by-n rhombus of hexagons, `n` in
  `1..16`. Cells are named and ordered as the grid's (`a1 b1 … a2 …`,
  file+rank, row-major from `a1`), the order OpenSpiel's `hex` numbers its
  actions in. Its declared **adjacency** joins each hexagon to the cells
  beside it along its rank, up and down its file, and along the up-left /
  down-right diagonal (`b1`-`a2`, never `a1`-`b2`), so an acute corner
  touches two cells, an obtuse corner three, an edge cell four and an
  interior cell six (`neighbors(c)` reads it). Its **borders** are each seat's two board
  edges: `near_edge(0)` is rank `1` and `far_edge(0)` rank `n`, seat 0
  joining bottom to top; `near_edge(1)` is file `a` and `far_edge(1)` the
  last file, seat 1 joining left to right; each corner hexagon is on both
  of its edges. It declares no lines and no movement frame, so it mints no
  `dir` and answers none of `lines`, `neighbor`, `has_step`,
  `is_diagonal`, `is_forward`, `home` and `far_row`; `grid`, `morris9` and
  `draughts` declare no borders and answer neither `near_edge` nor
  `far_edge`. Used by hex.

- `draughts(width, height)` = the board of the draughts family: the
  playable squares of a `width` by `height` board, `width` in `3..16` (a
  jump spans three files) and `height` in `7..16` (two three-rank homes
  with a rank between them). A square is playable when `height - rank +
  file` is odd, counting files from `0`, so the top-left corner never is:
  at 8x8 that is the thirty-two dark squares with `a1` a playing square at
  the first player's near left, as the WCDF's board has it, and on every
  size the squares OpenSpiel's `checkers` plays on. Cells are named as the
  grid's and ordered row-major from rank `1` (`a1 c1 e1 g1 b2 ...` at
  8x8). Its movement **frame** has four diagonal directions, `ahead_left`,
  `ahead_right`, `back_left` and `back_right` (its `dir` domain), the
  second seat's the first's 180-degree rotation, so a step from a cell
  lands on a cell or off the board; `is_forward` is true of the two
  `ahead_*` members and `is_diagonal` of all four. Its **regions** are
  `home(player)`, the playable squares of the back three ranks (twelve a
  side at 8x8), and `far_row(player)`, the playable squares of the far
  rank (the king-row). It declares no lines and no adjacency, so it
  answers none of `lines`, `neighbors` and `connected`.

A board mints the position domain `cell` (its cells, on the
declared-position substrate) and, where its family has a movement
frame, the direction domain `dir` (its directions). See
[decisions.md](decisions.md), "Boards and cells".

## Built-in state

Game state variables provided by the language with conventional
defaults. A game opts in by referencing the name; if no reference,
the variable is not allocated.

- `dealer : Player = initial_dealer` — the rotating dealer. Present
  in any game that names a dealer in setup or references `dealer`
  in its body. Initial value comes from the runtime-supplied
  `initial_dealer` (typically resolved by a low-cut, coin flip, or
  similar at game start). Rotation is per-game: `dealer := dealer.left`
  in multi-player clockwise games (Spades, Pinochle, Bridge, Stud,
  Cribbage), `dealer := other player` in two-player games
  (Schnapsen, Cribbage). Hearts and Getaway don't reference
  `dealer` and pay no cost for the state slot.

- **Turn-order start.** The initial position of turn order is
  runtime-supplied, the same way `initial_dealer` is. Dealing games
  name the opener via `dealer` (`dealer.left`); games that derive it
  from a game rule compute it (Hearts/Getaway via the holder of a
  specific card, Stud via the lowest door card); a game with no
  in-rules opener (Coup) relies directly on the runtime seed.
  Pre-game randomization (low-cut, coin-flip, "winner of the last
  game") is the runtime's concern, not the rules engine's. A dedicated
  first-player syntax is deferred — see issue #120.

## Native functions

Standard helpers available across games. A function below (or a game-local
primitive in the same shape) that reads live zones or state does so by the
game's declared names — a coupling that is declared in one of two places,
and which one is the game's own choice:

- A game that writes a `primitives { }` block declares each primitive's
  reads there, beside its typed signature (decisions.md's design note,
  `design-notes/primitive-sidecars.md` §2). The declaration and the zone
  then live in one file, so renaming either moves both. The block's presence
  also scopes what the game may CALL to what it DECLARES, plus the Builtins
  (see [Primitives Block](glossary/primitives-block.md)). Declaring is what
  admits a name, not which game the name came from: any game may declare
  `pot_share` and call it, and a game that declares no `pot_share` cannot call
  one — the refusal says so and names declaring it as the remedy.
- The slots a block cannot name — a `round`'s climb queries and auction
  outcomes — are coupled to the `PRIMITIVE_READS` registry
  (`cardlang/runtime/reads.py`), which declares the same names on their
  behalf and is reached through the same typed accessors:
  `tests/test_primitive_reads.py` pins those declarations against the game
  file's actual zone/state declarations and against each module's source, so
  renaming either side fails a static test rather than key-erroring
  mid-playout.

- `best_five_card_hand(cards: Set<Card>) → HandRank` — given a set of
  cards (typically 7 for Stud, 5 for draw poker, 2+5 community for
  Hold'em), returns the best 5-card poker hand as a `HandRank`
  value. A Builtin because every poker variant needs it; the
  implementation is standard and not game-specific.
- `player_holding(card) → Player` — returns the player whose hand
  contains the named card. Asking for a card in nobody's hand is a
  game-logic error and fails loudly at the call (every corpus use runs
  right after a full deal, when the card is guaranteed held — a silent
  absence value here would surface later as an unrelated failure).
  Used by Hearts (`player_holding(2 of clubs)`), Getaway
  (`player_holding(ace of spades)`).
- `team_of(player) → Team` — derived from the game's `teams`
  declaration; returns the team containing the given player. Used
  in Spades, Pinochle, Bridge, anywhere team-of-trick-winner
  matters.
- `rank_value(card: Card) → Integer` — the card's rank strength under the
  game's `ranking:` declaration (higher = stronger; `rs.rank_index`), deck-
  agnostic. Used by Pinochle's `MustHeadTrick`/`MustOverTrump` rules to find
  the highest card of a suit played so far in the trick.
- `suit_value(suit: Suit) → Integer` — the suit's strength under the game's
  `suit ranking:` declaration, the weakest listed suit 0. A card's suit is
  `card.suit`, so a card is ranked by `suit_value(card.suit)`. Calling it in a
  game that declares no `suit ranking:` is a resolve error. Used by Skat and
  Doppelkopf (the jacks' and queens' order inside the trump band), Bridge (the
  bid ladder's strains, below no-trump) and the `stud` library (the suit
  tie-break).
- `card_points(card: Card) → Integer` — the card's points, which the game
  answers itself: a Kernel Definition Contract, not a Builtin (decisions.md
  "Scoring has no constructs of its own"). The `card_points { }` table answers
  it with listed ranks verbatim and unlisted ranks at the `else:` row's value
  or 0 without one; a game whose points vary by more than rank writes
  `function card_points(c : Card) = …` instead. Calling it in a game that
  answers none is a resolve error (the points have one source). Used by
  Pinochle (`trick_score[...] += sum of card_points(card) over cards in
  trick_pile`), Schnapsen (`points_taken[w] += sum of card_points(card) over
  cards in trick_pile`), Skat (the declarer's points: a `sum of … over cards
  in captured[declarer]` plus the skat), Gin (deadwood counts), Cribbage (the
  pegging count), Tichu (captured piles), French Tarot (composed with its
  inline bout layer), and Canasta (meld and hand sums).
- `top_of(zone) → Card` / `bottom_of(zone) → Card` — the card at an ordered
  collection's two ends (top = the sequence end, the most recent arrival;
  bottom = the front — decisions.md "Position domains and positional zones",
  sequence orientation). A loud runtime error on an empty collection: guard
  the read (`Z is not empty`). Used throughout Klondike and FreeCell (build
  targets, foundation progression, the moving run's split rank).
- `highest_trump_or_led_suit(zone, trump: Suit?) → Player` — the standard
  trump-game trick winner, computed over the zone's Arrival Record
  (decisions.md "Knowledge, visibility, and the projection model" — The
  Arrival Record): the plays are the recorded (actor, card) arrivals in play
  order, the led suit is the first arrival's, the strengths the game's
  `ranking:`. The same winner concept the trick form's `winner` clause names
  bare, made callable for a hand-rolled trick (Schnapsen). The pile argument
  must be a static reference to a zone whose type projects identity to every
  observer — checked at resolve, because a concealed pile's provenance is no
  observer's to compute a winner from. Loud runtime errors on an empty pile,
  or on a pile holding any card no seat played (an engine deal).
- `is_trump(card) → Boolean` / `follow_class(card) → Suit?` /
  `card_strength(card) → Integer` — the game's Trick Order, which it answers
  itself: three Kernel Definition Contracts, not Builtins (decisions.md "Trick
  Order"): is the card a trump, what class does it follow as, how strong is
  it within that class. A game answers them by writing the functions;
  `follow_class` and `card_strength` default to the
  printed suit and `rank_value`. Available only in a game that answers
  `is_trump`, and refused in one that does not.
- `highest_by_trick_order(zone) → Player` — the Trick Order's winner over a
  public pile's Arrival Record, the call-form twin of the `winner` slot's
  bare name: the strongest trump if any, else the strongest card of the
  Effective Lead's class, First of Equals on a tie. Over an incomplete trick
  it answers the winner SO FAR, which is designed surface. Same static pile
  rule as `highest_trump_or_led_suit`; loud runtime errors on an empty pile,
  a pile no seat played to, and a pile in which no card can win (every
  arrival class-less and none a trump). Used by Doppelkopf.
- `follows_lead(card, zone) → Boolean` — whether the card follows what the
  pile has been led: the winner's own candidate test, made callable so a
  follow filter reads ONE definition of the led class. On a pile with nothing
  led it is the value `false`, so a leader's filter is written
  `if any card in hand[p] where follows_lead(card, pile) then
  follows_lead(c, pile) else true` — the shape that also gives "void in the
  led class, anything goes". Used by Doppelkopf's `follow_ok`.
- `lines(k) → Collection<Line>` — the board's straight lines of exactly `k`
  cells: on a grid every run of `k` consecutive cells along a row, a column,
  or either diagonal, on `morris9` the sixteen mills (decisions.md "Boards
  and cells"), for the `any line in lines(k) where …` register. A resolve
  error in a game with no `board:`, and for a literal `k` the board does not
  declare. Used by tic-tac-toe (`lines(3)`, the eight winning lines) and
  nine-mens-morris (`lines(3)`, the sixteen mills).
- `neighbors(c) → Collection<Cell>` — the cells the board's declared
  adjacency joins to `c`, in board order, for the membership form `to in
  neighbors(from)`. Answered by `morris9` and `hex_rhombus`; refused on a
  grid, which declares no adjacency. Used by nine-mens-morris.
- `connected(from, to, via) → Boolean` — whether some cell of `from`
  reaches some cell of `to` along the board's declared adjacency with every
  cell of the path, both ends included, in `via`; each argument a
  `Collection<Cell>` (a Region Verb, a `[...]` list of cells, the Set Form
  `cells where …`, or its collection twin `cells in <collection> where …`).
  It expands each cell at most once and reads nothing but
  the adjacency and its arguments (decisions.md "Boards and cells").
  Answered by `morris9` and `hex_rhombus`; refused on a grid or a draughts
  board, which declare no adjacency. Used by hex.
- `neighbor(from, along, player) → Cell` — the cell one step along direction
  `along` in `player`'s frame. Total by contract: an off-board step is guarded
  by `has_step`, not returned (decisions.md "Boards and cells", transfer).
- `has_step(from, along, player) → Boolean` — whether that step stays on the
  board (the guard that gates `neighbor`).
- `is_diagonal(along) → Boolean` — whether a step along `along` changes file
  (a grid's capturing directions).
- `is_forward(along) -> Boolean` - whether a step along `along` advances
  toward the far rank: a draughts man's two directions, and every grid
  direction.
- `home(player) -> Collection<Cell>` - a player's back ranks, two on a grid
  and three on a draughts board (its setup region).
- `far_row(player) → Collection<Cell>` — the far edge of `player`'s frame (its
  reach-to-win goal).
  These board helpers read the board's movement frame (a resolve error
  in a boardless game, like `lines`, and on a board with no frame, like
  `morris9`). Used by breakthrough.

Cribbage's pegging and show scoring, plus the pegging count's card provenance,
are the game-local primitives below, reading `cardlang/runtime/cribbage.py` —
game-local like Stud's `pot_share`, which is the designed shape for what the
language cannot yet say (the per-card pegging value is the game's own
`card_points { }` clause, distinct from its *ranking*, which orders cards for
comparisons):

- `peg_pair_points() → Integer` — pair points (2/6/12 for a two/three/four-of-a-
  kind streak) at the tail of the live `play_pile` count.
- `peg_run_points() → Integer` — run points (the length of the longest run of
  three or more ending at the tail) of the live `play_pile` count.
- `peg_origin_of(card: Card) → Player` — which player played a given live
  `play_pile` card, decoded from the `seq_bits`/`seq_len` play-order state; routes
  each sub-round's cards into `played[dealer]` / `played[nondealer]` at the close.

Schnapsen carries no game-local primitive: its two-card trick resolves
through the engine-core `highest_trump_or_led_suit` call (above) over the
trick pile's Arrival Record, and the playout harness derives its trick facts
from observation events.

Skat's contract machinery is the game-local primitives below, reading
`cardlang/runtime/skat.py`; follow legality and the trick winner are the
game's declared Trick Order rather than primitives. `skat_matadors` reads the
declared contract (`is_grand` / `is_null` / `trump_suit`) from state:

- `skat_next_bid(value: Integer) → Integer` — the next reachable Reizen game
  value above `value`, or 0 when the ladder is exhausted (the `bid` guard
  reads 0 as "the speaker cannot raise").
- `skat_bid_at(rung: Integer) → Integer` — the Reizen game value at `rung`,
  counted from 1 (0 at rung 0, no bid); a rung past the top is refused at
  play time.
- `skat_matadors(p: Player) → Integer` — the with/without run from the club
  Jack down the trump order, over `p`'s hand plus the skat. (The overbid
  rule's loss base — the smallest multiple of the base covering the bid —
  is not a primitive: the game text writes it as
  `base * (working_bid divided by base rounded up)`.)

500's contract machinery is the game-local primitives below, reading
`cardlang/runtime/five_hundred.py` — all of them pure functions of their
arguments. The contract's ORDER is not among them: the joker, the two bowers
and the no-trump family's suitless joker are the game's declared Trick Order
(decisions.md "Trick Order"), whose rows read `trump_suit` and `joker_suit`
off game state, so follow legality is `follows_lead` and the winner is
`highest_by_trick_order`. The two rules that are not facts about the order —
the misère holder of the un-nominated joker who is void and must play it, and
the lead restriction that holds an un-nominated joker back until its holder's
last card — are the game file's own `function`s.

- `five_hundred_next_bid(standing: Integer, strain: Suit?) → Integer` — the
  cheapest rung in the strain that beats the standing contract ordinal on
  the 27-rung ladder (misère above the sevens, open misère between 10♦ and
  10♥), or 0 when none exists — also 0 for the deck-derived "joker"
  pseudo-strain, which is never biddable.
- `five_hundred_bid_value(rank: Integer) → Integer` — the ordinal's score
  value (the Pagat table; misère 250, open misère 500); off-ladder ordinals
  refuse loudly.
- `five_hundred_bid_level(rank: Integer) → Integer` — a suit/no-trump
  ordinal's trick target (6..10); the misères have none and refuse.

Tichu's game-local primitives read `cardlang/runtime/tichu.py` (the
combination engine itself stays `cardlang/runtime/tichu_combinations.py`);
the team and finishing lookups are the game's own `function`s and state
reads in `tichu.cardlang`:

- `tichu_lead_options` / `tichu_follows` — the climb `round`'s queries: every
  combination a hand can lead at every suit choice (plus the Phoenix and Dog
  lead singles, the Dog marked `ends_trick`, the Mahjong's plays opening the
  wish), and the follows that beat the standing play (same kind and length
  and higher, a bomb over anything it outranks, the Phoenix's single
  answer) — with the plays a standing wish compels marked.
- `tichu_wish_after_trick() → Integer` — the wish still in force once the
  completed trick is folded in (the rank value, or 0), read off the round's
  terminal state; the game carries it to the next trick in `wish`.
- `tichu_dragon_won() → Boolean` — the completed trick's standing play was
  the lone Dragon, read off the round's terminal state like the `state`
  pronoun.

(The per-card points — K/10 = 10, 5 = 5, Dragon +25, Phoenix −25, 100 per
hand — are the game's own `card_points { }` clause, and the post-trick
leader advance is the ring search, `the first player from leader where
hand[player] is not empty`.)

Coup carries no module at all: every window response, claim, and target is a
chooser decision in the DSL body (see the Mechanics entry), the next-in-game
seat scan is the ring search (decisions.md "Player-collection queries"), and
the playout harness derives the conservation totals and the finals from the
terminal world and the observation stream (tests/playout_trace.py).

French Tarot's trick play over its non-uniform 78-card deck
([decisions.md](decisions.md) "Deck declaration") is all the language's:
the atouts banded above every plain card and the class-less Excuse that
never wins are the game's three Trick Order functions, the Excuse's exemption
from the demand cascade is its `ExcuseIsExempt` rule (see "Rules" above),
and the winner is `highest_by_trick_order`. What stays game-local, reading
`cardlang/runtime/tarot.py`, is the post-trick Excuse routing's aim and the
settlement the `ranking:`/`card_points` general machinery can't express.
The per-card points are the game's own
`card_points { K: 9  Q: 7  C: 5  J: 3  else: 1 }` composed with its inline
bout layer (`if is_bout(card) then 9 else card_points(card)` — doubled
integer units, the 78 cards summing to 182; a rank-keyed table cannot carry
the petit, whose rank "1" is 9 in atouts and 1 in the plain suits):

- `tarot_excuse_player() → Player?` — which player (if any) played the Excuse
  in the trick that just completed, read off the round's exposed terminal
  state (`state.played`) the same way the `state` pronoun is.
- `tarot_per_opp(pb: Integer) → Integer` — the zero-sum per-opponent
  settlement amount: the bouts-conditional threshold ({3 bouts: 36, 2: 41, 1:
  51, 0: 56} doubled points), the taker's doubled card points (`captured` and
  `discard`, plus the chien's at Garde sans le chien — the chien is never
  moved there, so it counts where it sits), the petit-au-bout adjustment
  `pb`, and the bid multiplier.

Belote's trick order — the within-trump reorder J > 9 > A > 10 > K > Q > 8 > 7
over the plain-suit `ranking: ace-ten` — is the game's `is_trump` and
`card_strength`, so the winner, the head/over-trump demands and the team-relative gate
are all the language's. What stays game-local is the Belote-Rebelote window's
aim and the declaration combinations, reading
`cardlang/runtime/belote.py`:

- `belote_royal_player() → Player?` — who played a trump King or Queen in
  the trick that just completed (a pure read of public facts), aiming the
  Belote-Rebelote window's `offer`.
- `belote_best_is(p: Player, class: Integer, rank: Rank, trump: Boolean) →
  Boolean` — the declaration moves' guard: the stated combination is the
  hand's best, exactly (no false, weaker, or absent declarations).
- `belote_decl_points(p)` / `belote_decl_class(p)` / `belote_decl_height(p)`
  / `belote_decl_trump(p)` — the best combination's points, class, height,
  and trump flag (the scoring bookkeeping behind the announced content).
- `belote_decl_size(p: Player) → Integer`, `belote_decl_slot(p: Player,
  k: Integer, card: Card) → Boolean` — the per-card enumeration of the best
  combination, walked by the entitled side's showing (`reveal one card from
  hand[p] where belote_decl_slot(p, show_k, card)`).

`Card.__str__`'s rendering (used by observation logs and `to_string` in the
OpenSpiel encoding) maps atouts to `★` and the Excuse to `☆` alongside the
four standard suit glyphs, falling back to `:<suit>` for any other suit — so a
future non-French-suited deck renders without crashing.

More will be added as games surface common helpers.
