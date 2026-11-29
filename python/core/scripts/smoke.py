"""End-to-end smoke test for Elevia Core.

The script creates a temporary workspace with sample files, exercises the main
flow through the public API, checks the results, and reopens the database to
prove persistence. It never touches the default user database.

Usage:

    python core/scripts/smoke.py
    python core/scripts/smoke.py --db /tmp/elevia-smoke.duckdb --keep
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from elevia_core import (
    AttributeCriterion,
    ComparisonOperator,
    EleviaCore,
    SearchCriteria,
    TagCriterion,
)
from elevia_core.domain.attributes import AttributeType


def _names(objects) -> list[str]:
    return sorted(obj.name for obj in objects)


def run(database_path: Path, workspace: Path, keep: bool) -> None:
    """Run the full flow and raise AssertionError on any mismatch."""
    note = workspace / "contratto.txt"
    note.write_text("Contratto Ferrari, bozza.", encoding="utf-8")
    photo = workspace / "monza.jpg"
    photo.write_bytes(b"\x00smoke")

    print(f"database : {database_path}")
    print(f"workspace: {workspace}")

    core = EleviaCore.open(database_path)
    try:
        # Tag registry and branch tree.
        work = core.tags.create("Work")
        ferrari = core.tags.create("Ferrari")
        contracts = core.tags.create("Contracts")
        untagged_root = next(
            node.branch for node in core.tree.build() if node.tag.name == "Untagged"
        )
        work_root = next(
            node.branch for node in core.tree.build() if node.tag.id == work.id
        )
        ferrari_branch = core.branches.create(ferrari.id, work_root.id)
        contracts_branch = core.branches.create(contracts.id, ferrari_branch.id)
        print(f"branches : Work -> Ferrari -> Contracts ({contracts_branch.id})")

        # Import external files without copying them.
        contract = core.imported_files.import_file(
            "Contratto Ferrari", note, contracts_branch.id
        )
        picture = core.imported_files.import_file(
            "Photo at Monza", photo, untagged_root.id
        )
        assert note.exists() and photo.exists(), "original files must stay in place"
        assert contract.path == note, "import must store the original path"
        print(f"imported : {contract.name}, {picture.name}")

        # Attributes independent of tags.
        namespace = core.namespaces.create("photo")
        core.object_namespaces.assign(picture.id, namespace.id)
        year = core.definitions.create(
            "year", AttributeType.NUMBER, namespace_id=namespace.id
        )
        core.object_attributes.set(picture.id, year.id, 2026)
        print(f"attribute: photo.year = 2026 ({year.id})")

        # Tag searches include descendants and keep branch context.
        ferrari_any = core.search.search(
            SearchCriteria(tag=TagCriterion.from_string("Ferrari"))
        )
        work_ferrari = core.search.search(
            SearchCriteria(tag=TagCriterion.from_string("Work.Ferrari"))
        )
        every = core.search.search(SearchCriteria(tag=TagCriterion.from_string("*")))
        assert _names(ferrari_any) == ["Contratto Ferrari"], _names(ferrari_any)
        assert _names(work_ferrari) == ["Contratto Ferrari"], _names(work_ferrari)
        assert _names(every) == ["Contratto Ferrari", "Photo at Monza"], _names(every)
        print(f"search   : tag:Work.Ferrari -> {_names(work_ferrari)}")

        # Attribute filters combine and understand NULL.
        by_year = core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(
                        key="year",
                        operator=ComparisonOperator.EQUAL,
                        namespace="photo",
                        value=2026,
                    ),
                )
            )
        )
        null_year = core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(key="year", namespace="photo", value=None),
                )
            )
        )
        assert _names(by_year) == ["Photo at Monza"], _names(by_year)
        assert null_year == [], _names(null_year)
        print(f"search   : photo.year = 2026 -> {_names(by_year)}")

        # Preview reports impact without changing data.
        preview = core.preview.preview_branch_delete(contracts_branch.id)
        assert preview.has_conflicts, "the branch has an assignment"
        preview_move = core.preview.preview_branch_move(
            ferrari_branch.id, untagged_root.id
        )
        assert not preview_move.has_conflicts, preview_move.conflicts
        print(
            f"preview  : move Ferrari -> {len(preview_move.affected_objects)} object(s)"
        )

        # Transfer keeps the assignment unique.
        core.taggings.transfer(contract.id, contracts_branch.id, ferrari_branch.id)
        assert core.taggings.remove(contract.id, ferrari_branch.id)
        assert core.taggings.remove(contract.id, untagged_root.id) is False
        assert (
            _names(
                core.search.search(
                    SearchCriteria(tag=TagCriterion.from_string("Ferrari"))
                )
            )
            == []
        )
        print("tagging  : transfer + remove, last removal restored Untagged")

        # Removing an object never removes the file.
        core.objects.remove(picture.id)
        assert photo.exists(), "removing an object must not delete the file"
        assert _names(
            core.search.search(SearchCriteria(tag=TagCriterion.from_string("*")))
        ) == ["Contratto Ferrari"]
        print("object   : removed, original file still present")

        tree = [(node.tag.name, len(node.children)) for node in core.tree.build()]
        print(f"tree     : {tree}")
    finally:
        core.close()

    reopened = EleviaCore.open(database_path)
    try:
        tags = sorted(node.tag.name for node in reopened.tree.build())
        objects = _names(
            reopened.search.search(SearchCriteria(tag=TagCriterion.from_string("*")))
        )
    finally:
        reopened.close()

    assert tags == ["Contracts", "Ferrari", "Untagged", "Work"], tags
    assert objects == ["Contratto Ferrari"], objects
    print(f"reopen   : tags {tags}, objects {objects}")
    print("smoke test OK")

    if not keep:
        shutil.rmtree(workspace, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run the smoke test, and report failures."""
    parser = argparse.ArgumentParser(description="Run the Elevia Core smoke test.")
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Database file to create. Defaults to a temporary file.",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="Directory for the sample files. Defaults to a temporary directory.",
    )
    parser.add_argument(
        "--keep",
        action="store_true",
        help="Keep the database and sample files after the run.",
    )
    arguments = parser.parse_args(argv)

    workspace = arguments.workspace or Path(tempfile.mkdtemp(prefix="elevia-smoke-"))
    workspace.mkdir(parents=True, exist_ok=True)
    database_path = arguments.db or (workspace / "elevia.duckdb")
    database_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        run(database_path, workspace, arguments.keep or arguments.db is not None)
    except AssertionError as error:
        print(f"smoke test FAILED: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
