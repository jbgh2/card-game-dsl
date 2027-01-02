"""Tichu — OpenSpiel readiness.

Bounded conformance walk: Tichu runs to 1000 points (~15-25 hands x ~100-200
climb decisions plus the 12-pick push), thousands of actions, and a uniform
draw never finishes one (`tests/playout_policy.py`, `REFERENCE_POLICIES`), so
the full sim, which draws uniformly, cannot end.
"""

from collections.abc import Sequence
from typing import Any

import random

from cardlang.openspiel.infostate import information_state
from cardlang.openspiel.replay import DecisionNode, load, run
from cardlang.runtime.driver import play_game
from cardlang.runtime.observe import AnnounceEvent, ChoseEvent, MovementEvent, ObservationEvent
from cardlang.runtime.tichu_combinations import INTERRUPT_DECLINE, Play
from cardlang.runtime.tichu_combinations import WISH_TOKENS

from .harness import GAMES_DIR, GameSpec, NoNative, ReadinessProofs


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_tichu",
        "tichu.cardlang",
        outside_judge=NoNative(
            reason=(
                "the registry's one climbing game is dou_dizhu, three-handed with a "
                "landlord and no special cards, passing or partners"
            ),
        ),
        conformance_steps=120,
        # The bounded walk is a random line from a pinned generator, and the
        # verbs below sit past what 120 steps of it reach — measured on that
        # line at 800 steps (2026-09-26): the Dragon arms at 185 and 380, the
        # first wish token at 396 and the second at 795. Depth buys a coin
        # flip on each, not coverage; the mechanics behind them are certified
        # by driven witnesses that aim at them instead.
        conformance_verbs_unreached=(
            (
                "call_tichu",
                ("the small-tichu window: on this line every seat calls grand "
                 "within the eight per-card polls (a random draw calls half the "
                 "time), so the public gate never opens a small poll and the "
                 "call is never offered; test_call_windows_are_public_announced_"
                 "decisions below drives a small call on a declining line"),
            ),
            (
                "no_call",
                ("the small-tichu window's decline, unreached with `call_tichu` "
                 "for the same reason and driven by the same test"),
            ),
            (
                "dragon_to_right",
                ("one arm of the Dragon gift, first applied at step 185 on this "
                 "line; the choice's routing into the named opponent's pile is "
                 "scored by the independent scorer over every hand of the "
                 "playout probe, and both arms are the same move with the "
                 "other target"),
            ),
            (
                "dragon_to_left",
                ("the other arm of the Dragon gift, first applied at step 380 "
                 "on this line, driven and scored as `dragon_to_right` is"),
            ),
            *(
                (
                    token,
                    ("a wish token: the Mahjong is played once a hand, so a line "
                     "applies at most one token per hand (the first at step 396 "
                     "on this line, the next at 795), and fourteen need fourteen "
                     "hands; tests/test_tichu_wish.py drives every token and "
                     "audits every compelled play")
                    if token != "no_wish"
                    else ("the wish declined: one of the fourteen tokens a Mahjong "
                          "play offers, unreached for the same reason as the "
                          "ranks and driven by the same test"),
                )
                for token in WISH_TOKENS
            ),
        ),
    )


def _decline_ids(space: object) -> set[int]:
    """The action ids that wave a call window through (decline the grand,
    stay silent in a small-tichu poll)."""
    out = set()
    for name in ("decline_grand", "no_call"):
        try:
            out.add(space.encode(name))  # type: ignore[attr-defined]
        except (KeyError, ValueError):
            out.add(space.encode((name, None)))  # type: ignore[attr-defined]
    return out


def _walk_through_push(path: str, seed: int) -> DecisionNode:
    """Advance past the grand-tichu offers and small-tichu polls (declining
    everything) and through the 12 push picks; return the pause after."""
    _, space = load(path)
    declines = _decline_ids(space)
    history: list[int] = []
    picks = 0
    r = run(path, seed, ())
    assert isinstance(r, DecisionNode)
    while picks < 12:
        quiet = [a for a in r.legal if a in declines]
        if quiet:
            history.append(quiet[0])
        else:
            history.append(r.legal[0])  # a push pick (card action)
            picks += 1
        nxt = run(path, seed, tuple(history))
        assert isinstance(nxt, DecisionNode)
        r = nxt
    # Clear the poll the first trick hosts before its lead too, so the pause
    # is the first climbing lead.
    while any(a in declines for a in r.legal):
        history.append(next(a for a in r.legal if a in declines))
        nxt = run(path, seed, tuple(history))
        assert isinstance(nxt, DecisionNode)
        r = nxt
    return r


