"""The lane-evidence report (`tools/lane_evidence.py`) can fail.

Completeness ledger (decisions.md "Closed-domain completeness")
-----------------------------------------------------------------
property:   every Merge Lane B row of the lane table appears exactly once
            with the evidence docs/harness.md, "The pilot posture", says a
            widening change cites: the commit its paths took their lane, the
            pull-request merges on main after that commit that touch them,
            and each DEFECT_KINDS candidate counted on its own; beside it,
            the merges the row held alone and every combination of rows that held a merge, since a row
            that never merges alone cannot be widened alone.
domain:     row kinds -- a pathed B row, a B row sharing a glob with a softer
            row, a B row with no path, the grammar row, softer rows, and
            files in no row; merge kinds -- one row, several rows, a grammar
            file, an empty diff, a file in no row, a merge at or before the
            assignment, a first-parent commit that is no pull request's
            merge; DEFECT_KINDS; REVIEW_STATES. Synthetic tables, histories
            and tracker listings built here, so no cell depends on what the
            tree or the tracker holds today; the tree-facing pin is that
            every B row of the real table renders.
registry:   rows: `tools/lane-of.sh --all-rows` (the one parser of the
            table); defect candidates: `tools.lane_evidence.DEFECT_KINDS`;
            review states: `tools.lane_evidence.REVIEW_STATES`.
held by:    Derived and Pinned -- the rows derive from the table through its
            one parser, the grid below derives its cells from DEFECT_KINDS
            and REVIEW_STATES, and this module pins them.
does not prove:  that any class has earned a lane: the threshold and which
            candidates count as a defect are the operator's rulings, and the
            report prints every candidate apart until they are made; that a
            candidate IS a defect -- a bug that cites a pull request as
            context is counted, which errs toward not widening and is the
            wall; that a defect fixed forward with no citation is seen; that
            a merge counted for a row sharing its paths with a softer row
            belonged to the stricter one, so that count is an upper bound;
            that a glob an older table did not list was operator-merged then
            -- it is read as Merge Lane B by the missing-class rule, and a
            broader softer glob that covered it is not seen;
            that a zero under fix-cited means no follow-up fix: pull request
            bodies here seldom name the pull request they repair;
            that the paths a row held when an old merge landed are the paths
            it holds now -- merges are matched against the table as it
            stands.
"""

from __future__ import annotations

import json
import pathlib
import subprocess

import pytest

from tools import lane_evidence as le
from tools import review_record

ROOT = pathlib.Path(__file__).resolve().parent.parent

TABLE = "\n".join(
    [
        "A\tgrammar/**\tGrammar",
        "B\tengine/**\tEngine",
        "B\tdocs/*.md\tDocs",
        "B\ttests/**\tTests, strict",
        "C\ttests/**\tTests, coverage",
        "C\tgames/**\tGames",
        "B\t" + le.NO_PATH + "\tTracker structure",
    ]
)
ROWS = le.parse_rows(TABLE)


def _commit(sha: str, body: str = "") -> le.Commit:
    return le.Commit(sha=_sha(sha), date="2026-01-01", body=body)


def _sha(name: str) -> str:
    return name.encode().hex().ljust(40, "0")


def test_rows_keep_their_globs_and_a_pathless_row_has_none() -> None:
    by_class = {r.cls: r for r in ROWS}
    assert by_class["Engine"] == le.Row("B", "Engine", ("engine/**",))
    assert by_class["Tracker structure"].globs == ()
    with pytest.raises(le.ReportError, match="no rows"):
        le.parse_rows("")
    with pytest.raises(le.ReportError, match="three fields"):
        le.parse_rows("B\tonly-two")


@pytest.mark.parametrize(
    ("files", "grammar", "held"),
    [
        (["engine/a.py"], False, {"Engine"}),
        (["engine/a.py", "docs/x.md", "tests/t.py"], False, {"Engine", "Docs", "Tests, strict"}),
        (["docs/sub/x.md"], False, {le.UNMAPPED}),  # * does not cross a slash
        (["games/g.cardlang"], False, set()),
        (["grammar/g.lark", "engine/a.py"], True, {"Engine"}),
        ([], False, set()),
        (["stray.txt", "games/g.cardlang"], False, {le.UNMAPPED}),
    ],
)
def test_a_merge_is_held_by_the_b_rows_it_touches(files: list[str], grammar: bool, held: set[str]) -> None:
    pins = le.held_rows(files, ROWS)
    assert (pins.grammar, set(pins.held)) == (grammar, held)


