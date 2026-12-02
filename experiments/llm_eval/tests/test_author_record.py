"""A run's record names the machine's folders, never spells them.

No test here calls a model. The end-to-end cells drive `run` with a scripted
provider and a stand-in checker that prints a path under every `Place`.

Completeness ledger (decisions.md "Closed-domain completeness")
---------------------------------------------------------------
property:        neither record file of a run (`run.json`, `attempts.jsonl`)
                 holds the absolute spelling of a folder `local_folders`
                 lists, as given or resolved; each reads as its `Place` name
                 instead, the longest folder first, so a folder inside
                 another keeps its own name. A path `provenance` records is
                 absolute, so a folder given relative to the working folder
                 is named too, and its relative spelling renames nothing.
domain:          `Place`, enumerated from the enum, crossed with the two
                 record files; the folder spellings a serializer could miss
                 (a quote, a backslash, a non-ASCII letter); a folder behind
                 a link; a folder given relative to the working folder; two
                 places on one folder; a folder that is the filesystem root.
held by:         a single owner, `RunRecord`, the one writer of both files,
                 and a type: `place_folder` matches `Place` exhaustively
                 under `assert_never`. These pins witness the owner.
does not prove:  that a record holds no absolute path. A folder outside every
                 `Place` (an interpreter under `/opt`, say) is recorded as
                 spelled. Nor that a record line is the model's reply byte
                 for byte: a reply that spells a place's folder is recorded
                 with the name.
red under:       `RunRecord.named` returning a string unchanged reddens
                 every cell of the grid. The three pins born green: dropping
                 the root guard in `RunRecord.of` reddens the root pin,
                 dropping the `touch` in `write_provenance` reddens the
                 attempts-file pin, and naming a folder's spelling as given
                 in `RunRecord.of` reddens the prose pin.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from ..author_check import Checker
from ..author_facts import FactsRunner
from ..author_run import Place, RunRecord, local_folders, run
from ..providers import FakeProvider
from .test_author_check import HIGH_CARD
from .test_author_run import ROOT, block, config, rules, tree  # noqa: F401 -- fixtures

RECORD_FILES = ("run.json", "attempts.jsonl")


def spellings(folder: Path) -> set[str]:
    return {str(folder), str(folder.resolve())}


def probe(place: Place, folder: Path) -> str:
    """A path under `folder` that nothing but this test writes."""
    return str(folder / f"probe-{place.name.lower()}")


@pytest.fixture
def recorded(tmp_path: Path, tree: Path, rules: Path) -> tuple[dict[Place, Path], dict[str, str]]:  # noqa: F811
    """One run whose config and whose checker both carry a path under every
    place; the folders, and each record file's text."""
    folders = local_folders(tree, rules)
    probes = [probe(place, folder) for place, folder in folders.items()]
    printing = Checker(
        argv=(
            "{python}",
            "-c",
            f"import sys; print({json.dumps(probes)!r}, file=sys.stderr); raise SystemExit(1)",
        )
    )
    cfg = config(tmp_path, probes=probes)
    run_dir = run(
        cfg,
        tmp_path / "config.yaml",
        rules,
        registry={"fake": FakeProvider(replies=[block(HIGH_CARD)])},
        checker=printing,
        facts=FactsRunner(repo_root=ROOT, playouts=int(cfg["facts"]["playouts"])),
        tree=tree,
        out=io.StringIO(),
    )
    assert run_dir is not None
    return folders, {name: (run_dir / name).read_text(encoding="utf-8") for name in RECORD_FILES}


@pytest.mark.parametrize("name", RECORD_FILES)
@pytest.mark.parametrize("place", list(Place))
def test_a_record_file_names_each_place(
    recorded: tuple[dict[Place, Path], dict[str, str]], place: Place, name: str
) -> None:
    folders, texts = recorded
    text = texts[name]
    for spelled in spellings(folders[place]):
        assert spelled not in text, f"{name} spells the {place.name} folder"
    assert f"{place.value}/probe-{place.name.lower()}" in text, (
        f"{name} never held a path under the {place.name} folder, so its "
        f"absence above shows nothing"
    )


def test_the_provenance_fields_read_as_place_names(
    recorded: tuple[dict[Place, Path], dict[str, str]],
) -> None:
    meta = json.loads(recorded[1]["run.json"])
    assert meta["tree"] == Place.TREE.value
    assert meta["checker"]["imports_cardlang_from"] == Place.REPO.value
    assert [g["rules_file"] for g in meta["games"]] == [f"{Place.RULES.value}/highcard.txt"]


