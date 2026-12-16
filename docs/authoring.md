# Writing a game

The path from an empty file to a game you can play and hand to OpenSpiel.

This is for someone describing a card game. Adding a game to the corpus is a
further step with its own obligations —
[maintaining.md](maintaining.md), "When the corpus changes" — and the tool
itself is [implementation.md](implementation.md) and
[building.md](building.md). Nothing below requires either.

## What a game file is

A game file is one `game { }` declaration plus the definitions that support it
— Move Types, functions, rules — in plain text. It needs no particular
directory: the front end takes a path, so a file you keep anywhere is a game
the checker and the playout driver both read.

Inside the braces a game names its seats, the bound on its length, the
Component Set it deals from, the zones its cards live in, the state variables
it keeps, the phases it runs, and how it is won. That is a complete game:

```cardlang
game HighCard {

  players: 2
  max_length: 20

  cards: standard52
  ranking: aces high

  zones {
    deck          : Deck
    hand[player]  : Hand<player>
    shown[player] : PublicHand<player>
  }

  state {
    score[player] : Integer = 0
  }

  phase deal {
    shuffle deck
    for each player p: deal 2 cards from deck to hand[p]
  }

  phase showdown {
    each player simultaneously:
      move chosen 1 card from hand[player] to shown[player]

    let a = sum of rank_value(card) over cards in shown[0]
    let b = sum of rank_value(card) over cards in shown[1]
    if a > b { score[0] += 1 } else { score[1] += 1 }
  }

  winner: highest score
}
```

Every construct in it is spelled the same way somewhere in `docs/games/`: the
sealed simultaneous commit is Goofspiel's, the per-seat deal is Kuhn Poker's.
Reading two or three corpus games beside your own is the quickest way to find
the spelling of something you can picture but cannot name — those files are
worked examples for exactly that, and each is complete enough to play from
cold.

Each clause is owned elsewhere:

- `players:`, `direction:` — the seats and the turn direction
  ([model.md](model.md)).
- `max_length:` — a declared contract on how long a game may run, not a hint
  ([decisions.md](decisions.md), "Game length as a declared contract").
- `cards:` — the Component Set
  ([library.md](library.md), "Built-in component sets").
- `ranking:` — the deck's context-free rank order ([decisions.md](decisions.md),
  "The `ranking:` declaration: enumeration or convention").