def test_assignment_is_the_oldest_table_holding_the_rows_paths_at_its_lane() -> None:
    softer = le.parse_rows(TABLE.replace("B\tengine/**\tEngine", "C\tengine/**\tEngine"))
    reworded = le.parse_rows(TABLE.replace("B\tengine/**\tEngine", "B\tengine/**\tThe engine"))
    unlisted = tuple(r for r in ROWS if r.cls != "Docs")
    history = [("h4", ROWS), ("h3", reworded), ("h2", softer), ("h1", unlisted), ("h0", None)]
    got = le.assignments(history, ROWS)
    assert got["Engine"] == "h3"  # a reword keeps the lane; the softer table ends the run
    assert got["Docs"] == "h1"  # unlisted is Merge Lane B (the missing-class rule); the table is absent at h0
    assert got["Tests, strict"] == "h1"  # sharing a glob with a softer row is not sitting at the softer lane
    assert "Tracker structure" not in got
    with pytest.raises(le.ReportError, match="newest"):
        le.assignments([("h4", softer)], ROWS)


def test_defect_kinds_are_counted_apart_and_only_after_the_merge() -> None:
    merges = [le.Merge(_sha("m1"), 10, "2026-01-02", ("engine/a.py",)), le.Merge(_sha("m2"), 11, "2026-01-05", ("docs/x.md",))]
    commits = [_commit("m1"), _commit("m2"), _commit("r1", "This reverts commit " + _sha("m1") + ".")]
    prs = [
        le.PullRequest(10, _sha("m1"), "h10", "2026-01-02", ""),
        le.PullRequest(11, _sha("m2"), "h11", "2026-01-05", "Fixes #10, and see #10 again"),
        le.PullRequest(12, _sha("m3"), "h12", "2026-01-06", "Reverts jbgh2/card-game-dsl#11"),
        le.PullRequest(9, _sha("m0"), "h9", "2026-01-01", "fixes #10"),  # older than what it names
    ]
    bugs = [
        le.Issue(20, "2026-01-03", "broke in #10; also " + _sha("m2")[:9]),  # m2 merged later: no charge
        le.Issue(21, "2026-01-06", "see #11 and #110 and x#10"),
        le.Issue(22, "2026-01-01", "#10"),
    ]
    got = le.defects(merges, commits, prs, bugs)
    assert set(got) == set(le.DEFECT_KINDS)
    assert got["reverted"] == {10: (_sha("r1")[:12],), 11: ("#12",)}
    assert got["bug-cited"] == {10: ("#20",), 11: ("#21",)}
    assert got["fix-cited"] == {10: ("#11",)}


@pytest.mark.parametrize("state", le.REVIEW_STATES)
def test_review_state_cell(state: str) -> None:
    head, old = "a" * 40, "b" * 40

    def record(sha: str) -> dict[str, object]:
        payload = json.dumps({"head_sha": sha, "tier": "Standard", "confirmed": 0, "artifact_gate": "present"})
        return {
            "id": 1,
            "updated_at": "2026-01-01",
            "author_association": "OWNER",
            "user": {"login": "someone", "type": "User"},
            "body": "<!-- cardlang-review-record:v2 " + payload + " -->",
        }

    comments: dict[str, list[dict[str, object]]] = {"merged head": [record(old), record(head)], "older head": [record(old)], "no record": [{"id": 2, "body": "lgtm"}]}
    assert le.review_state(head, comments[state]) == state


def test_a_record_from_an_untrusted_author_is_no_record() -> None:
    head = "a" * 40
    body = "<!-- cardlang-review-record:v2 " + json.dumps(
        {"head_sha": head, "tier": "Quick", "confirmed": 0, "artifact_gate": "present"}
    ) + " -->"
    assert le.review_state(head, [{"id": 1, "author_association": "NONE", "body": body}]) == "no record"


def _report() -> str:
    commits = [_commit(n) for n in ("c0", "m1", "m2", "m3", "m4", "d1", "m5")]
    merges = [
        le.Merge(_sha("m1"), 1, "2026-01-01", ("engine/a.py",)),  # at the assignment commit: not since
        le.Merge(_sha("m2"), 2, "2026-01-02", ("engine/a.py",)),
        le.Merge(_sha("m3"), 3, "2026-01-03", ("engine/b.py", "tests/t.py")),
        le.Merge(_sha("m4"), 4, "2026-01-04", ("grammar/g.lark", "engine/a.py")),
        le.Merge(_sha("m5"), 5, "2026-01-05", ()),
    ]
    assigned = {"Engine": _sha("m1"), "Docs": _sha("c0"), "Tests, strict": _sha("c0")}
    found: dict[le.DefectKind, dict[int, tuple[str, ...]]] = {"reverted": {2: ("abc",)}, "bug-cited": {}, "fix-cited": {3: ("#4",)}}
    reviews = {1: "no record", 2: "merged head", 3: "older head", 4: "no record", 5: "no record"}
    return le.render(ROWS, commits, merges, assigned, found, reviews, ref="main")


