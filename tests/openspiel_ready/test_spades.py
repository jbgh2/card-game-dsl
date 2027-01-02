"""Spades — OpenSpiel readiness (harness defaults throughout)."""

from .harness import GameSpec, ReadinessProofs, Uncompared


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_spades",
        "spades.cardlang",
        outside_judge=Uncompared(
            native="spades",
            difference=(
                "the native game caps a bid so that a partnership's two never pass "
                "13, and plays one hand where ours plays on to a score; the bid order "
                "(issue #1188) and the losing floor (issue #1189) of ours are wrong "
                "first"
            ),
            issue="issue #TODO-spades",
        ),
        adapter_terminal_steps=150,  # greedy line 56-112 steps over the manifest
    )
