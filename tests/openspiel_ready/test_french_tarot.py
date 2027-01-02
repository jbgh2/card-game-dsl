"""French Tarot — OpenSpiel readiness.

Depth 3: `pass` (action id 78) sorts below every bid (79-82), so the
harness's greedy `legal[0]` always passes, and this game's four-seat auction
ALWAYS throws the hand in at exactly 4 actions (re-dealing before-each next
hand) — the same crossed-into-a-second-deal shape as Bridge (see
test_bridge.py), confirmed directly: a field-by-field info-state diff at
depth 12 showed only the later re-dealt hands moved, via the
gather-then-shuffle the thrown-in hand's `before_each` runs. Depth 3 stays
inside the still-open first auction, before that reshuffle.

Bounded conformance walk: a game runs 36 hands of ~76 decision-picks each
(~2,740 total), and one full `pyspiel.random_sim_test` is past the whole-sim
budget (`harness.py`, `conformance_steps`; 47s, measured 2026-10-18). `tests/test_openspiel_replay.py`'s `KERNEL_GAMES` plays one reference game
to TerminalNode through the replay engine and checks its returns.
"""

from cardlang.openspiel.infostate import information_state
from cardlang.openspiel.replay import DecisionNode, load, run
from cardlang.runtime.observe import AnnounceEvent, ChoseEvent, MovementEvent

from .harness import GAMES_DIR, GameSpec, NoNative, ReadinessProofs, greedy_pick


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_french_tarot",
        "french-tarot.cardlang",
        outside_judge=NoNative(
            reason=(
                "tarok is the Slovenian game: 54 cards, contracts and announcements "
                "of its own, and no chien or target set by the bouts held"
            ),
        ),
        depth=3,
        # The plain `legal[0]` line bids garde at the first ask (`bid_garde`
        # sorts first) and the next seat garde contre, so every hand is
        # played out: 2,736 steps on every manifest seed, past any affordable
        # cap. Preferring `pass` throws every hand in — 144 auction actions
        # and no card played — which is the line the adapter walk affords.
        # The provenance walk is the plain line, which the preference does
        # not steer, and that line plays out, so it needs no opening.
        greedy_prefers=("pass",),
        conformance_steps=240,  # bid_petite, the last new verb, at step 153
        conformance_verbs_unreached=(
            ("bid_garde_sans", ("the auction's third level is legal only over "
                               "a standing garde, which the seed-7 line never "
                               "holds when a seat would bid it; the 40-seed "
                               "sweep in tests/test_playout_french_tarot.py "
                               "bids the ladder")),
        ),
        adapter_terminal_steps=200,  # greedy line measured at 144 steps
    )


