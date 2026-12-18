import ast
from collections.abc import Iterator
import fnmatch
import hashlib
import logging
import os
from pathlib import Path
import stat
from typing import Any

from ..models import ParameterInfo, Symbol, SymbolKind


logger = logging.getLogger("code-indexer")

MAX_INDEXABLE_FILE_SIZE_BYTES = 5 * 1024 * 1024
HASH_CHUNK_SIZE_BYTES = 64 * 1024

DEFAULT_IGNORE_PATTERNS = [
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".venv",
    "venv",
    "env",
    ".env",
    "*.egg-info",
    "dist",
    "build",
    "*.pyc",
    "*.pyo",
    "node_modules",
    ".idea",
    ".vscode",
    ".pyright",
    ".worktrees",
    ".local",
    ".cache",
]


def get_default_ignore_patterns() -> list[str]:
    return DEFAULT_IGNORE_PATTERNS.copy()


def load_gitignore_patterns(root_path: Path) -> list[str]:
    """Load patterns from .gitignore file."""
    patterns = []
    gitignore_path = root_path / ".gitignore"
    if gitignore_path.exists():
        with open(gitignore_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    patterns.append(line)
    return patterns


def should_ignore_path(path: Path, root_path: Path, ignore_patterns: list[str]) -> bool:
    """Check if a path should be ignored based on patterns."""
    rel_path = str(path.relative_to(root_path))
    # Normalize path separators
    rel_path = rel_path.replace(os.sep, "/")

    for pattern in ignore_patterns:
        # Check full path
        if fnmatch.fnmatch(rel_path, pattern):
            return True
        # Check each path component (handles .venv, __pycache__, etc.)
        parts = rel_path.split("/")
        for part in parts:
            if fnmatch.fnmatch(part, pattern):
                return True
    return False


def line_col_to_byte_offset(source: str, lineno: int, col_offset: int) -> int:
    """Convert line/column position to byte offset in source string."""
    lines = source.splitlines(keepends=True)
    if lineno > len(lines):
        return len(source)

    # Sum lengths of previous lines
    offset = sum(len(lines[i]) for i in range(lineno - 1))
    # Add column offset (assuming UTF-8, col_offset equals bytes for ASCII)
    offset += col_offset
    return min(offset, len(source))


def extract_docstring_summary(docstring: str | None) -> str:
    """Extract first line summary from docstring."""
    if not docstring:
        return ""

    # Get first non-empty line
    lines = docstring.strip().splitlines()
    for line in lines:
        line = line.strip()
        if line:
            return line
    return ""


def compute_content_hash(content: str) -> str:
    """Compute SHA256 hash of content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def extract_parameters(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[ParameterInfo]:
    """Extract parameter information from function node."""
    params = []

    # Process positional arguments
    for arg in node.args.args:
        param_name = arg.arg
        annotation = ast.unparse(arg.annotation) if arg.annotation else None
        params.append(
            ParameterInfo(
                kind=SymbolKind.VARIABLE,
                name=param_name,
                default=None,
                required=True,
                annotation=annotation,
            )
        )

    # Process defaults (simplified)
    # TODO: Handle defaults properly
    return params


def extract_base_class(node: ast.ClassDef) -> list[str]:
    """Extract base class names from class node."""
    bases = []
    for base in node.bases:
        if isinstance(base, ast.Name):
            bases.append(base.id)
        else:
            # Try to unparse more complex expressions
            try:
                bases.append(ast.unparse(base))
            except Exception:
                bases.append("unknown")
    return bases


def extract_symbol_from_node(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    source: str,
    module_path: str,
    file_path: str,
    parent_class: str | None = None,
) -> Symbol:
    """Extract a Symbol from an AST node."""
    is_async = isinstance(node, ast.AsyncFunctionDef)

    # Common attributes
    name = node.name
    decorators = []
    for decorator in node.decorator_list:
        try:
            decorators.append(ast.unparse(decorator))
        except Exception:
            decorators.append("unknown")

    # Determine kind and qualified name
    if isinstance(node, ast.ClassDef):
        kind = SymbolKind.CLASS
        qualified_name = f"{module_path}.{name}" if module_path else name
        if parent_class:
            qualified_name = f"{parent_class}.{name}"
            kind = SymbolKind.METHOD
    else:
        # Function or method
        if parent_class:
            kind = SymbolKind.METHOD
            qualified_name = f"{parent_class}.{name}"
        else:
            kind = SymbolKind.FUNCTION
            qualified_name = f"{module_path}.{name}" if module_path else name

    # Extract signature and return annotation (for functions only)
    signature = ""
    return_annotation = ""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        try:
            # Simple signature extraction
            args = [arg.arg for arg in node.args.args]
            signature = f"({', '.join(args)})"
        except Exception:
            signature = "()"

        if node.returns:
            try:
                return_annotation = ast.unparse(node.returns)
            except Exception:
                return_annotation = ""

    # Extract docstring
    docstring = ast.get_docstring(node) or ""
    summary = extract_docstring_summary(docstring)

    # Determine privacy
    is_private = name.startswith("_") if name else False

    # Extract parameters (for functions only)
    parameters = []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        parameters = extract_parameters(node)

    # Extract base classes (for classes only)
    base_classes = []
    if isinstance(node, ast.ClassDef):
        base_classes = extract_base_class(node)

    # Calculate byte offsets
    byte_start = line_col_to_byte_offset(source, node.lineno, node.col_offset)
    byte_end = line_col_to_byte_offset(
        source, node.end_lineno or node.lineno, node.end_col_offset or 0
    )

    return Symbol(
        qualified_name=qualified_name,
        name=name,
        kind=kind,
        signature=signature,
        return_annotation=return_annotation,
        is_async=is_async,
        is_private=is_private,
        parent_class=parent_class,
        base_classes=base_classes,
        summary=summary,
        docstring=docstring,
        parameters=parameters,
        decorators=decorators,
        file_path=file_path,
        byte_start=byte_start,
        byte_end=byte_end,
        line_end=node.end_lineno or node.lineno,
        content_hash=compute_content_hash(source[byte_start:byte_end]),
    )


def parse_file(
    file_path: Path, root_path: Path
) -> tuple[list[Symbol], list[dict[str, Any]]]:
    """Parse a Python file and extract symbols and imports.

    Returns:
        Tuple of (symbols, imports)
    """
    try:
        with open(file_path, encoding="utf-8") as f:
            source = f.read()
    except Exception as e:
        print(f"Error reading file {file_path}: {e}")
        return [], []

    try:
        tree = ast.parse(source, filename=str(file_path))
    except SyntaxError as e:
        print(f"Syntax error in {file_path}: {e}")
        return [], []

    # Calculate module path relative to root
    rel_path = file_path.relative_to(root_path)
    module_parts = list(rel_path.parts)
    if module_parts[-1].endswith(".py"):
        module_parts[-1] = module_parts[-1][:-3]
    module_path = ".".join(module_parts)

    symbols = []

    # Process top-level nodes
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            # Extract class as symbol
            class_symbol = extract_symbol_from_node(
                node, source, module_path, str(rel_path)
            )
            symbols.append(class_symbol)

            # Extract methods inside the class
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    method_symbol = extract_symbol_from_node(
                        child,
                        source,
                        module_path,
                        str(rel_path),
                        parent_class=node.name,
                    )
                    symbols.append(method_symbol)

        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Top-level function
            func_symbol = extract_symbol_from_node(
                node, source, module_path, str(rel_path)
            )
            symbols.append(func_symbol)

    # Extract imports
    imports = extract_imports(tree)

    return symbols, imports


def extract_imports(tree: ast.Module) -> list[dict[str, Any]]:
    """Extract imports from an AST tree.

    Returns list of dicts with:
        - imported_module: top-level module name (e.g., "os", "pandas")
        - imported_name: specific name imported (e.g., "Path" from from-import)
        - line_number: line number in source
    """
    imports = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                module = alias.name
                # Get top-level module (e.g., "os" from "os.path")
                top_module = module.split(".")[0]
                imports.append(
                    {
                        "imported_module": top_module,
                        "imported_name": alias.asname or alias.name,
                        "line_number": node.lineno,
                    }
                )

        elif isinstance(node, ast.ImportFrom):
            if node.module:
                module = node.module
                # Get top-level module
                top_module = module.split(".")[0]
                for alias in node.names:
                    imports.append(
                        {
                            "imported_module": top_module,
                            "imported_name": alias.asname or alias.name,
                            "line_number": node.lineno,
                        }
                    )

    return imports


def discover_python_files(root_path: Path) -> list[Path]:
    """Discover non-ignored, in-workspace Python files beneath a root."""
    ignore_patterns = get_default_ignore_patterns()
    gitignore_patterns = load_gitignore_patterns(root_path)
    all_patterns = ignore_patterns + gitignore_patterns
    resolved_root = root_path.resolve()

    files = []
    for file_path in root_path.rglob("*.py"):
        if should_ignore_path(file_path, root_path, all_patterns):
            continue
        if file_path.is_symlink():
            logger.warning("Skipping symlinked Python file: %s", file_path)
            continue
        try:
            resolved_path = file_path.resolve(strict=True)
        except OSError:
            logger.warning("Skipping unreadable Python file: %s", file_path)
            continue
        if not resolved_path.is_relative_to(resolved_root):
            logger.warning("Skipping Python file outside workspace: %s", file_path)
            continue
        try:
            file_stat = resolved_path.stat()
        except OSError:
            logger.warning("Skipping unreadable Python file: %s", file_path)
            continue
        if not stat.S_ISREG(file_stat.st_mode):
            logger.warning("Skipping non-regular Python path: %s", file_path)
            continue
        file_size = file_stat.st_size
        if file_size > MAX_INDEXABLE_FILE_SIZE_BYTES:
            logger.warning(
                "Skipping oversized Python file (%d bytes): %s",
                file_size,
                file_path,
            )
            continue
        files.append(file_path)
    return sorted(files)


def compute_file_hash(file_path: Path) -> str:
    """Compute a content hash for a file by streaming raw bytes."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK_SIZE_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def index_directory(
    root_path: Path,
    files: list[Path] | None = None,
) -> tuple[list[Symbol], dict[str, list[dict[str, Any]]]]:
    """Index Python files in a directory recursively.

    Args:
        root_path: Workspace root used for relative paths and ignore rules.
        files: Optional explicit files to parse (already discovered). When
            omitted, all non-ignored Python files under root_path are parsed.

    Returns:
        Tuple of (symbols, imports_by_file)
        - symbols: list of Symbol objects
        - imports_by_file: dict mapping file_path to list of import dicts
    """
    target_files = files if files is not None else discover_python_files(root_path)

    symbols = []
    imports_by_file: dict[str, list[dict[str, Any]]] = {}

    for file_path in target_files:
        file_symbols, file_imports = parse_file(file_path, root_path)
        symbols.extend(file_symbols)
        if file_imports:
            imports_by_file[str(file_path.relative_to(root_path))] = file_imports

    return symbols, imports_by_file
