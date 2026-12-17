"""Whether an interpreter holds the versions requirements.txt locks.

tools/verify.sh runs this under the interpreter it chose, before the check
it was asked for, and refuses the check when this reports a difference: a
local green is evidence about the merge gate only when the two ran the same
distributions (docs/harness.md, "The physical layer"; ADR-0028).

Contract
--------
Assumes: the lock is the file tools/lock-requirements.sh writes: one
    requirement per distribution, `name==version`, with an optional
    environment marker and continuation lines holding hashes.
Establishes: every locked distribution whose marker holds for this
    interpreter is installed at exactly the locked version, or `drift`
    names it.
Illegal after: reading a green of tools/verify.sh as one taken under other
    versions than the lock's.
Held by: `read_lock` is the one reader of the lock here and refuses a line
    it cannot read (Owner Guard); tests/test_requirements_lock.py crosses
    the verdicts (Born-Green Pin, each naming its mutation).

Not checked, by design: a distribution the interpreter holds and the lock
does not name. The gate's environment is built from empty and cannot hold
one, so an undeclared import that passes here fails there, loudly.

Usage: python tools/lock_drift.py LOCK
"""

from __future__ import annotations

import shlex
import sys
from collections.abc import Callable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

try:
    from packaging.requirements import InvalidRequirement, Requirement
    from packaging.version import InvalidVersion, Version
except ModuleNotFoundError:  # the lock names `packaging`, so its absence is a difference
    if __name__ != "__main__":
        raise
    print(
        f"this environment is not the gate's: `packaging` is not installed.\n"
        f"  tools/install-locked.sh --lock-only {shlex.quote(sys.executable)}",
        file=sys.stderr,
    )
    raise SystemExit(1) from None


class UnreadableLock(Exception):
    """The lock holds a line that is no `name==version` requirement."""


@dataclass(frozen=True)
class Locked:
    name: str
    version: Version
    applies: bool


def read_lock(text: str) -> tuple[Locked, ...]:
    """Every distribution the lock names, and whether its marker holds here."""
    locked: list[Locked] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        if not raw or raw[0] in " \t#":
            continue
        line = raw.removesuffix("\\").strip()
        try:
            requirement = Requirement(line)
        except InvalidRequirement:
            raise UnreadableLock(f"line {number} is no requirement: {line}") from None
        specifiers = list(requirement.specifier)
        if len(specifiers) != 1 or specifiers[0].operator != "==" or requirement.url or requirement.extras:
            raise UnreadableLock(f"line {number} does not lock one exact version: {line}")
        applies = requirement.marker is None or requirement.marker.evaluate()
        locked.append(Locked(requirement.name, Version(specifiers[0].version), applies))
    if not locked:
        raise UnreadableLock("it names no distribution")
    return tuple(locked)


def installed_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def drift(locked: tuple[Locked, ...], installed: Callable[[str], str | None]) -> tuple[str, ...]:
    """One line per locked distribution this interpreter does not hold at the locked version."""
    lines: list[str] = []
    for entry in locked:
        if not entry.applies:
            continue
        found = installed(entry.name)
        if found is None:
            lines.append(f"{entry.name} is not installed; the lock gives {entry.version}")
            continue
        try:
            same = Version(found) == entry.version
        except InvalidVersion:
            same = False
        if not same:
            lines.append(f"{entry.name} is {found}; the lock gives {entry.version}")
    return tuple(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: lock_drift.py LOCK", file=sys.stderr)
        return 2
    lock = Path(argv[0])
    try:
        locked = read_lock(lock.read_text())
    except FileNotFoundError:
        print(f"no lock at {lock}: run from the checkout's root", file=sys.stderr)
        return 1
    except UnreadableLock as unreadable:
        print(f"{lock} cannot be read as the gate's lock: {unreadable}", file=sys.stderr)
        return 1
    lines = drift(locked, installed_version)
    if not lines:
        return 0
    print(f"this environment is not the gate's ({lock.name}):", file=sys.stderr)
    for line in lines:
        print(f"  {line}", file=sys.stderr)
    print(
        "Install the lock into it:\n"
        f"  tools/install-locked.sh --lock-only {shlex.quote(sys.executable)}\n"
        "An environment several checkouts share then holds this checkout's lock; a branch "
        "whose lock is older merges main forward.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