def test_report_counts_since_assignment_held_alone_and_each_combination() -> None:
    text = _report()
    engine = next(line for line in text.splitlines() if line.startswith("Engine"))
    # merges since m1: m2, m3, m4; alone: m2 (m3 rides with tests, m4 with the grammar)
    assert engine.split("|")[2:8] == [" 3 ", " 1 ", " 1 ", " 0 ", " 1 ", " 1 of 2 "]
    tests_row = next(line for line in text.splitlines() if line.startswith("Tests, strict"))
    assert "upper bound" in tests_row
    assert next(line for line in text.splitlines() if line.startswith("Tracker structure")).count("no path") == 1
    assert "Engine + Tests, strict" in text
    assert "2 first-parent commits on main are no pull request's merge" in text
    assert "1 merge touched the grammar" in text
    assert "Games" not in text


def test_report_text_is_deterministic() -> None:
    assert _report() == _report()


def test_every_b_row_of_the_real_table_renders() -> None:
    done = subprocess.run(
        ["bash", str(ROOT / "tools/lane-of.sh"), "--all-rows"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    rows = le.parse_rows(done.stdout)
    b_rows = [r for r in rows if r.lane == "B"]
    assert any(not r.globs for r in b_rows), "the table's pathless B row is gone: the report's no-path arm is dead"
    assigned = {r.cls: _sha("c0") for r in b_rows if r.globs}
    text = le.render(rows, [_commit("c0")], [], assigned, {k: {} for k in le.DEFECT_KINDS}, {}, ref="main")
    for row in b_rows:
        assert sum(line.startswith(row.cls + " ") for line in text.splitlines()) == 1, row.cls


def test_lane_of_rows_is_unchanged_by_the_pathless_rows() -> None:
    def run(flag: str) -> list[str]:
        done = subprocess.run(
            ["bash", str(ROOT / "tools/lane-of.sh"), flag], cwd=ROOT, capture_output=True, text=True, check=True
        )
        return done.stdout.splitlines()

    plain, every = run("--rows"), run("--all-rows")
    assert plain == [line for line in every if line.split("\t")[1] != le.NO_PATH]
    assert len(every) > len(plain)


def test_a_file_takes_its_strictest_row_only() -> None:
    rows = le.parse_rows("A\tsrc/**\tGrammar\nB\tsrc/*.py\tEngine\nC\tsrc/*.py\tSofter")
    assert le.held_rows(["src/a.py"], rows) == le.Held(True, frozenset())


@pytest.mark.parametrize(
    ("status", "state"),
    [("completed", "merged head"), ("in_progress", "no record"), ("failed", "no record")],
)
def test_a_codex_review_counts_only_once_completed(status: str, state: str) -> None:
    head = "a" * 40
    marker = json.dumps({"code_review": {"commit_sha": head, "status": status, "has_unresolved_findings": False}})
    comment = {
        "id": 1,
        "updated_at": "2026-01-01",
        "user": {"login": review_record.CODEX_LOGIN, "type": "Bot"},
        "body": "<!-- codex-review-state:v1 " + marker + " -->",
    }
    assert le.review_state(head, [comment]) == state


@pytest.mark.parametrize(
    ("text", "cited"),
    [
        ("#10", True),
        (le.REPO + "#10", True),
        ("https://github.com/" + le.REPO + "/pull/10", True),
        ("https://github.com/" + le.REPO + "/issues/10", True),
        ("other/repo#10", False),
        ("https://github.com/other/repo/pull/10", False),
        ("x" + le.REPO + "#10", False),
        ("#100", False),
        ("https://github.com/" + le.REPO + "/pull/100", False),
    ],
)
def test_every_citing_pattern_reads_the_same_spellings_of_a_pull_request(text: str, cited: bool) -> None:
    merges = [le.Merge(_sha("m1"), 10, "2026-01-02", ("engine/a.py",))]
    later = [
        le.PullRequest(11, _sha("m2"), "h11", "2026-01-05", "Fixes " + text),
        le.PullRequest(12, _sha("m3"), "h12", "2026-01-06", "Reverts " + text),
    ]
    got = le.defects(merges, [], later, [le.Issue(20, "2026-01-03", "seen after " + text)])
    assert {kind: bool(charged) for kind, charged in got.items()} == dict.fromkeys(le.DEFECT_KINDS, cited)
