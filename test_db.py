#!/usr/bin/env python3
"""Test database creation and basic operations."""

from pathlib import Path
import sys


# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from code_indexer.models.symbol import ParameterInfo, Symbol, SymbolKind
from code_indexer.persistence.db_store import DatabaseManager, get_database_path


def test_database() -> None:
    print("Testing database creation...")

    db_path = get_database_path()
    print(f"Database path: {db_path}")

    # Clean up existing database for test
    if db_path.exists():
        db_path.unlink()

    # Create manager (should create schema)
    db = DatabaseManager()
    print("Database created.")

    # Test adding a codebase
    test_path = Path("/tmp/test_codebase")  # noqa: S108
    codebase_id = db.add_codebase(test_path, name="Test Codebase")
    print(f"Added codebase: {codebase_id}")

    # Test listing codebases
    codebases = db.list_codebases()
    print(f"Codebases: {len(codebases)}")
    for cb in codebases:
        print(f"  - {cb['id']}: {cb['name']} at {cb['path']}")

    # Test creating a dummy symbol
    symbol = Symbol(
        qualified_name="test_module.MyClass.my_method",
        name="my_method",
        kind=SymbolKind.METHOD,
        signature="(self, x: int) -> str",
        return_annotation="str",
        is_async=False,
        is_private=False,
        parent_class="MyClass",
        base_classes=[],
        summary="Test method",
        docstring="This is a test method.",
        parameters=[
            ParameterInfo(
                kind=SymbolKind.VARIABLE,
                name="self",
                default=None,
                required=True,
                annotation=None,
            ),
            ParameterInfo(
                kind=SymbolKind.VARIABLE,
                name="x",
                default=None,
                required=True,
                annotation="int",
            ),
        ],
        decorators=[],
        file_path="test.py",
        byte_start=0,
        byte_end=100,
        line_end=10,
        content_hash="abc123",
    )

    # Test updating symbols
    db.update_symbols(codebase_id, [symbol])
    print(f"Updated symbols for codebase {codebase_id}")

    # Test search
    results = db.search_symbols(limit=5)
    print(f"Search results: {len(results)}")
    for r in results:
        print(f"  - {r['qualified_name']} ({r['kind']})")

    # Test database stats
    stats = db.get_database_stats()
    print(f"Database stats: {stats}")

    # Test removing codebase
    removed = db.remove_codebase(codebase_id)
    print(f"Removed codebase: {removed}")

    print("All tests passed!")


if __name__ == "__main__":
    test_database()