def test_push_derives_hidden_observations() -> None:
    """The push is where hidden cards change hands without ever becoming
    public: each giver picks three cards in ONE chooser draw (decomposed to
    three card actions by the replay chooser), and pick i goes to the i-th
    other player in seat order, giver-major. Per the zone projections (hand
    and gift are both owner-visible), the giver alone sees their picks, each
    receiver sees exactly the card that landed in their hand AND which giver's
    pile it came from (real Tichu: you know who passed you what), and a
    bystander sees counts on both sides. The score goldens can't witness any
    of this — the observation stream is the only proof the push derives
    per-observer. The walk declines the grand-tichu offers and small-tichu
    polls on the way (their publicity has its own test below)."""
    path = str(GAMES_DIR / "tichu.cardlang")
    r = _walk_through_push(path, 5)

    # The giver's three picks are the giver's alone (identity in their log).
    # The walk's declined windows are also "chose" events; the picks are the
    # card-valued remainder.
    chose0 = [
        e.value
        for e in r.obs_logs[0]
        if isinstance(e, ChoseEvent) and str(e.value) not in ("decline_grand", "no_call")
    ]
    assert len(chose0) == 3

    def gift_moves(log: Sequence[ObservationEvent], src: str, dst: str) -> list[MovementEvent]:
        return [
            e for e in log if isinstance(e, MovementEvent) and e.source == src and e.destination == dst
        ]

    # The giver's outgoing pile: identity to the giver, counts to everyone else.
    (own_push,) = gift_moves(r.obs_logs[0], "hand[0]", "gift[0]")
    assert isinstance(own_push.source_view, tuple) and isinstance(own_push.destination_view, tuple)
    assert set(own_push.destination_view) == set(chose0)
    (other_push,) = gift_moves(r.obs_logs[2], "hand[0]", "gift[0]")
    assert other_push.source_view == 3 and other_push.destination_view == 3, "a bystander saw the picks"

    # Giver-major routing witnessed by the receiver: p0's FIRST pick lands in
    # hand[1] (the lowest-numbered other seat), and p1 sees its identity plus
    # the source pile — but the source side collapses to a count.
    (recv,) = gift_moves(r.obs_logs[1], "gift[0]", "hand[1]")
    assert recv.destination_view == (chose0[0],), "the receiver must see exactly what landed"
    assert recv.source_view == 1

    # A bystander sees the same transfer as counts on both sides, and never
    # observes another giver's picks.
    (bystander,) = gift_moves(r.obs_logs[3], "gift[0]", "hand[1]")
    assert bystander.source_view == 1 and bystander.destination_view == 1, "a bystander saw a gift identity"
    leaked = [e for e in r.obs_logs[3] if isinstance(e, ChoseEvent) and e.value in chose0]
    assert not leaked, f"P3 observed another giver's picks: {leaked}"

    # The pause after the push is the first climbing lead: the Mahjong holder.
    # Their rendered info state shows their own (post-push) hand as identities
    # and every other hand as a bare count.
    leader = r.player
    info = information_state(leader, r.rs, r.obs_logs[leader])
    assert f"hand[{leader}]=[" in info
    for q in range(4):
        if q != leader:
            assert f"hand[{q}]=#14" in info, "an opponent hand rendered as identities"


