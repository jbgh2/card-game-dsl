"""Five-Card Stud — OpenSpiel readiness.

Hidden zone `hole`: Stud's hidden card lives in `hole` (its `upcards` are
public); everyone else in the corpus hides a `hand`.

This game reaches BOTH arms of the swap proof across one manifest, and the
reason is the game rather than the configuration: Stud's street opener is read
off the up cards, so whether the depth pause lands on the first decider varies
with the deal. Where it does, the harness swaps two opponents' hole cards;
where it does not, it swaps the one remaining observer's hole card against the
un-dealt stock.

`swap_axis="any"`: the recorded actions are betting vocabulary — none names a
card — so ANY hole swap replays legally. On the two-opponent arm that is not a
preference but the only workable setting: a one-card hole against a one-card
hole offers exactly ONE candidate pair, and two single cards share a suit under
a quarter of the time, so the harness's default same-suit filter would empty the
pool on most deals and trip its own `no swap pair available` guard. The stock
arm would survive the default, and would be proving a strictly narrower claim
than the game supports.

`depth=11` is DERIVED, not chosen, and
`test_the_depth_is_the_last_decision_of_the_first_hand` below re-runs the
derivation on every manifest seed so the number moves by reddening. Two things
bound it. The swapped pair is picked at the pause and applied at the FIRST
decision, so the depth must stay inside the same hand — every hand re-deals, and
a contested showdown empties `hole` into `upcards`, so a depth past either
boundary names cards that are not in those zones when the swap fires. Inside
that hand the deepest pause is the strongest: all four up cards are out, so the
hidden hole card is checked against a public board that is complete.

Conformance: `conformance_steps` is unset, so this game plays the full
`pyspiel.random_sim_test`, one whole game through the adapter, inside the
whole-sim budget (`harness.py`, `conformance_steps`). A session runs
until one player holds all 600 chips, and the full sim is where this game's
terminal returns are checked: its greedy `legal[0]` line does not end on any
manifest seed within 4000 steps (measured), which is why
`adapter_terminal_steps` stays unset.
`test_the_conformance_proof_plays_to_the_terminal_state` pins the mode, since a
bound would lose that check without anything going red.

What none of the harness proofs reach is the SHOWDOWN, because every one of them
pauses at the spec's depth, inside the betting. That is the one place a hidden
hole card becomes public, so it is the one place the visibility declaration has
to be read off the events rather than from the zone types:
`test_showdown_reveals_contenders_holes_and_leaks_no_folded_one` drives a hand
past it and inspects both directions — a contender's card landing in the clear
for every observer, and a folder's mucking count-only.
"""

from __future__ import annotations

from typing import Any, TypeGuard

import pytest

from cardlang.openspiel.replay import DecisionNode, load, run
from cardlang.runtime.observe import MovementEvent, ObservationEvent

from .harness import GAMES_DIR, GameSpec, NoNative, ReadinessProofs, _advance, manifest


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_five_card_stud",
        "five-card-stud.cardlang",
        outside_judge=NoNative(
            reason=(
                "universal_poker deals hole and board cards only, so no card lies "
                "face up before one seat"
            ),
        ),
        hidden_zone="hole",
        depth=11,
        swap_axis="any",
    )


def _first_hand(seed: int) -> list[int]:
    """Every depth of the greedy line still inside the first hand.

    The boundary is read off the deck rather than counted: within a hand the
    deck only shrinks, and `before_each` refills it, so the first depth whose
    deck is LARGER than the one before it is the first depth of the next deal.
    Reading it from the state keeps the walk independent of how many decisions
    a hand happens to take, which folding changes.
    """
    depths: list[int] = []
    previous = float("inf")  # so the first depth is never read as a refill
    for depth in range(60):
        _, pause = _advance(TestReadiness.spec.path, seed, depth)
        if not isinstance(pause, DecisionNode):
            break
        deck = len(pause.rs.zones.single("deck").cards)
        if deck > previous:
            break
        previous = deck
        depths.append(depth)
    assert depths, f"seed {seed}: the first hand offered no decision"
    return depths


@pytest.mark.parametrize("seed", manifest())
def test_the_depth_is_the_last_decision_of_the_first_hand(seed: int) -> None:
    """The spec's depth is derived here, and both of its reasons run.

    The hand boundary is constraint one: the swap is applied at the first
    decision using cards read at the pause, so a pause in a later hand names
    cards that have since mucked and re-dealt. Constraint two is that the
    deepest such pause is the strongest — every up card is out, so the hidden
    hole card is checked against a complete public board.

    red under: set `depth` to any other value in the spec above.
    """
    depths = _first_hand(seed)
    assert TestReadiness.spec.depth == depths[-1], (
        f"seed {seed}: the first hand's last decision is at depth {depths[-1]}, "
        f"not the spec's {TestReadiness.spec.depth}"
    )
    _, pause = _advance(TestReadiness.spec.path, seed, TestReadiness.spec.depth)
    assert isinstance(pause, DecisionNode)
    holes = [len(pause.rs.zones.instance("hole", q).cards) for q in range(3)]
    assert min(holes) == 1, (
        f"seed {seed}: the pause at depth {TestReadiness.spec.depth} finds holes "
        f"{holes} — a seat with no hole card has nothing for the swap to move, "
        f"so the depth has crossed a showdown or a re-deal"
    )
    ups = [len(pause.rs.zones.instance("upcards", q).cards) for q in range(3)]
    assert max(ups) == 4, (
        f"seed {seed}: the deepest pause in hand one shows {ups} up cards, so "
        f"the swap is no longer checked against a complete public board"
    )