def test_a_relative_rules_folder_is_named_like_an_absolute_one(
    tmp_path: Path, tree: Path, rules: Path, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    monkeypatch.chdir(rules.parent)
    cfg = config(tmp_path)
    run_dir = run(
        cfg,
        Path("config.yaml"),
        Path(rules.name),
        registry={"fake": FakeProvider(replies=[block(HIGH_CARD)])},
        facts=FactsRunner(repo_root=ROOT, playouts=int(cfg["facts"]["playouts"])),
        tree=tree,
        out=io.StringIO(),
    )
    assert run_dir is not None
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert [g["rules_file"] for g in meta["games"]] == [f"{Place.RULES.value}/highcard.txt"]
    assert meta["config_path"] != "config.yaml" and meta["config_path"].endswith("/config.yaml")


def test_a_relative_spelling_never_renames_prose(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    record = RunRecord.of(tmp_path / "run", {Place.RULES: Path("rules")})
    record.run_dir.mkdir()
    value = ["the rules of the game, read from rules/a.txt", str(tmp_path / "rules" / "a.txt")]
    expected = ["the rules of the game, read from rules/a.txt", f"{Place.RULES.value}/a.txt"]
    assert written(record, value) == (expected, expected)


def written(record: RunRecord, value: Any) -> tuple[Any, Any]:
    """`value` as both record files hold it."""
    record.write_provenance({"value": value})
    record.append({"value": value})
    meta = json.loads((record.run_dir / "run.json").read_text(encoding="utf-8"))
    line = json.loads((record.run_dir / "attempts.jsonl").read_text(encoding="utf-8"))
    return meta["value"], line["value"]


@pytest.mark.parametrize("folder_name", ['has "quotes"', "back\\slash", "caf\u00e9", "plain"])
def test_a_folder_a_serializer_would_escape_is_still_named(tmp_path: Path, folder_name: str) -> None:
    folder = tmp_path / folder_name
    record = RunRecord.of(tmp_path / "run", {Place.RULES: folder})
    record.run_dir.mkdir()
    value = {str(folder / "a.txt"): [f"read {folder}/b.txt twice"]}
    expected = {f"{Place.RULES.value}/a.txt": [f"read {Place.RULES.value}/b.txt twice"]}
    assert written(record, value) == (expected, expected)


def test_a_folder_inside_another_keeps_its_own_name(tmp_path: Path) -> None:
    outer, inner = tmp_path / "home", tmp_path / "home" / "work" / "repo"
    record = RunRecord.of(tmp_path / "run", {Place.HOME: outer, Place.REPO: inner})
    record.run_dir.mkdir()
    value = [str(inner / "x"), str(outer / "y")]
    expected = [f"{Place.REPO.value}/x", f"{Place.HOME.value}/y"]
    assert written(record, value) == (expected, expected)


def test_a_folder_behind_a_link_is_named_under_both_spellings(tmp_path: Path) -> None:
    real, link = tmp_path / "real", tmp_path / "link"
    real.mkdir()
    link.symlink_to(real, target_is_directory=True)
    record = RunRecord.of(tmp_path / "run", {Place.TMP: link})
    record.run_dir.mkdir()
    value = [str(link / "x"), str(real / "x")]
    assert written(record, value) == ([f"{Place.TMP.value}/x"] * 2,) * 2


def test_two_places_on_one_folder_take_the_first_name(tmp_path: Path) -> None:
    folder = tmp_path / "repo"
    record = RunRecord.of(tmp_path / "run", {Place.REPO: folder, Place.TREE: folder})
    record.run_dir.mkdir()
    assert written(record, str(folder / "x")) == (f"{Place.REPO.value}/x",) * 2


def test_the_filesystem_root_is_never_a_place(tmp_path: Path) -> None:
    record = RunRecord.of(tmp_path / "run", {Place.HOME: Path("/")})
    record.run_dir.mkdir()
    assert written(record, "/usr/bin/python -m cardlang") == ("/usr/bin/python -m cardlang",) * 2


def test_the_attempts_file_exists_once_the_provenance_is_written(tmp_path: Path) -> None:
    record = RunRecord.of(tmp_path / "run", {})
    record.run_dir.mkdir()
    record.write_provenance({})
    assert (record.run_dir / "attempts.jsonl").read_text(encoding="utf-8") == ""
