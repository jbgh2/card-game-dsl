"""Getaway — OpenSpiel readiness.

Depth 8: Getaway sheds cards fast, so a deeper pause leaves too few
swappable hidden cards in opponents' hands.
"""

from .harness import GameSpec, NoNative, ReadinessProofs


class TestReadiness(ReadinessProofs):
    spec = GameSpec(
        "cardlang_getaway",
        "getaway.cardlang",
        outside_judge=NoNative("the registry has no trick game played to shed a hand"),
        depth=8,
        adapter_terminal_steps=130,  # greedy line measured at 89 steps
    )
