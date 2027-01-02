"""Heads-up fixed-limit Five-Card Draw — OpenSpiel readiness.

Hidden zone `hole`: the five private cards, as in both Hold'em variants and
Stud. `discards` is hidden too and holds nothing to perturb at the depth
below — the greedy line stands pat, which is also why the exchange gets the
dedicated test at the foot of this module.

`swap_axis="any"`: nothing on the line this proof replays observes a card or
a rank publicly, so a swap needs to stay within no narrower class than "some
other card the observer cannot see". That is a claim about the LINE, not
about the action space — `toss` is a `move chosen one card`, so a tossed
card's own action id names it, and a swapped world would not replay a
recorded toss. The greedy `legal[0]` line never tosses: at the exchange it is
offered `[stand, toss]` and `stand` sorts first, so the whole line is
`bet, call, stand, stand, bet, call` on every manifest seed. The
default `"suit"` would not starve a five-card hole against a 42-card stock
the way it would the siblings' two-card holes; it would simply prove a
narrower statement than the game supports.

`depth=4`. The 2-player swap branch pauses on the FIRST decider, so the depth
must land on a P0 decision; P0 decides at 0, 2 and 4 on the greedy line. 4 is
the deepest and the strongest: the exchange is complete, so the swap is
checked at a pause where the draw phase has run and 42 cards still sit
undealt in the deck to pair the opponent's five hole cards against. Both
seats stood pat to reach it — greedy takes `stand` — so the swap says nothing
about a hole that was exchanged, which `test_the_draw_count_is_public_and_the
_discards_are_not` covers instead.

`adapter_terminal_steps=12`: the greedy line reaches TerminalNode in 6 steps
on every seed of the manifest (measured; the line is seed-independent because
neither a bet, a call nor `stand` consults a card), so 12 carries a 6-step margin.

`conformance_steps` is deliberately UNSET, so this game plays a full
`pyspiel.random_sim_test`. This is ONE hand of at most a few dozen decisions,
so the same sim that Stud
and three-handed Hold'em bound is affordable here and the game gets the
stronger check rather than a budget with a coverage claim attached. No
`conformance_verbs_unreached` follows from that: the complement pin is only
meaningful with a bound.
"""

from collections.abc import Sequence
from typing import Any

from cardlang.openspiel.infostate import information_state
from cardlang.openspiel.replay import DecisionNode, load, run
from cardlang.runtime.observe import MovementEvent, ObservationEvent

from .harness import GAMES_DIR, GameSpec, NoNative, ReadinessProofs

PATH = str(GAMES_DIR / "five-card-draw.cardlang")


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_five_card_draw",
        "five-card-draw.cardlang",
        outside_judge=NoNative(
            reason=(
                "universal_poker deals hole and board cards only, so no player can "
                "exchange a card"
            ),
        ),
        hidden_zone="hole",
        depth=4,
        swap_axis="any",
        adapter_terminal_steps=12,
    )


def _drive(seed: int, script: list[str]) -> DecisionNode:
    """Replay a named line, `*` taking the lowest-encoded card of a card
    decision. A `toss` is two decisions — the move type, then the card it
    names — so a script that tosses interleaves the two."""
    _, space = load(PATH)
    history: list[int] = []
    for want in script:
        r = run(PATH, seed, tuple(history))
        assert isinstance(r, DecisionNode), f"the hand ended before `{want}`"
        names = [space.to_string(a) for a in r.legal]
        history.append(r.legal[0] if want == "*" else r.legal[names.index(want)])
    r = run(PATH, seed, tuple(history))
    assert isinstance(r, DecisionNode), "the hand ended before the post-draw pause"
    return r


def test_the_draw_count_is_public_and_the_discards_are_not() -> None:
    """The game's whole strategic content, and the one thing no harness proof
    reaches: greedy stands pat, so every proof above runs at a pause where no
    card was exchanged.

    What an opponent learns from an exchange is exactly one number. Each
    `toss` reaches a non-owner as a count-only movement into a
    `HiddenPile<player>` — no card name on either side of it — and the
    replacements come off the `Deck`, count-only to all, as a single movement
    of that many unnamed cards. The owner's own log carries every identity,
    which is not a leak. Nobody wrote an observation rule for any of it; it
    falls out of the two zone types.
    """
    r = _drive(3, ["check", "check", "toss", "*", "toss", "*", "toss", "*", "stand", "stand"])

    owner, opponent = 0, 1
    assert len(r.rs.zones.instance("discards", owner).cards) == 3
    assert not r.rs.zones.instance("discards", opponent).cards

    def moves(log: Sequence[ObservationEvent], src: str, dst: str) -> list[MovementEvent]:
        return [e for e in log if isinstance(e, MovementEvent) and e.source == src and e.destination == dst]

    tosses = moves(r.obs_logs[opponent], f"hole[{owner}]", f"discards[{owner}]")
    assert len(tosses) == 3, f"the opponent must see three cards leave: {tosses}"
    for e in tosses:
        assert e.source_view == 1 and e.destination_view == 1, (
            f"a tossed card's identity leaked to the opponent on either side "
            f"of the movement: {e}"
        )

    draws = [e for e in moves(r.obs_logs[opponent], "deck", f"hole[{owner}]") if e.source_view == 3]
    assert draws == [MovementEvent("deck", 3, f"hole[{owner}]", 3)], (
        f"the opponent must see three unnamed cards replace them: {draws}"
    )

    # The owner's own view of the same three events carries every identity on
    # both sides, and the cards it names are exactly the ones now in the pile.
    own = moves(r.obs_logs[owner], f"hole[{owner}]", f"discards[{owner}]")
    assert len(own) == 3, own
    for e in own:
        assert e.source_view == e.destination_view and isinstance(e.destination_view, tuple) and len(e.destination_view) == 1, e
    assert {e.destination_view[0] for e in own if isinstance(e.destination_view, tuple)} == {
        str(c) for c in r.rs.zones.instance("discards", owner).cards
    }

    # And the count, not the cards, is what the opponent's information state
    # renders: the `HiddenPile<player>` projection stated as a string.
    assert f"discards[{owner}]=#3" in information_state(
        opponent, r.rs, r.obs_logs[opponent]
    )
    assert f"discards[{owner}]=[" in information_state(owner, r.rs, r.obs_logs[owner])


def test_standing_pat_emits_nothing_and_still_projects_per_observer() -> None:
    """The converse of the count being public: zero is a count too, and an
    EMPTY pile is still projected rather than rendered alike for everyone.

    A seat that stands pat moves no card, so no observer's log carries an
    exchange event for it — that is what makes "he stood pat" readable at the
    table, from the absence rather than from an announcement. The empty pile
    it leaves behind still renders by the `HiddenPile<player>` projection and
    not around it: its owner sees the empty list, a non-owner a count of zero.
    Asserting each observer's spelling EXACTLY is the point — a disjunction
    over the two would pass for either observer under either projection and
    could not fail if the projection collapsed.
    """
    r = _drive(3, ["check", "check", "stand", "stand"])
    for observer in (0, 1):
        log = r.obs_logs[observer]
        assert not [
            e for e in log if isinstance(e, MovementEvent) and str(e.destination).startswith("discards[")
        ], f"P{observer} observed an exchange on a line where nobody tossed"
        state = information_state(observer, r.rs, log)
        for owner in (0, 1):
            want = f"discards[{owner}]=[]" if owner == observer else f"discards[{owner}]=#0"
            assert want in state, (
                f"P{observer} must see `{want}` for an empty pile — the "
                f"projection is observer-specific even with nothing in it: "
                f"{state.split('|state:')[0]}"
            )
