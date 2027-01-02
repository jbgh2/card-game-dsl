"""President — OpenSpiel readiness.

`swap_axis="rank"`: suits never matter in President — no tie-breaks, no
flushes, no follow-suit — so two worlds differing only by a same-rank
suit swap between hidden hands are the exact indistinguishability class
(a cross-rank swap would change the swapped players' legal sets and what
their recorded plays reveal).

Conformance: `conformance_steps` is unset, so this game plays the full
`pyspiel.random_sim_test`, one whole game through the adapter, inside the
whole-sim budget (`harness.py`, `conformance_steps`).

The dedicated derivation test drives the greedy line across the first
hand boundary into the between-hands exchange — the one moment hidden
cards change hands (the Scum's forced give, the President's chosen
return) — and asserts each observer learns exactly what the projections
entitle them to: identity on their own side of each transfer, a bare
one-card count for bystanders.
"""

from __future__ import annotations

from collections.abc import Sequence

from typing import Any

from cardlang.openspiel.infostate import information_state
from cardlang.openspiel.replay import DecisionNode, run
from cardlang.runtime.observe import ChoseEvent, MovementEvent, ObservationEvent

from .harness import GAMES_DIR, GameSpec, NoNative, ReadinessProofs


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_president",
        "president.cardlang",
        outside_judge=NoNative(
            reason=(
                "the registry's one climbing game is dou_dizhu, three-handed with a "
                "landlord and other combinations"
            ),
        ),
        swap_axis="rank",
    )


def _hand_to_hand(log: Sequence[ObservationEvent]) -> list[MovementEvent]:
    """The exchange transfers: the only hand->hand movements in the game."""
    return [
        e
        for e in log
        if isinstance(e, MovementEvent) and e.source.startswith("hand[") and e.destination.startswith("hand[")
    ]


def test_exchange_derives_private_observations() -> None:
    """Drive the greedy line through hand 1 into hand 2's exchange. At the
    pause on the President's return decision the Scum's forced give has
    already emitted: the Scum saw the identity of the card they gave (their
    side of the transfer), the President the identity of the card received,
    and every bystander a bare one-card count on both sides. Stepping the
    return once more, the reverse transfer projects the same way — and the
    return, unlike the give, is the President's own chooser draw. Throughout,
    every hidden hand still renders as a count to every non-owner."""
    path = str(GAMES_DIR / "president.cardlang")
    seed = 5
    history: list[int] = []
    r = run(path, seed, ())
    assert isinstance(r, DecisionNode)
    for _ in range(400):
        if any(_hand_to_hand(log) for log in r.obs_logs.values()):
            break
        history.append(r.legal[0])
        nxt = run(path, seed, tuple(history))
        assert isinstance(nxt, DecisionNode), "the game ended before any exchange"
        r = nxt
    else:
        raise AssertionError("no exchange within 400 greedy steps")

    # The give's public shape: exactly one hand->hand transfer so far, from
    # the Scum's hand to the President's, one card.
    (give,) = _hand_to_hand(r.obs_logs[0])
    scum = int(give.source.removeprefix("hand[").removesuffix("]"))
    president = int(give.destination.removeprefix("hand[").removesuffix("]"))
    assert scum != president

    # The pause is the President's return decision (the give itself was
    # forced — no chooser draw — so the first decision after the hand
    # boundary belongs to the President).
    assert r.player == president

    for q in range(5):
        (e,) = _hand_to_hand(r.obs_logs[q])
        if q == scum:
            assert isinstance(e.source_view, tuple) and len(e.source_view) == 1, "the giver sees their card"
            assert e.destination_view == 1
        elif q == president:
            assert e.source_view == 1
            assert isinstance(e.destination_view, tuple) and len(e.destination_view) == 1, "the receiver sees the card"
        else:
            assert e.source_view == 1 and e.destination_view == 1, f"bystander P{q} saw the give's identity"

    # Step the President's return: the reverse transfer projects the same
    # way, and the President's own log gains the chooser draw.
    history.append(r.legal[0])
    nxt = run(path, seed, tuple(history))
    assert isinstance(nxt, DecisionNode)
    r = nxt
    for q in range(5):
        back = [e for e in _hand_to_hand(r.obs_logs[q]) if e.source == f"hand[{president}]"]
        (e,) = back
        if q == president:
            assert isinstance(e.source_view, tuple) and len(e.source_view) == 1
        elif q == scum:
            assert isinstance(e.destination_view, tuple) and len(e.destination_view) == 1
        else:
            assert e.source_view == 1 and e.destination_view == 1, f"bystander P{q} saw the return's identity"
    assert any(isinstance(e, ChoseEvent) for e in r.obs_logs[president]), (
        "the return must be the President's own recorded decision"
    )

    # Hidden hands stay counts: every non-owner's rendered information state
    # shows every other hand as a bare count, never identities.
    for q in range(5):
        info = information_state(q, r.rs, r.obs_logs[q])
        for other in range(5):
            if other != q:
                n = len(r.rs.zones.instance("hand", other).cards)
                assert f"hand[{other}]=#{n}" in info, (
                    f"P{q} sees more than a count of hand[{other}] after the exchange"
                )


def test_plays_are_public_and_hands_are_counts_early() -> None:
    """After a few opening plays: the trick pile renders publicly (identity
    to every observer — a played set is on the table), and every hidden hand
    renders as a bare count to every non-owner."""
    path = str(GAMES_DIR / "president.cardlang")
    history: list[int] = []
    r = run(path, 5, ())
    assert isinstance(r, DecisionNode)
    for _ in range(8):
        history.append(r.legal[0])
        nxt = run(path, 5, tuple(history))
        assert isinstance(nxt, DecisionNode)
        r = nxt

    pile = sorted(str(c) for c in r.rs.zones.single("trick_pile").cards)
    for q in range(5):
        info = information_state(q, r.rs, r.obs_logs[q])
        if pile:
            assert "trick_pile=[" + ",".join(pile) + "]" in info, (
                f"P{q} does not see the standing trick publicly"
            )
        for other in range(5):
            if other != q:
                n = len(r.rs.zones.instance("hand", other).cards)
                assert f"hand[{other}]=#{n}" in info, (
                    f"P{q} sees more than a count of hand[{other}]"
                )