def test_call_windows_are_public_announced_decisions() -> None:
    """The WS5 upgrade's whole point: grand and small tichu are decisions in
    the observation stream, not rng. Drive player 0's grand call at the deal
    window and a small-tichu call at the first poll; both announce events
    must reach EVERY log and rendered information state, while the callers'
    hands stay bare counts to everyone else (the call teaches strategy, not
    contents)."""
    path = str(GAMES_DIR / "tichu.cardlang")
    _, space = load(path)
    declines = _decline_ids(space)

    def encode(name: str) -> int:
        try:
            return space.encode(name)
        except (KeyError, ValueError):
            return space.encode((name, None))

    grand = encode("call_grand_tichu")
    small = encode("call_tichu")

    r = run(path, 5, ())
    assert isinstance(r, DecisionNode)
    grand_caller = r.player
    assert grand in r.legal, "the game must open on the grand-tichu window"
    history: list[int] = [grand]

    small_caller: int | None = None
    for _ in range(40):
        nxt = run(path, 5, tuple(history))
        assert isinstance(nxt, DecisionNode)
        r = nxt
        if small_caller is not None:
            break
        if small in r.legal:
            small_caller = r.player
            history.append(small)
        elif any(a in declines for a in r.legal):
            history.append(next(a for a in r.legal if a in declines))
        else:
            break  # deal chance/push reached without a small window (unexpected)
    assert small_caller is not None, "no small-tichu window offered a call"
    assert small_caller != grand_caller, "the grand caller must be barred from small"

    grand_ev = AnnounceEvent(grand_caller, "call_grand_tichu")
    small_ev = AnnounceEvent(small_caller, "call_tichu")
    assert isinstance(r, DecisionNode)
    for q in range(4):
        assert grand_ev in r.obs_logs[q], f"P{q} missed the grand call"
        assert small_ev in r.obs_logs[q], f"P{q} missed the small call"
        info = information_state(q, r.rs, r.obs_logs[q])
        assert repr(grand_ev.spelled()) in info and repr(small_ev.spelled()) in info
        for caller in (grand_caller, small_caller):
            if q != caller:
                assert f"hand[{caller}]=[" not in info, (
                    f"P{q} sees inside hand[{caller}] after a call"
                )


def test_a_taken_window_bomb_replays_at_the_seam() -> None:
    """A bomb taken out of turn is a node the shared proofs never reach (the
    greedy line declines every window; issue #765), so the seam is held to
    it here: a live line that bombs whenever a window offers one is recorded
    as action ids, and the recorded history replays through the adapter
    without mismatch — the window node offers the bomb's id to the bomber,
    and the node after it is a window ask of the next seat in turn (the
    window reopens after every play), never the seat the ring had queued."""
    path = str(GAMES_DIR / "tichu.cardlang")
    game, space = load(path)
    seed = 4
    history: list[int] = []
    taken: dict[str, Any] = {}

    class _Stop(Exception):
        pass

    def chooser(player: int, candidates: list[Any], n: int) -> list[Any]:
        rng = taken.setdefault("rng", random.Random(seed ^ 0xB0B))
        plays = [c for c in candidates if isinstance(c, Play)]
        if INTERRUPT_DECLINE in candidates and plays:
            taken["before"] = tuple(history)
            taken["bomber"] = player
            taken["bomb"] = space.encode(plays[0])
            history.append(taken["bomb"])
            raise _Stop
        picked = [candidates[rng.randrange(len(candidates))] for _ in range(n)] if n > 1 else [candidates[rng.randrange(len(candidates))]]
        if n > 1:  # a multi-card selection draws without replacement
            pool = list(candidates)
            picked = [pool.pop(rng.randrange(len(pool))) for _ in range(n)]
        history.extend(space.encode(c) for c in picked)
        return picked

    try:
        play_game(game, random.Random(seed), None, chooser)
    except _Stop:
        pass
    assert "bomb" in taken, "no window offered a bomb on this line"

    at_window = run(path, seed, taken["before"])
    assert isinstance(at_window, DecisionNode)
    assert at_window.player == taken["bomber"]
    assert taken["bomb"] in at_window.legal
    assert space.encode(INTERRUPT_DECLINE) in at_window.legal

    after = run(path, seed, tuple(history))
    assert isinstance(after, DecisionNode)
    assert after.player != taken["bomber"]
    assert space.encode(INTERRUPT_DECLINE) in after.legal, "the window did not reopen after the bomb"
    assert space.encode("pass") not in after.legal