- `suit ranking:` — the game's Suit Ranking, strongest first, read by
  `suit_value(s)` ([decisions.md](decisions.md), "The `suit ranking:`
  declaration").
- `zones { }` — the clause that decides what each seat sees; see below.
- `state { }` — the state variables, lexically scoped
  ([decisions.md](decisions.md), "State scoping (lexical)").
- `phase` — the sequential program, phases running in declaration order
  ([model.md](model.md)).
- `winner:` / `loser:` — the game result ([decisions.md](decisions.md),
  "Game result: `winner:` and `loser:`").

## The loop: check, play, read the information state

Check the file. The checker is silent on success and exits non-zero on
failure:

```console
$ cardlang check high-card.cardlang
```

Then take a seat and play it, naming who plays the other seats. `play` shows
you what your seat knows and a menu of what you can pick, and you answer with a
number:

```console
$ cardlang play high-card.cardlang --seed 3 --save game.json --vs all=random
HighCard: you are P0, seed 3
P1: random (picks uniformly at random)
saving to game.json before each of your picks

HighCard, as P0 sees it
your turn to choose

zones
  deck      48 cards
  hand[0]   2♦ 4♥
  hand[1]   2 cards
  shown[0]  empty
  shown[1]  empty

state variables
  score  {0:0,1:0}

observation log
  1  moved from deck (2 cards) to hand[0] (2♦ 4♥)
  2  moved from deck (2 cards) to hand[1] (2 cards)

choose 1 of 2
  1  2♦   2  4♥
your pick (1 to 2), or u to take back your last pick, ? to show the whole table, q to leave the table: 2

the game is over
...
  returns      P0 0, P1 1
  best return  P1
u to take back your last pick, ? to show the whole table, q to leave the table: q

you left the table
the game is saved in game.json; to go on with it:
    cardlang play high-card.cardlang --resume game.json
```

`u` takes back your last pick: the game is played again up to it, and you are
asked where you made it. `?` shows the whole table, since a decision shows only
the latest lines of the observation log. `--seat` chooses your seat, seat 0
unless named, and `--seed` fixes the deal and the other seats' picks, so a game
repeats. The menu names each pick the way the OpenSpiel adapter does, so what
you play through is what an agent trained on the game plays through.

`--vs WHO=OPPONENT` names who plays a seat you do not take, one item per
`--vs`. `--vs all=random` seats one opponent at every other seat, `--vs 1=first
--vs 2=random --vs 3=random` names each seat, and `--vs 1=first --vs
rest=random` names one and fills the rest. There is no default: a game with
other seats and no `--vs` is refused before it is dealt, and the refusal names
the seats, shows a command that seats them, and lists every opponent, as
`cardlang play --help` does. `ranked` is the one that plays: it orders its
cards by your `ranking:`, takes a trick with the cheapest card that takes it
where your `winner:` clause wants the score high and sheds where it wants it
low, and answers a numbered choice near the strength of the hand it holds. At
an offer it declines any move you marked `wager` or `concession` (a row under
the move's name; decisions.md, "A move type's stake") whenever a plain move is
on offer beside it, and draws among the rest; the header says which opponent is
at which seat. An opponent that always takes the first pick
repeats itself, so a table where every seat does, you included, can play a game
to its `max_length`. The game ends there, scored by its Stop Result (a tie
unless it declares `at max_length: as it stands` or a ranking), and the
session says the table played it to its bound ([decisions.md](decisions.md), "Game length as a
declared contract"). Under `cardlang demo` the same stop exits 1 and leads the
summary: uniform-random play is not meant to come near the bound, so if it does,
raise the bound or find the loop that should have ended.

`--save` keeps the game in a file before each of your picks and when you leave,
and `--resume` goes on with it at the decision you left, against the opponents
it was played with; a `--vs` beside it that names others is refused. `--save` replaces a
file only when it holds a saved game, so a slip that names your game file is
refused. A saved game names the game it was played in, so resuming it against
another game, or against this one after an edit to its rules or to a library it
uses, is refused rather than replayed.

`demo` plays one uniform-random self-play instead, and can show a seat's view
at the end:

```console
$ cardlang demo high-card.cardlang --seed 3 --info-state 1
HighCard — 2 seats, uniform-random self-play
  returns      P0 0, P1 1
  best return  P1
  decisions    2
  seed         3

information state, seat 1, at the terminal position:
P1|deck=#48;hand[0]=#1;hand[1]=[5♣];shown[0]=[4♥];shown[1]=[8♦]|state:score={0:0,1:1}|obs:('move', 'deck', 2, 'hand[0]', 2);('move', 'deck', 2, 'hand[1]', ('5♣', '8♦'));('asked', 'showdown', 'simultaneous', 1, None);('chose', '8♦');('move', 'hand[0]', 1, 'shown[0]', ('4♥',));('move', 'hand[1]', ('8♦',), 'shown[1]', ('8♦',))
```

Omitting `--seed` draws one and reports it, so any run repeats. `cardlang
<file>` with no command named reads as `check`, and `python -m cardlang` runs
the same front end straight from a source tree.

`--info-state` needs the game to have asked someone to choose: a game that
reaches its end with no decision in it prints the summary, then refuses the
seat's view because the engine exposes no world to project from (issue #555).
An early skeleton often has no decision yet, and that refusal is what it looks
like.

The view above is the terminal position — the one `--info-state` gives on its
own. A zone the hand empties on the way — a poker hand's hole cards, mucked at
showdown — reads empty there, and what the seat saw of it survives in the
observation log alone. `--at` asks for the seat's view at a decision instead,
the position just before that choice is made, where the cards are still where
the hand left them. `--decisions` numbers the decisions so you know which one
to name:

```console
$ cardlang demo high-card.cardlang --seed 3 --decisions
HighCard — 2 seats, uniform-random self-play
  returns      P0 0, P1 1
  best return  P1
  decisions    2
  seed         3

2 decisions; --at takes 0..1
  0  P0 chooses 1 of 2: 2♦, 4♥
  1  P1 chooses 1 of 2: 5♣, 8♦

$ cardlang demo high-card.cardlang --seed 3 --info-state 1 --at 0
...
information state, seat 1, at decision 0 (P0 chooses 1 of 2: 2♦, 4♥):
P1|deck=#48;hand[0]=#2;hand[1]=[5♣,8♦];shown[0]=[];shown[1]=[]|state:score={0:0,1:0}|obs:('move', 'deck', 2, 'hand[0]', 2);('move', 'deck', 2, 'hand[1]', ('5♣', '8♦'))
```

Seat 1 holds both its cards there and the opponent's are a count, because
nobody has committed yet. The seat `--info-state` names need not be the one
deciding — asking what the opponent knows at *your* decision is the question a
bluff turns on.

The numbered list is your view of the playout, never a seat's: it names the
candidates the engine offered, and at another seat's decision that is
information no seat may hold. Only what `--info-state` and `--view` print is a
seat's view.

The information state is built for OpenSpiel to key on, and it reads that way.
`--view` prints the same view laid out for a person to read: each zone as the
seat sees it, with its cards in the game's own order, then the public state
variables, then the whole observation log, one line per event. It takes a seat
the way `--info-state` does, pairs with `--at` the same way, and the two flags
can be given together:

```console
$ cardlang demo high-card.cardlang --seed 3 --view 1 --at 1
...
view, seat 1, at decision 1 (P1 chooses 1 of 2: 5♣, 8♦):
HighCard, as P1 sees it
your turn to choose

zones
  deck      48 cards
  hand[0]   2 cards
  hand[1]   5♣ 8♦
  shown[0]  empty
  shown[1]  empty

state variables
  score  {0:0,1:0}

observation log
  1  moved from deck (2 cards) to hand[0] (2 cards)
  2  moved from deck (2 cards) to hand[1] (5♣ 8♦)
```

Both flags render one derivation of the seat's knowledge, so they never
disagree about it. "your turn to choose" appears when the decision is the
seat's own. When it is another seat's, the only place that says so is the
header line above the view, which is your view of the playout, not the seat's.
The log names zones and cards exactly as its events do: `hand[0]` rather than a
player, and brackets for cards chosen together, as in `you chose [8♦]`.

A decision is one choice made — one card, one bid, one bet — which is what
`--at` numbers, what the summary's `decisions` line counts, and what
`max_length` bounds
([decisions.md](decisions.md), "Game length as a declared contract"). Asking
for several cards at once does not make one decision of them: Hearts'
three-card pass is three, each offering what the ones before it left, and
`--at` reaches every one.

pyspiel derives a seat's view the same way, on a game loaded through the
adapter (below): `state.information_state_string(seat)` answers at any
decision node and for any seat, and is empty at the chance root and at the
terminal node. Decision N there is decision N here, and the two render the
same information state of it: the same zones, the same state variables — a
phase's own among them, every one in scope where the seat is asked — and the
same log.

The last line is the point of the language. It is the seat's **information
state** — the per-seat artifact OpenSpiel consumes; the information set is the
equivalence class it induces, and the two are not interchangeable. It has
three segments:

- **Zones, as seat 1 sees them.** `hand[1]=[5♣]` is that seat's own remaining
  card by identity. `hand[0]=#1` is the opponent's, a bare count. `deck=#48`
  likewise. `shown[0]` and `shown[1]` are public to everyone.
- **State variables**, which are public in full to every seat.
- **The observation log**: what this seat saw happen. Its own deal arrives as
  identities, `('move', 'deck', 2, 'hand[1]', ('5♣', '8♦'))`; the opponent's
  arrives as a count, `('move', 'deck', 2, 'hand[0]', 2)`.

No observation rule produced any of that. The `zones { }` block did — the
declared zone types carry the per-observer Projections, and the information
state is derived from them plus the events the moves emit. That derivation is
the reason the language exists rather than hand-writing each game against
OpenSpiel (`CLAUDE.md`, "OpenSpiel is the target, and deriving information
sets is the hard part"), and it is what the next section is really about.

One asymmetry to hold onto, because nothing warns about it: **hidden
information lives only in zones.** A state variable is public by construction,
so a concealed bid modelled as a state variable leaks, and the checker says
nothing — model it as zone contents instead
([decisions.md](decisions.md), "Hidden information lives only in zones; state is public").

## Zones and visibility

Each entry in `zones { }` gives a zone a **zone type**, and the zone type
carries the per-observer Projection. That single choice is what the paragraph
above derives everything from. Indexing a zone by `[player]` makes it a zone
family, one instance per seat, and the index is the observer the owner-keyed
types project to.

The closed set of zone types, each shown with the Projection it encodes, is
the table in [library.md](library.md), "Library zone types". Read it before
writing the block; picking from it is usually a ten-second decision once you
can say who is meant to see what. `Hand<player>` is identity to its owner and a
count to everyone else; `PublicHand<player>` is owned but visible to all;
`HiddenPile<player>` is a resting pile its owner conceals; `Muck` is trivial to
everyone, its contents invisible going forward while whatever was already
observed of those cards still stands.

A wrong choice here is not a crash and not a diagnostic — it is a different
game, one that runs and proves things about the wrong information sets. This
is the clause to check twice. The model beneath it, and what the projection
vocabulary means, is [decisions.md](decisions.md),
"Knowledge, visibility, and the projection model"; the declaration side alone
is [decisions.md](decisions.md), "Per-observer visibility on zones".

## Decisions and moves

A game elicits a decision in one of a few ways, and which one you want follows
from what is being decided:

- **Which move** — `offer to <player> one of [move_a, move_b]`, a declared
  Offering of Move Types, each with its own parameters, `when:` guard and
  effect (below).
- **A structured interaction** — trick play is a `round` form, the kernel
  construct ([decisions.md](decisions.md),
  "Interactive decisions: a kernel and an in-DSL standard library"), and a
  game whose cards do not follow their printed suits states its own Trick
  Order (below); an
  auction, a betting street or a poll is a `turns` ring whose body is an
  `offer` ([decisions.md](decisions.md), "The `turns` form" and
  "Auctions, polls and betting rings are `turns` plus `offer`").
- **An integer** — `choose integer in 0 .. 13`, optionally capped or excluding
  one value ([decisions.md](decisions.md), "`choose` as expression"). Integer
  decisions only: a choice of a seat, a rank, a suit or a card is a Move
  Type's parameters, below.
- **Which cards** — a transfer with a `chosen` selection, the vocabulary and
  its `where` filter being [decisions.md](decisions.md),
  "The operation vocabulary".

A single-actor stretch runs inside `as <player> { }`
([decisions.md](decisions.md), "Single-actor decisions: the `as` block").

**A Move Type can take parameters, and its offer is every legal combination
of them, as one decision.** Each parameter's type is a parameter domain:
`Player`, `Rank`, `Suit`, `Suit?` or `Card`. The `when:` guard reads the
parameters like any other name, and an `offer` presents the cross-product of
the parameter domains that the guard lets through as one menu, one pick,
never a Move Type first and its arguments after. "Give another seat
every card of a suit you hold" is one move type:

```cardlang
game HotSuit {

  players: 3
  max_length: 200

  cards: standard52
  ranking: aces high

  zones {
    deck         : Deck
    hand[player] : Hand<player>
  }

  state {
    score[player] : Integer = 0
  }

  phase play {
    shuffle deck
    deal 4 cards from deck to each hand
    turns t from 0 over all players until deck is empty {
      offer to t one of [pass_suit]
    }
  }

  winner: highest score
}

move_type pass_suit(target : Player, suit : Suit) {
  when: target is not actor and (any card in hand[actor] where card.suit is suit)
  effect {
    score[actor] += number of cards in hand[actor] where card.suit is suit
    move all cards from hand[actor] where card.suit is suit to hand[target]
    draw 1 card from deck to hand[actor]
  }
}
```

At the first decision of this deal P0 holds no diamonds, so the offer is
each other seat crossed with each suit P0 holds:

```console
$ cardlang demo hot-suit.cardlang --seed 0 --decisions
...
   0  P0 chooses 1 of 6: pass_suit(1,clubs), pass_suit(1,hearts), pass_suit(1,spades), pass_suit(2,clubs), pass_suit(2,hearts), pass_suit(2,spades)
```

`Player` ranges over the seats, `Rank` over the game's `ranking:`, `Suit?`
over the four suits and `none`, and `Card` over the acting seat's hand zone;
a `Card` parameter is its Move Type's only one. The corpus has each:
`steal(target : Player)` in `docs/games/coup.cardlang`,
`submit_bid(strain : Suit?)` in `docs/games/bridge.cardlang`, and
`play_card(c : Card)` in `docs/games/schnapsen.cardlang`. The parameter
domains and how the offer becomes OpenSpiel actions are
[decisions.md](decisions.md), "Declared parameter domains".

**A trick can follow the game's own Trick Order rather than the printed
suits.** A trick round names its trump suit, if it has one, in a `trump`
clause, and a card follows by its printed suit. Where a card's part in the
trick is not its printed suit, a queen that is a trump whatever suit it is
printed in or a card that follows no suit at all, the game states its
[Trick Order](glossary/trick-order.md) as three functions:
`is_trump(card)`; `follow_class(card)`, the class a card follows as, its
printed suit unless the game answers otherwise; and `card_strength(card)`,
higher beating lower, `rank_value(card)` unless the game answers otherwise.
The trick round then names `winner highest_by_trick_order` in place of its
`trump` clause and winner, since a game with a Trick Order may name no other
trump or winner on a trick round. The standard
library's `MustFollowSuit` still reads the printed suit, so such a game
writes its own follow `rule` over `follows_lead(card, trick_pile)`, the
winner's own test of whether a card follows the lead. The answers are facts
about a card that every seat can derive, so they read only the game's own
`state { }` block: a trump suit kept in a phase's `state { }` block is
refused, and the refusal says where to declare it. Here the queens and the
diamonds are trumps:

```cardlang
game QueensTrump {

  players: 4
  max_length: 100

  cards: standard52
  ranking: aces high

  zones {
    deck         : Deck
    hand[player] : Hand<player>
    trick_pile   : TrickPile
    won[player]  : PlayerPile<player>
  }

  state {
    tricks[player] : Integer = 0
  }

  phase play {
    active_rules: [MustFollowClass]
    legal_moves:  [play_to_trick]
    state {
      leader : Player = 0
    }

    shuffle deck
    deal 13 cards from deck to each hand
    repeat until (all players where hand[player] is empty) {
      round play_to_trick from leader over all players source hand into trick_pile
            winner highest_by_trick_order
      move all cards from trick_pile to won[winner]
      tricks[winner] += 1
      leader := winner
    }
  }

  winner: highest tricks
}

function is_trump(card : Card) = card.rank is Q or card.suit is diamonds
function card_strength(card : Card) = if card.rank is Q then 100 else rank_value(card)

rule MustFollowClass {
  constrains: play_to_trick
  applies_when: state.led_suit is not none
  demands: cards in hand where follows_lead(card, trick_pile)
  if_impossible: hand
}
```

The queen of clubs is a trump, so it does not follow a club lead: a seat
holding it and another club must play a club, where `MustFollowSuit` would
offer the queen among the clubs. French Tarot's `MustFollowEffectiveSuit`
(`docs/games/french-tarot.cardlang`) is the same game rule, and Doppelkopf
(`docs/games/doppelkopf.cardlang`) asks `follows_lead` in a trick it plays
without a trick round. The Trick Order, its defaults and what an answer may
read are [decisions.md](decisions.md), "Trick Order".

Two facts about card selection are worth knowing before you write a discard,
because both shape the game tree you get:

**`move chosen N cards` is N sequential single-card decisions**, not one
decision over N-card subsets. Each draws a bare card from the source. The
observation log shows the movement as one event, but the tree branches N
times.

**One decision over subsets is `where jointly`, and it has a hard
prerequisite.** The joint form binds the candidate *set*, so the predicate can
test the cards together — the load-bearing test of any meld game. But the
subset universe is not derivable from the predicate's text: it comes from a
**registered per-predicate codec keyed on the predicate's root call**, and
that codec is engine Python. A predicate with no registered codec — or no root
call at all — is refused at action-space construction, loudly. If you are not
editing the engine, the joint form is closed to you, and the alternative the
spec prescribes is the announce-then-stage decomposition: one move announces,
another stages a card at a time. Both the requirement and the decomposition
are [decisions.md](decisions.md), "Joint-predicate selection", with the
staging shape at [decisions.md](decisions.md),
"Meld groups: flattened zone families".

## Libraries

`uses <name>` imports one whole family library — the tier between game-local
definitions and the stdlib, holding definition forms plus state. It is a whole
library at a time, never a named-definitions manifest, and it does not
inherit: a game-local definition under an imported name is an error, not an
override. The name resolves out of the checkout's own library directory rather
than anywhere near your file, so a game reaches its imports from wherever you
keep it and whichever directory you run the command from, and a name no library
answers to is refused with the available ones listed. The tier and its rules are
[decisions.md](decisions.md), "Family libraries".

The library's `requires { }` block is its **contract**: what the including game
must declare for the import to resolve. State variables, and also zones — each
named with the zone type the library's definitions were written against, since
that type is what fixes the per-observer Projection they assume — and the
definitions your game supplies for the library to use: a move type it offers
(`fold : Move`), a function it calls (`is_contraband(card : Card) : Boolean`,
answered by your `function is_contraband(card : Card) = …`), or a procedure it
runs (`settle_false_alarm() : Procedure`). The contract
is checked at the `uses` line, so an unmet one is reported to you rather than
as an undeclared name somewhere inside the library. The libraries live in
`docs/libraries/`, and reading the one you are importing is the fastest way to
write the `zones { }` and `state { }` entries it demands — each `requires` row
is annotated with what it holds and why the library cannot own it.

For poker, `uses poker_betting` brings check, bet, call, raise, the ring
predicates and the street itself — `run betting_street(first, size, big)`
per street, which opens the street at its sizes and clears it when the
ring closes; `fold` stays game-local, because
where a folded card goes is a fact about your zones, and the library
contracts for it (`requires { fold : Move }`), so your game defines
`move_type fold` and the street offers it. The showdown is a Primitive your
game *declares*
rather than implements, and which one follows from where the holding sits —
`pot_share` ranks each entrant's own cards and so reads the zone families
`hole` and `upcards` **by name**, while `holdem_pot_share` ranks private cards
against a shared board and so reads `hole` and `shown` plus the single zone
`board`. Naming your zones to match is what lets a new variant reuse the
family's showdown arithmetic without engine work. The whole arrangement is the
betting bullet under [library.md](library.md), "Mechanics".

## When the checker refuses

A diagnostic carries a span and a message, and the message names the fix
wherever the guard knows it:

```console
$ cardlang check bad.cardlang
bad.cardlang:7:16: error: `deal all ... to each` would give the whole source to the first player; use `as-equally-as-possible` to distribute it
```

Exit codes say who must act: `1` when the game file is at fault, whether a
compile stage or the playout says so; `2` when the invocation cannot be
carried out at all — an unreadable path, a seat the game does not seat, a
broken checkout; and `3` when cardlang itself failed, which is a bug to
report rather than anything in your file to change.

A **syntax** error — the class a first file is likeliest to hit, since it
arrives before any other stage runs — speaks the same terms. It quotes what you
wrote and names what the language accepts in its place:

```console
$ cardlang check bad.cardlang
bad.cardlang:12:9: error: syntax error: unexpected `{`; the `zones {` block opened on line 9 is never closed
```

Where the braces balance, the message names the alternatives instead:

```console
$ cardlang check bad.cardlang
bad.cardlang:29:26: error: syntax error: unexpected `in`; expected `where`
```

Where they are too many to read, it names the closest few and says "among
others". A missing `}` is the usual cause of the first kind, and the line it
names is the block's opening line, not the line further down where the grammar
finally ran out of ways to read the file.

A word that nearly spells a keyword the language accepts there is refused at
that word, and offered the keyword, even where the language could have read
the word as a name:

```console
$ cardlang check bad.cardlang
bad.cardlang:52:7: error: syntax error: unexpected `shufle`; did you mean `shuffle`?
```

A refusal of a library your game `uses` is told in your file wherever your
game is what refuses it, at your line, with the library's line as a `note:`
under it naming the definition that holds it. A refusal the library's own text
causes stays in the library's file, and a warning on your `uses` line says
why: no game yet checks clean with the library, or none reaches the definition
refused (decisions.md, "Family libraries").

A tool, or a model writing a game for you, can ask for the refusals as data
instead: `cardlang check <file> --json` prints one JSON document on stdout, a
Record Envelope, with the exit code the text would give. Each refusal is a
record holding a Diagnostic Code naming the kind of fix (`unknown-name`,
`written-twice`, `decides-on-hidden-cards`), its severity, the author who must
act (one of `cardlang.diagnostics.Author`: most often `game` or `library`),
the file, line, column and length it stands at, the message as the text
prints it, its notes, and its Near Misses as suggestions marked `offered`,
which a tool shows rather than applies. A game that checks clean prints an
empty list. The lines the text prints beside a refusal that stand at no
place in the file, such as a playout refusal's `in phase deal, moving from
deck`, are notes with no place. The text output never shows a code
(decisions.md, "Every refusal carries its Diagnostic Code").

`play` and `demo` take `--json` too. stdout then holds the one envelope and
nothing else, printed when the command ends, and everything else the command
prints, `demo`'s summary and views or `play`'s whole table, goes to stderr
word for word; `play` still reads your picks from stdin. Two lines print no
envelope under any command: `-h` prints its help, and a command line that
cannot be read is refused as text on stderr, with nothing on stdout. Every refusal is a
record: the checker's, the playout's, and the command's own, such as a seat
the game does not seat or a saved game it cannot resume, each told to
`invocation`. A `demo` playout that reaches its `max_length` is a record
too, told to `game`, since it exits `1`.

```json
{"code": "unknown-name", "severity": "error", "author": "game",
 "span": {"file": "hearts.cardlang", "line": 66, "column": 16, "length": 12},
 "message": "unresolved name 'hnad'", "notes": [],
 "suggestions": [{"text": "hand", "applicability": "offered"}]}
```

## Asking the checker a question

Once a file checks, `cardlang query <file> --at LINE:COL` says what the checker
knows at one place in it, without playing the game: the names a bare name
written there would resolve to, the Type the checker gives the expression
there, and what each seat sees when the movement or decision there runs. The
line and column are the file's own, as `check` reports them, in a Markdown game
too; a line's end is a column of its own.

```console
$ cardlang query hearts.cardlang --at 65:9
hearts.cardlang:65:9: a movement: move chosen 3 cards
names in scope:
  bound here (a parameter, a `let`, or the binder of a query, a quantifier or a loop): player
  State Variable: cumulative_score, pass_direction
  ...
the checker's Type: none here -- a movement (`move chosen 3 cards`) is not an expression and the checker gives it no Type; point at an expression inside it
what each seat sees (static, from the zone types; which cards, and which seat holds a zone, are settled when the game is played):
  asked as: simultaneous
  who decides: each seat, for its own pick, asked and remembering each pick
  no other seat hears the pick; the others learn of it through the movement
  the seat holding hand[player]: sees which cards leave hand[player], and how many cards arrive at hand[player offset_by pass_direction]
  ...
  every other seat: sees how many cards leave hand[player], and how many cards arrive at hand[player offset_by pass_direction]
```

What each seat sees is the **static** answer: through which projection each
kind of seat sees each end of the movement (the cards themselves, how many, or
nothing), from the zone types through the projection the engine applies when
it tells a seat what moved. Where a movement can take more than one route (a
trick played from the dummy's hand, cards gathered from every zone), each route
is listed. Which cards, and which seat holds `hand[player]`, are settled only
when a deal is played, and so is anything the file names only at play time (a
zone a `let` holds, what the other seats hear of a climbing round's pick); the
answer says so rather than guessing, and `demo --view` shows a played line.

Where a question has no answer at the position, the answer says so and points
at what does: the checker gives a statement no Type, an assignment moves no
card, a `run` names the lines where its procedure's movements and decisions
stand, and a comment or a blank line outside every declaration is no part of
the game (exit `2`). A file the checker refuses gets the checker's refusal, exactly as `check`
prints it, and no answer. `--json` prints the same answer as one Record
Envelope of kind `query`, each refused answer carrying its Diagnostic Code.

## Reaching OpenSpiel with your own game

The corpus registers itself from `docs/games/`, but a file of your own reaches
the adapter directly:

```python
import pyspiel
from cardlang.openspiel.game import register_game_file

short_name = register_game_file("high-card.cardlang")
game = pyspiel.load_game(short_name)
```

`register_game_file(path)` checks the file, registers it under the same naming
rule the corpus uses — `cardlang_` plus the file stem with hyphens turned to
underscores, so `high-card.cardlang` becomes `cardlang_high_card` — and
returns that short name. A name already taken is refused, naming both files.

`CARDLANG_GAMES` does the same without code: an `os.pathsep`-separated list of
files or directories, registered when `cardlang.openspiel.game` is imported.

Such a game gets the adapter and its derived information states, on the terms
[decisions.md](decisions.md), "OpenSpiel compilation" sets out. What it does
not get is the readiness proof battery — the per-game proofs under
`tests/openspiel_ready/` are corpus-bound, keyed to files in `docs/games/`, so
no proof module covers a game outside it (issue #25). The adapter's derivation
is the same either way; the standing evidence that it holds for *your* game is
what is absent.

Determinizing solvers work on it too. OpenSpiel's `ISMCTSBot` asks a state for
a world the deciding seat cannot tell apart from the real one
(`resample_from_infostate`), and the adapter builds that world from the seat's
derived information state: a [Constructed World](glossary/constructed-world.md).
Two shapes refuse it loudly rather than answer wrongly: a deck holding
repeated cards (issue #830), and a deal by `random` selection (issue #831). A
game whose public play pins hidden hands tightly can take seconds per world
(issue #832).

A cash game has no terminal of its own, and which one the file supplies decides
what the adapter is usable for. The corpus writes both shapes. Kuhn Poker,
Leduc Poker and heads-up Hold'em play **one hand** and return the chip delta —
a `net` state variable set to each seat's stack less what it started with,
under `winner: highest net`, so the returns are chips won and lost
([decisions.md](decisions.md), "Game result: `winner:` and `loser:`").
Seven-Card Stud and three-handed Hold'em instead put the hand inside a
[Hand Loop](glossary/hand-loop.md) that runs until one player holds all the
chips. The loop is there to give the playout driver a terminal, and it charges
the information state for it: the zone and state-variable segments stay the
size of one hand while the observation log accumulates every hand played so
far, so a seat's information state grows with the run of hands rather than
with the hand. `cardlang demo` is where that shows: `--decisions` numbers a
playout's decisions, and `--info-state <seat> --at <n>` prints the state at
each of them. One hand with chip-delta returns is a cash game's
OpenSpiel-usable form; reach for the Hand Loop when the run of hands is the
game being played, not to give a hand somewhere to stop. The loop is a
`phase ... repeat until`, and a game played for a set number of hands counts
them in a state variable its `after_each` advances and its `repeat until`
reads, as Doppelkopf's `hands_played` does (`docs/games/doppelkopf.cardlang`).

## Where the language cannot go yet

You will meet a rule the language cannot express. The rule for what to do is
`CLAUDE.md`, "The game does not bend to the harness", and it is worth stating
plainly here because the tempting move is the wrong one: **do not trim the
game to fit.** A trimmed game reads as the real one and quietly measures
something else, and every proof taken against it is then a proof about a game
nobody plays.

Keep the game whole, and let the gap be a gap. If the language should grow to
meet it, the gap wants a witness — the game file that needs it — and an issue
on the [tracker](https://github.com/jbgh2/card-game-dsl/issues). That is how
the language grows: corpus-first, one forcing game at a time.

## Contributing the game to the corpus

If the game should join `docs/games/`, that is a further step, and it has
obligations a private file does not:
[maintaining.md](maintaining.md), "When the corpus changes" holds all of them
— what the rulebook twin carries against its `.cardlang`, and the
hand-authored tables a new game joins beyond the glob, each of which classifies
a game in a way no glob can derive and reddens until you fill it in.
