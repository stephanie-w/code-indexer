from pathlib import Path
from code_indexer.core.indexer import parse_file, index_directory
from code_indexer.models.symbol import SymbolKind

def test_parse_file():
    root = Path(__file__).parent
    dummy_file = root / "dummy.py"
    symbols = parse_file(dummy_file, root)
    
    # We expect 3 symbols: MyClass, MyClass.my_method, my_function
    print(f"Extracted {len(symbols)} symbols")
    for s in symbols:
        print(f" - {s.qualified_name} ({s.kind})")
    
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

if __name__ == "__main__":
    test_parse_file()
    print("Test passed!")
