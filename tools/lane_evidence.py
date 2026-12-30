"""The lane-evidence report: for every Merge Lane B row of the lane table,
the evidence a widening change cites (docs/harness.md, "The pilot posture"):
the merges of that class since its last assignment, and what followed them.
It is PRINTED, never written, and it is a report, never a gate: it moves no
class, and it rules neither what counts as a defect nor how many clean
merges earn a letter. Both are the operator's, so every defect candidate is
counted on its own.

Run: `python -m tools.lane_evidence [--ref origin/main]`

Per row it prints the commit at which the row's paths took their lane, the
pull-request merges on the ref's first-parent line after that commit that
touch those paths, how many of those the row held ALONE (no other B row, no
file outside the table, no grammar file), each DEFECT_KINDS candidate, and
how many reviewed merges were merged at the head the review read. Under the
rows it prints every combination of rows that held a merge, with the merges
a joint move of that combination would free -- the rows change together, so
a row's own count overstates what moving it alone would release.

A merge is matched against the table as the ref holds it, and a row holds
its lane from the oldest table of the unbroken run in which none of its
globs sits at another lane (a glob an older table does not list was at
Merge Lane B there, by the missing-class rule); a row sharing a
glob with a softer row is counted whole, as `tools/lane-of.sh` classifies
it, and its counts are upper bounds on the stricter class.

Contract (decisions.md "Closed-domain completeness")
---------------------------------------------------
Assumes:      the ref's first-parent history, the lane table at each commit
              of docs/harness.md on it as `tools/lane-of.sh --all-rows`
              parses it, and the tracker's merged pull requests (with their
              comments) and `bug` issues -- nothing maintained by hand.
Establishes:  a deterministic text for a given history and tracker state:
              every B row exactly once, in table order; every defect
              candidate under its own DEFECT_KINDS column.
Now illegal:  a copy of this output under version control; a second parser
              of the lane table; a listing read short -- a page limit met or
              a comment thread longer than was fetched raises ReportError.
Held by:      Derived and Pinned (tests/test_lane_evidence_report.py).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Any, Literal, Mapping, Optional, Sequence, get_args

from tools import review_record as rr

REPO = "jbgh2/card-game-dsl"
ROOT = pathlib.Path(__file__).resolve().parent.parent
TABLE_PATH = "docs/harness.md"
NO_PATH = "—"
UNMAPPED = "no lane row"
ISSUE_LIMIT = 5000

DefectKind = Literal["reverted", "bug-cited", "fix-cited"]
ReviewState = Literal["merged head", "older head", "no record"]
DEFECT_KINDS: tuple[DefectKind, ...] = get_args(DefectKind)
REVIEW_STATES: tuple[ReviewState, ...] = get_args(ReviewState)

_REVERT_COMMIT_RE = re.compile(r"This reverts commit ([0-9a-f]{40})")
_CITED_SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
_FIX_VERBS = r"\b(?:fix(?:es|ed)?|repairs?|regress\w*\s+(?:from|in|by)|introduced\s+(?:by|in)|follow[- ]up\s+(?:to|on))"


def _citing(repo: str) -> dict[DefectKind, re.Pattern[str]]:
    """Each citing pattern over the one spelling set of a pull request of
    `repo`: `#N`, `owner/name#N`, and its pull or issue URL."""
    name = re.escape(repo)
    number = rf"(?:(?<![\w/.-])(?:{name})?#|https://github\.com/{name}/(?:pull|issues)/)(\d+)\b"
    return {
        "reverted": re.compile(r"\bReverts\s+" + number),
        "bug-cited": re.compile(number),
        "fix-cited": re.compile(_FIX_VERBS + r"\s+(?:PR\s+)?" + number, re.IGNORECASE),
    }


class ReportError(Exception):
    """An input the report cannot read whole."""


@dataclass(frozen=True)
class Row:
    lane: str
    cls: str
    globs: tuple[str, ...]


@dataclass(frozen=True)
class Commit:
    sha: str
    date: str
    body: str


@dataclass(frozen=True)
class Merge:
    sha: str
    pr: int
    merged_at: str
    files: tuple[str, ...]


@dataclass(frozen=True)
class PullRequest:
    number: int
    merge_sha: str
    head: str
    merged_at: str
    body: str


@dataclass(frozen=True)
class Issue:
    number: int
    created_at: str
    body: str


@dataclass(frozen=True)
class Held:
    grammar: bool
    held: frozenset[str]


def parse_rows(text: str) -> tuple[Row, ...]:
    """The lane table from `tools/lane-of.sh --all-rows`: one Row per class, in table order."""
    globs: dict[tuple[str, str], list[str]] = {}
    for line in text.splitlines():
        fields = line.split("\t")
        if len(fields) != 3:
            raise ReportError(f"a lane row is three fields, tab-separated; read {line!r}")
        lane, glob, cls = fields
        found = globs.setdefault((lane, cls), [])
        if glob != NO_PATH:
            found.append(glob)
    if not globs:
        raise ReportError("no rows: the lane table is absent or moved")
    return tuple(Row(lane, cls, tuple(g)) for (lane, cls), g in globs.items())


def _regex(glob: str) -> re.Pattern[str]:
    parts = [".*" if p == "**" else "[^/]*" if p == "*" else re.escape(p) for p in re.split(r"(\*\*|\*)", glob)]
    return re.compile("".join(parts) + r"\Z")


def held_rows(files: Sequence[str], rows: Sequence[Row]) -> Held:
    """The B rows a diff is held by, as `tools/lane-of.sh` classifies each file."""
    patterns = [(row, _regex(g)) for row in rows for g in row.globs]
    grammar = False
    held: set[str] = set()
    for path in files:
        matched = [row for row, pattern in patterns if pattern.match(path)]
        if not matched:
            held.add(UNMAPPED)
            continue
        strictest = min(row.lane for row in matched)
        grammar = grammar or strictest == "A"
        if strictest == "B":
            held.update(row.cls for row in matched if row.lane == "B")
    return Held(grammar, frozenset(held))


def assignments(history: Sequence[tuple[str, Optional[Sequence[Row]]]], rows: Sequence[Row]) -> dict[str, str]:
    """For each pathed B row, the oldest commit of the newest unbroken run of
    tables (newest first; None where the table is absent) in which none of
    the row's globs sits at another lane only. A glob a table does not list
    is at Merge Lane B there, by the missing-class rule."""
    out: dict[str, str] = {}
    for row in rows:
        if row.lane != "B" or not row.globs:
            continue
        for sha, table in history:
            if table is None:
                break
            at_b = {g for r in table if r.lane == "B" for g in r.globs}
            elsewhere = {g for r in table if r.lane != "B" for g in r.globs} - at_b
            if elsewhere & set(row.globs):
                break
            out[row.cls] = sha
        if row.cls not in out:
            raise ReportError(f"the newest table in the history does not hold {row.cls!r} at Merge Lane B")
    return out


def defects(
    merges: Sequence[Merge],
    commits: Sequence[Commit],
    prs: Sequence[PullRequest],
    bugs: Sequence[Issue],
    repo: str = REPO,
) -> dict[DefectKind, dict[int, tuple[str, ...]]]:
    """Each defect candidate, keyed by the merged pull request it is charged to."""
    by_sha = {m.sha: m for m in merges}
    by_pr = {m.pr: m for m in merges}
    found: dict[DefectKind, dict[int, list[str]]] = {kind: {} for kind in DEFECT_KINDS}
    citing = _citing(repo)

    def charge(kind: DefectKind, merge: Merge, evidence: str) -> None:
        cited = found[kind].setdefault(merge.pr, [])
        if evidence not in cited:
            cited.append(evidence)

    for commit in commits:
        for sha in _REVERT_COMMIT_RE.findall(commit.body):
            if sha in by_sha:
                charge("reverted", by_sha[sha], commit.sha[:12])
    by_body: tuple[DefectKind, ...] = ("reverted", "fix-cited")
    for pr in prs:
        for kind in by_body:
            for number in citing[kind].findall(pr.body):
                target = by_pr.get(int(number))
                if target is not None and pr.merged_at > target.merged_at:
                    charge(kind, target, f"#{pr.number}")
    for bug in bugs:
        cited = {by_pr[int(n)] for n in citing["bug-cited"].findall(bug.body) if int(n) in by_pr}
        for token in _CITED_SHA_RE.findall(bug.body):
            cited.update(m for m in merges if m.sha.startswith(token))
        for target in sorted(cited, key=lambda m: m.pr):
            if bug.created_at > target.merged_at:
                charge("bug-cited", target, f"#{bug.number}")
    return {kind: {pr: tuple(ev) for pr, ev in charged.items()} for kind, charged in found.items()}


def review_state(head: str, comments: Sequence[Mapping[str, Any]]) -> ReviewState:
    """Whether a review on record read the head that was merged, an older head
    only, or nothing. Review Records are read as `tools/review_record.py`
    parses them, and the Codex review state is read by its reader there, so a
    review the merge gate would not read at the head is not one here."""
    heads: set[str] = set()
    for comment in comments:
        body = str(comment.get("body") or "")
        match = rr._RECORD_RE.match(body)
        if match and comment.get("author_association") in rr.TRUSTED_ASSOCIATIONS:
            try:
                heads.add(rr.parse_record(match.group(1), int(comment.get("id") or 0)).head)
            except rr.Unreadable:
                pass
    _, _, codex = rr._codex_lines([dict(c) for c in comments], head)
    if codex is not None:
        heads.add(codex)
    if head in heads:
        return "merged head"
    return "older head" if heads else "no record"


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def render(
    rows: Sequence[Row],
    commits: Sequence[Commit],
    merges: Sequence[Merge],
    assigned: Mapping[str, str],
    found: Mapping[DefectKind, Mapping[int, Sequence[str]]],
    reviews: Mapping[int, str],
    *,
    ref: str,
) -> str:
    order = {c.sha: i for i, c in enumerate(commits)}
    dates = {c.sha: c.date for c in commits}
    for cls, sha in assigned.items():
        if sha not in order:
            raise ReportError(f"{cls!r} was assigned at {sha[:12]}, which is not on {ref}'s first-parent line")
    held = {m.pr: held_rows(m.files, rows) for m in merges}
    softer = {g for r in rows if r.lane > "B" for g in r.globs}

    def since(classes: frozenset[str]) -> list[Merge]:
        start = max((order[assigned[c]] for c in classes if c in assigned), default=-1)
        return [m for m in merges if order[m.sha] > start]

    lines = [
        f"Lane evidence for {ref}: Merge Lane B rows of {TABLE_PATH}, \"The Merge Lanes\"",
        "",
        "class | lane held since | merges since | held alone | "
        + " | ".join(DEFECT_KINDS)
        + " | merged at the reviewed head | note",
    ]
    for row in rows:
        if row.lane != "B":
            continue
        if not row.globs:
            lines.append(f"{row.cls} | no path: the class binds through judgment, so no merge is derivable")
            continue
        mine = [m for m in since(frozenset({row.cls})) if row.cls in held[m.pr].held]
        alone = [m for m in mine if held[m.pr] == Held(False, frozenset({row.cls}))]
        reviewed = [m for m in mine if reviews.get(m.pr, "no record") != "no record"]
        at_head = [m for m in reviewed if reviews[m.pr] == "merged head"]
        cells = [
            f"{dates[assigned[row.cls]]} {assigned[row.cls][:12]}",
            str(len(mine)),
            str(len(alone)),
            *(str(sum(m.pr in found[kind] for m in mine)) for kind in DEFECT_KINDS),
            f"{len(at_head)} of {len(reviewed)}",
            "upper bound: shares its paths with a softer row" if softer & set(row.globs) else "",
        ]
        lines.append(f"{row.cls} | " + " | ".join(cells).rstrip())

    combos = Counter(h.held for h in held.values() if h.held and not h.grammar)
    lines += ["", "merges held by exactly this combination | freed if the combination moved together | combination"]
    counted = []
    for combo in combos:
        window = [m for m in since(combo) if not held[m.pr].grammar and held[m.pr].held]
        exact = sum(held[m.pr].held == combo for m in window)
        freed = sum(held[m.pr].held <= combo for m in window)
        counted.append((-freed, -exact, sorted(combo)))
    lines += [f"  {-exact} | {-freed} | " + " + ".join(names) for freed, exact, names in sorted(counted)]

    merged = {m.sha for m in merges}
    strays = sum(c.sha not in merged for c in commits)
    grammar = sum(h.grammar for h in held.values())
    free = sum(not h.held and not h.grammar for h in held.values())
    lines += [
        "",
        f"{_n(len(merges), 'pull-request merge', 'pull-request merges')} on {ref}'s first-parent line.",
        f"{_n(strays, 'first-parent commit on main is', 'first-parent commits on main are')} no pull request's merge"
        " and not counted.",
        f"{_n(grammar, 'merge', 'merges')} touched the grammar (Merge Lane A): counted for the rows touched, never"
        " as held alone, and in no combination.",
        f"{_n(free, 'merge was', 'merges were')} held by no B row.",
        f"'{UNMAPPED}' is a file the table names nowhere (the missing-class rule: Merge Lane B).",
        "Defect candidates are counted apart and unruled: reverted = a later commit or pull request reverts the"
        " merge; bug-cited = a later `bug` issue names the pull request or its merge commit; fix-cited = a later"
        " merged pull request says it fixes, follows up or regressed from it.",
    ]
    return "\n".join(lines) + "\n"


def _run(args: Sequence[str], stdin: Optional[str] = None) -> str:
    done = subprocess.run(list(args), cwd=ROOT, input=stdin, capture_output=True, text=True)
    if done.returncode != 0:
        raise ReportError(f"{' '.join(args[:4])} failed: {done.stderr.strip()}")
    return done.stdout


def _table_at(sha: str) -> Optional[tuple[Row, ...]]:
    text = subprocess.run(["git", "show", f"{sha}:{TABLE_PATH}"], cwd=ROOT, capture_output=True, text=True)
    if text.returncode != 0:
        return None
    done = subprocess.run(
        ["bash", str(ROOT / "tools/lane-of.sh"), "--all-rows", "/dev/stdin"],
        cwd=ROOT, input=text.stdout, capture_output=True, text=True,
    )
    return parse_rows(done.stdout) if done.returncode == 0 and done.stdout.strip() else None


_QUERY = """query($endCursor:String){repository(owner:"%s",name:"%s"){pullRequests(states:MERGED,baseRefName:"main",
first:50,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{number body mergedAt headRefOid mergeCommit{oid}
comments(last:100){totalCount nodes{databaseId body authorAssociation updatedAt author{login __typename}}}}}}}"""


def _tracker(repo: str) -> tuple[list[PullRequest], dict[int, list[dict[str, Any]]], list[Issue]]:
    owner, name = repo.split("/")
    pages = json.loads(_run(["gh", "api", "graphql", "--paginate", "--slurp", "-f", "query=" + _QUERY % (owner, name)]))
    prs: list[PullRequest] = []
    comments: dict[int, list[dict[str, Any]]] = {}
    for page in pages:
        for node in page["data"]["repository"]["pullRequests"]["nodes"]:
            thread = node["comments"]
            if thread["totalCount"] > len(thread["nodes"]):
                raise ReportError(f"pull request #{node['number']} has more comments than were read")
            if not node["mergeCommit"]:
                continue
            prs.append(
                PullRequest(node["number"], node["mergeCommit"]["oid"], node["headRefOid"], node["mergedAt"], node["body"] or "")
            )
            comments[node["number"]] = [
                {
                    "id": c["databaseId"],
                    "body": c["body"],
                    "author_association": c["authorAssociation"],
                    "updated_at": c["updatedAt"],
                    "user": {
                        "login": (c["author"] or {}).get("login", "")
                        + ("[bot]" if (c["author"] or {}).get("__typename") == "Bot" else ""),
                        "type": (c["author"] or {}).get("__typename"),
                    },
                }
                for c in thread["nodes"]
            ]
    listed = json.loads(
        _run(["gh", "issue", "list", "--repo", repo, "--label", "bug", "--state", "all", "--limit", str(ISSUE_LIMIT),
              "--json", "number,createdAt,body"])
    )
    if len(listed) >= ISSUE_LIMIT:
        raise ReportError(f"the bug listing met its limit of {ISSUE_LIMIT}: it may be short")
    return prs, comments, [Issue(i["number"], i["createdAt"], i["body"] or "") for i in listed]


def report(ref: str, repo: str) -> str:
    rows = _table_at(ref)
    if rows is None:
        raise ReportError(f"no lane table at {ref}:{TABLE_PATH}")
    shas = _run(["git", "log", "--first-parent", "--format=%H", ref, "--", TABLE_PATH]).split()
    assigned = assignments([(sha, _table_at(sha)) for sha in shas], rows)
    log = _run(["git", "log", "--first-parent", "--reverse", "--format=%H%x1f%cs%x1f%B%x1e", ref])
    commits = [Commit(*entry.strip("\n").split("\x1f", 2)) for entry in log.split("\x1e") if entry.strip()]
    on_main = {c.sha: c for c in commits}
    prs, comments, bugs = _tracker(repo)
    merges = [
        Merge(
            p.merge_sha, p.number, p.merged_at,
            tuple(_run(["git", "diff", "--name-only", "--no-renames", f"{p.merge_sha}^1", p.merge_sha]).split("\n")[:-1]),
        )
        for p in prs
        if p.merge_sha in on_main
    ]
    reviews = {p.number: review_state(p.head, comments[p.number]) for p in prs}
    return render(rows, commits, merges, assigned, defects(merges, commits, prs, bugs, repo), reviews, ref=ref)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--ref", default="origin/main")
    parser.add_argument("--repo", default=REPO)
    args = parser.parse_args(argv)
    try:
        sys.stdout.write(report(args.ref, args.repo))
    except ReportError as err:
        print(f"lane-evidence: {err}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
