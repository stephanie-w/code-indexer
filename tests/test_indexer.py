from pathlib import Path
from code_indexer.core.indexer import (
    parse_file,
    index_directory,
    should_ignore_path,
    get_default_ignore_patterns,
)
from code_indexer.models.symbol import SymbolKind


def test_should_ignore_path():
    root = Path("/project")
    patterns = get_default_ignore_patterns()

    # Should ignore .venv directory
    assert should_ignore_path(Path("/project/.venv/lib/python.py"), root, patterns)
    assert should_ignore_path(Path("/project/src/.venv/lib/python.py"), root, patterns)

    # Should ignore __pycache__
    assert should_ignore_path(Path("/project/src/__pycache__/foo.pyc"), root, patterns)

    # Should ignore .git directory
    assert should_ignore_path(Path("/project/.git/config"), root, patterns)

    # Should NOT ignore normal files
    assert not should_ignore_path(Path("/project/src/main.py"), root, patterns)
    assert not should_ignore_path(Path("/project/src/utils/helpers.py"), root, patterns)

    # Custom patterns
    custom = ["custom_dir", "*.egg-info"]
    assert should_ignore_path(Path("/project/src/custom_dir/foo.py"), root, custom)
    assert should_ignore_path(Path("/project/package.egg-info/PKG-INFO"), root, custom)


def test_parse_file():
    root = Path(__file__).parent
    dummy_file = root / "dummy.py"
    symbols, imports = parse_file(dummy_file, root)

    # We expect 3 symbols: MyClass, MyClass.my_method, my_function
    print(f"Extracted {len(symbols)} symbols")
    for s in symbols:
        print(f" - {s.qualified_name} ({s.kind})")

    print(f"Extracted {len(imports)} imports")
    for imp in imports:
        print(f" - {imp['imported_module']} (line {imp['line_number']})")

    assert len(symbols) == 3

    my_class = next(s for s in symbols if s.name == "MyClass")
    assert my_class.kind == SymbolKind.CLASS
    assert my_class.summary == "This is a class docstring."

    my_method = next(s for s in symbols if s.name == "my_method")
    assert my_method.kind == SymbolKind.METHOD
    assert my_method.parent_class == "MyClass"
    assert my_method.summary == "This is a method docstring."

    my_function = next(s for s in symbols if s.name == "my_function")
    assert my_function.kind == SymbolKind.FUNCTION
    assert my_function.parent_class is None

    # Imports may be empty for this dummy file
    assert isinstance(imports, list)


if __name__ == "__main__":
    test_parse_file()
    print("Test passed!")
