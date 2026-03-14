import ast
import fnmatch
import hashlib
from pathlib import Path

from ..models import ParameterInfo, Symbol, SymbolKind


DEFAULT_IGNORE_PATTERNS = [".venv", ".git", "__pycache__", "*.egg-info"]


def get_default_ignore_patterns() -> list[str]:
    return DEFAULT_IGNORE_PATTERNS.copy()


def load_gitignore_patterns(root_path: Path) -> list[str]: ...


def should_ignore_path(
    path: Path, root_path: Path, ignore_patterns: list[str]
) -> bool: ...


def line_col_to_byte_offset(source: str, lineno: int, col_offset: int) -> int: ...


def extract_docstring_summary(docstring: str | None) -> str: ...


def compute_content_hash(content: str) -> str: ...


def extract_parameters(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[ParameterInfo]: ...


def extract_base_class(node: ast.ClassDef) -> list[str]: ...


def extract_symbol_from_node(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    source: str,
    module_path: str,
    file_path: str,
    parent_class: str | None = None,
) -> Symbol: ...


def parse_file(file_path: Path, root_path: Path) -> list[Symbol]: ...


def index_directory(root_path: Path) -> list[Symbol]: ...