def test_the_conformance_proof_plays_to_the_terminal_state() -> None:
    """This game's terminal returns are checked by the full `random_sim_test`
    and nowhere else, since its greedy line does not end. A bound would turn
    the proof into a walk that stops where the bound says, and the check would
    go with nothing red.

    red under: set `conformance_steps` on the spec.
    """
    assert TestReadiness.spec.conformance_steps is None, (
        "Five-Card Stud's conformance proof is bounded, so nothing checks its "
        "terminal returns any more: play the full sim, or bound it past the "
        "pinned line's terminal state and assert the walk reaches it"
    )


def _is_reveal_event(e: ObservationEvent) -> TypeGuard[MovementEvent]:
    """A showdown reveal (the `hole[p] -> upcards[p]` movement in the game's
    showdown block) as any NON-owner sees it: `hole[p]` is a `Hand`, so the
    source collapses to a count, while `upcards[p]` is a `PublicHand` and stays
    identity for every observer. One card moves, which is the whole of a
    Five-Card Stud hole."""
    return bool(
        isinstance(e, MovementEvent)
        and e.source.startswith("hole[")
        and isinstance(e.source_view, int)
        and e.destination.startswith("upcards[")
        and isinstance(e.destination_view, tuple) and len(e.destination_view) == 1
    )


def test_showdown_reveals_contenders_holes_and_leaks_no_folded_one() -> None:
    """The showdown is the one place a hidden hole card becomes public, and the
    proofs above never reach it: they pause at depth 11, still inside the
    betting. This drives a hand past the showdown and reads the emitted events.

    The policy is `legal[0]` — bet when free to act, call when facing one, the
    names block's order —
    which alone reaches a fully contested showdown, since nobody folds under it
    (call and fold share a guard and call's id sorts lower). `fold` is taken the
    first time it is offered, once, so the hand also carries a folded entrant
    whose hole card must NOT leak; with three seats that still leaves two
    contenders, so the showdown is contested either way.
    """
    path = str(GAMES_DIR / TestReadiness.spec.filename)
    game, space = load(path)
    seed = 3

    history: list[int] = []
    r = run(path, seed, ())
    assert isinstance(r, DecisionNode)
    folded_player: int | None = None
    reveal: dict[int, MovementEvent] = {}
    for _ in range(40):
        names = [space.to_string(a) for a in r.legal]
        if folded_player is None and "fold" in names:
            folded_player = r.player
            aid = r.legal[names.index("fold")]
        else:
            aid = r.legal[0]
        history.append(aid)
        nxt = run(path, seed, tuple(history))
        assert isinstance(nxt, DecisionNode), "the hand ended before a showdown reveal"
        r = nxt
        for log in r.obs_logs.values():
            for e in log:
                if _is_reveal_event(e):
                    reveal[int(e.destination[len("upcards["):-1])] = e
        if reveal:
            break
    else:
        pytest.fail("no contested showdown reveal within 40 steps")
    assert folded_player is not None, "the drive never saw a legal fold to take"

    contenders = set(reveal)
    assert len(contenders) > 1, "need a CONTESTED showdown (more than one contender)"
    assert contenders == set(range(game.players.count)) - {folded_player}

    # Every contender's reveal is visible to the folded entrant, who is not one:
    # source count-only over the single hole card, destination identity.
    folded_log = r.obs_logs[folded_player]
    for p in contenders:
        matches = [
            e
            for e in folded_log
            if _is_reveal_event(e) and e.source == f"hole[{p}]" and e.destination == f"upcards[{p}]"
        ]
        assert matches, f"P{folded_player} never observed contender {p}'s reveal"
        assert matches[0].source_view == 1
        shown = matches[0].destination_view
        assert isinstance(shown, tuple)
        assert len(shown) == 1 and isinstance(shown[0], str)

    # The converse: the folded entrant's own hole card is never revealed. Its
    # hole -> muck movement must stay count-only in every OTHER player's log.
    saw_fold_muck = False
    for q, log in r.obs_logs.items():
        if q == folded_player:
            continue
        for e in log:
            if isinstance(e, MovementEvent) and e.source == f"hole[{folded_player}]" and e.destination == "muck":
                saw_fold_muck = True
                assert isinstance(e.source_view, int), (
                    f"P{q} saw the folded entrant's hole card leak into the muck"
                )
                assert e.destination_view is None
    assert saw_fold_muck, "the folded entrant's hole card was never observed mucking"