def test_discard_derives_hidden_observations() -> None:
    """French Tarot's chien discard is the fidelity stage's payoff: a
    genuinely HIDDEN reroute (`discard[player]`, not the public captured
    pile the byte-identical migration used). Drives a hand to a Petite
    contract — seat 2 (the opener) takes the ONLY bid (`bid_petite`, forced
    at the very first decision, since greedy `legal[0]` always picks `pass`
    first — the same reason `test_french_tarot_auction.py` and this module's
    depth-3 rationale both note); every later seat then passes under
    `legal[0]`, confirmed by direct probe — and inspects the chien merge and
    the discard directly, rather than relying only on the harness's
    swap-based leak-closure proof (which never positively confirms an
    event's *shape*, per the Pinochle/Stud precedent).

    This line takes the PREFERRED discard branch (six plain non-Kings exist
    on every manifest seed), so every discard event below is count-only to a
    defender. The forced branch is the game's one deliberate exception to
    that concealment: its topping-up atouts arrive in `shown_atouts` with
    identity to every seat before joining the hidden discard. No natural
    seed reaches it, so this module's driven line never will; the branch is
    proven end to end (offer, per-observer arrivals, conservation) by the
    stacked-deal witness in tests/test_playout_french_tarot.py.
    """
    path = str(GAMES_DIR / "french-tarot.cardlang")
    _game, space = load(path)
    seed = 0

    history: list[int] = []
    r = run(path, seed, ())
    assert isinstance(r, DecisionNode)
    taker = r.player  # the opener; the only bidder under this driving policy
    bid_petite_aid = space.encode(("bid_petite", None))
    assert bid_petite_aid in r.legal, "bid_petite must be legal at the first turn"
    history.append(bid_petite_aid)
    r = run(path, seed, tuple(history))
    assert isinstance(r, DecisionNode)

    # Three remaining auction passes (driven: a higher bid sorts first among
    # the later seats' candidates), then the six discard picks as `legal[0]`.
    passing = space.encode(("pass", None))
    for step in range(9):
        history.append(passing if step < 3 else r.legal[0])
        nxt = run(path, seed, tuple(history))
        assert isinstance(nxt, DecisionNode), "the hand ended before the discard completed"
        r = nxt
    assert r.player == taker, "the taker leads the first trick next"

    taker_log = r.obs_logs[taker]
    defender = next(p for p in r.obs_logs if p != taker)
    defender_log = r.obs_logs[defender]

    # The auction is public: every log hears the bid and every pass.
    for p, log in r.obs_logs.items():
        assert AnnounceEvent(taker, "bid_petite") in log, f"P{p} never heard the bid"
        for other in range(4):
            if other != taker:
                assert AnnounceEvent(other, "pass") in log, f"P{p} never heard P{other} pass"

    # The chien merge (`chien` -> `hand[taker]`): count-only to a defender on
    # BOTH sides (the chien's own projection is count-only to everyone), but
    # identity into the taker's own hand.
    chien_to_defender = next(
        e for e in defender_log if isinstance(e, MovementEvent) and e.source == "chien"
    )
    assert chien_to_defender.source_view == 6 and chien_to_defender.destination_view == 6

    chien_to_taker = next(
        e for e in taker_log if isinstance(e, MovementEvent) and e.source == "chien"
    )
    assert isinstance(chien_to_taker.destination_view, tuple) and len(chien_to_taker.destination_view) == 6

    # The six discard picks surface as six "chose" events in the taker's log
    # only (the choice values themselves must never appear as another
    # player's "chose" — perfect recall of one's own decisions only).
    discarded = {e.value for e in taker_log if isinstance(e, ChoseEvent)} - {"bid_petite"}
    assert len(discarded) == 6, discarded
    for p, log in r.obs_logs.items():
        if p == taker:
            continue
        leaked = [e for e in log if isinstance(e, ChoseEvent) and e.value in discarded]
        assert not leaked, f"P{p} observed the taker's private discard choice: {leaked}"

    # The discard movement itself (`hand[taker]` -> `discard[taker]`) — the
    # fidelity payoff — is count-only to a defender on BOTH sides, never the
    # old public-captured-pile leak.
    discard_to_defender = next(
        e for e in defender_log if isinstance(e, MovementEvent) and e.destination == f"discard[{taker}]"
    )
    assert discard_to_defender.source == f"hand[{taker}]"
    assert discard_to_defender.source_view == 6, "source (hand) must be count-only to a defender"
    assert discard_to_defender.destination_view == 6, "dest (discard) must be count-only to a defender"

    # The taker sees identity on both sides of their own discard, the same
    # six cards leaving one zone and landing in the other.
    discard_to_taker = next(
        e for e in taker_log if isinstance(e, MovementEvent) and e.destination == f"discard[{taker}]"
    )
    assert isinstance(discard_to_taker.source_view, tuple) and len(discard_to_taker.source_view) == 6
    assert isinstance(discard_to_taker.destination_view, tuple) and len(discard_to_taker.destination_view) == 6
    assert set(discard_to_taker.source_view) == set(discard_to_taker.destination_view) == discarded

    # Info state: a defender's rendering is a bare count; the taker's shows
    # the six actual identities.
    defender_info = information_state(defender, r.rs, r.obs_logs[defender])
    assert f"discard[{taker}]=#6" in defender_info

    taker_info = information_state(taker, r.rs, r.obs_logs[taker])
    assert f"discard[{taker}]=#6" not in taker_info
    assert f"discard[{taker}]=[" in taker_info


def test_the_preferred_line_never_reaches_the_trick_pile() -> None:
    """The measurement behind the spec's `greedy_prefers`, executed here
    rather than asserted in a comment.

    The declared preference is `pass`, so the preferred line throws every
    hand in and the whole 36-hand match is 144 auction actions with no card
    ever played -- the line the adapter walk affords. The provenance walk is
    the plain `legal[0]` line, which the preference does not steer
    (`GameSpec.greedy_prefers`), and that line bids garde at the first ask
    and plays out, so the provenance certificate needs no opening;
    `test_provenance_openings.py` holds the spec to declaring none.

    red under: empty the spec's `greedy_prefers` — the plain line bids garde
    and reaches a trick inside the walk.
    """
    from cardlang.openspiel.replay import DecisionNode

    path = str(GAMES_DIR / "french-tarot.cardlang")
    _game, space = load(path)
    history: list[int] = []
    r = run(path, 3, ())
    steps = 0
    while isinstance(r, DecisionNode) and steps < 400:
        assert not r.rs.zones.single("trick_pile").arrivals, (
            f"step {steps}: the preferred line reached a trick after all -- "
            f"the spec's account of `greedy_prefers` is stale"
        )
        history.append(greedy_pick(space, list(r.legal), TestReadiness.spec.greedy_prefers))
        r = run(path, 3, tuple(history))
        steps += 1
    assert steps == 144, f"the preferred line is {steps} actions, not 144"
