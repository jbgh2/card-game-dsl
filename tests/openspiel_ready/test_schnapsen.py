"""Schnapsen (2 players) — OpenSpiel readiness.

Depth 6: greedy `legal[0]` always leads the lowest card id, and at seed 5
the even depths pause on player 0 — the first decider, as the harness's
2-player branch requires (p == d0). Depth 6 is three completed tricks (real
leads, follows, and talon draws happened) while the talon still holds 3
hidden cards to pair the swap against; by depth 10 it is empty.

`stock_zone="talon"`: Schnapsen empties its deck into the `talon` before the
first decision (the stock it draws from), so its hidden pool lives there —
the deck itself is empty at every pause.
"""

from cardlang.openspiel.infostate import information_state
from cardlang.openspiel.replay import DecisionNode, load, run
from cardlang.runtime.observe import AnnounceEvent, MovementEvent
from cardlang.runtime.values import Card

from .harness import GAMES_DIR, GameSpec, NoNative, ReadinessProofs


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_schnapsen",
        "schnapsen.cardlang",
        outside_judge=NoNative(
            reason=(
                "the registry has no marriage game: none with a talon drawn from "
                "between tricks"
            ),
        ),
        depth=6,
        stock_zone="talon",
        adapter_terminal_steps=250,  # greedy line 64-188 steps over the manifest
        # the highest_trump_or_led_suit call form reads trick_pile's record
        # (no PRIMITIVE_READS row exists to derive this from — the consumer
        # is a Builtin)

    )


def test_lead_actions_derive_hidden_observations() -> None:
    """Schnapsen's information structure, positively confirmed (the
    Tarot/Cribbage precedent: the harness's swap-based leak-closure proof
    never confirms an event's *shape*): the talon is a count to everyone, the
    turned trump indicator identity to everyone, the free lead actions
    (exchange the trump jack, declare a marriage) public announcements whose
    card movements reveal exactly what the table sees, and a marriage never
    reveals the king.

    Seed 10, confirmed by direct probe: at the very first pause player 0 (the
    leader) may declare the hearts marriage, exchange the trump jack, or close
    the talon — one seed drives the whole scenario. The exchange does not lead
    (the ring re-offers the leader); the marriage leads its queen and ends the
    leader round.
    """
    path = str(GAMES_DIR / "schnapsen.cardlang")
    _game, space = load(path)
    seed = 10

    r = run(path, seed, ())
    assert isinstance(r, DecisionNode)
    leader, opp = r.player, 1 - r.player
    exchange_aid = space.encode(("exchange_trump_jack", None))
    marriage_aid = space.encode(("declare_marriage", "hearts"))
    assert exchange_aid in r.legal and marriage_aid in r.legal

    # The deal: each player sees their own five cards, the other's as counts,
    # and the turned trump indicator at identity (it is face up on the table).
    for p, log in r.obs_logs.items():
        own = [e for e in log if isinstance(e, MovementEvent) and e.destination == f"hand[{p}]"]
        assert own and all(isinstance(e.destination_view, tuple) for e in own)
        other = [e for e in log if isinstance(e, MovementEvent) and e.destination == f"hand[{1 - p}]"]
        assert other and all(isinstance(e.destination_view, int) for e in other)
        indicator = next(e for e in log if isinstance(e, MovementEvent) and e.destination == "trump_indicator")
        assert isinstance(indicator.destination_view, tuple) and len(indicator.destination_view) == 1
        # The stock: nine cards into the talon, a count to everyone.
        talon = next(e for e in log if isinstance(e, MovementEvent) and e.destination == "talon")
        assert talon.destination_view == 9

    turned = r.rs.zones.single("trump_indicator").cards[0]

    # Exchange the trump jack — a free action: the round re-offers the leader.
    r = run(path, seed, (exchange_aid,))
    assert isinstance(r, DecisionNode)
    assert r.player == leader, "the exchange must not end the leader's turn"
    assert exchange_aid not in r.legal, "the jack is in the indicator now"
    assert marriage_aid in r.legal, "the marriage is untouched by the exchange"
    for p, log in r.obs_logs.items():
        assert AnnounceEvent(leader, "exchange_trump_jack") in log
        # The turned card leaves the indicator at identity (everyone knows
        # which card the leader took)...
        out = next(e for e in log if isinstance(e, MovementEvent) and e.source == "trump_indicator")
        assert out.source_view == (str(turned),)
        # ...and the jack arrives face up at identity (the deal's turn-up is
        # also a dst=trump_indicator event, hence the src filter).
        into = next(
            e
            for e in log
            if isinstance(e, MovementEvent) and e.source == f"hand[{leader}]" and e.destination == "trump_indicator"
        )
        assert isinstance(into.destination_view, tuple) and into.destination_view[0].startswith("J")

    # Declare the hearts marriage: a public announcement; the queen leads at
    # identity; the king is never revealed.
    r = run(path, seed, (exchange_aid, marriage_aid))
    assert isinstance(r, DecisionNode)
    assert r.player == opp, "the marriage leads its queen, ending the leader round"

    for p, log in r.obs_logs.items():
        assert AnnounceEvent(leader, "declare_marriage(hearts)") in log
        queen = next(e for e in log if isinstance(e, MovementEvent) and e.destination == "trick_pile")
        assert queen.destination_view == (str(Card("Q", "hearts")),)
    assert not any(
        str(Card("K", "hearts")) in str(e.spelled()) for e in r.obs_logs[opp]
    ), "the marriage revealed the king; only the suit is public"

    # The follower answers (greedy lowest card id), the trick resolves, and
    # the winner and loser each draw from the talon: a count to the other
    # player, identity to the drawer.
    r2 = run(path, seed, (exchange_aid, marriage_aid, r.legal[0]))
    assert isinstance(r2, DecisionNode)
    for drawer in (0, 1):
        other_log = r2.obs_logs[1 - drawer]
        draw_seen = next(
            e
            for e in other_log
            if isinstance(e, MovementEvent) and e.source == "talon" and e.destination == f"hand[{drawer}]"
        )
        assert draw_seen.source_view == 1 and draw_seen.destination_view == 1, (
            f"P{1 - drawer} saw more than a count of P{drawer}'s talon draw"
        )
        own_draw = next(
            e
            for e in r2.obs_logs[drawer]
            if isinstance(e, MovementEvent) and e.source == "talon" and e.destination == f"hand[{drawer}]"
        )
        assert isinstance(own_draw.destination_view, tuple) and len(own_draw.destination_view) == 1

    # Belt-and-braces: the opponent's rendered info state shows the leader's
    # hand and the talon as bare counts, never identity.
    info_opp = information_state(opp, r2.rs, r2.obs_logs[opp])
    n_leader = len(r2.rs.zones.instance("hand", leader).cards)
    n_talon = len(r2.rs.zones.single("talon").cards)
    assert f"hand[{leader}]=#{n_leader}" in info_opp
    assert f"talon=#{n_talon}" in info_opp
