"""Stateless AST outline extraction and rendering."""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass
import fnmatch
import json
import re
from typing import Any, Literal


SymbolKind = Literal["class", "method", "function"]
OutlineScope = Literal["all", "code", "tests"]
FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
LineRange = tuple[int, int]

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class OutlineSymbol:
    """A single class, method, or function entry in a file outline."""

    kind: SymbolKind
    name: str
    signature: str
    line_start: int
    line_end: int
    is_async: bool
    decorators: list[str]
    parent_class: str | None

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-compatible representation of this symbol."""
        return {
            "kind": self.kind,
            "name": self.name,
            "signature": self.signature,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "is_async": self.is_async,
            "decorators": list(self.decorators),
            "parent_class": self.parent_class,
        }


@dataclass(frozen=True)
class Outline:
    """The structural outline of a Python source file."""

    path: str
    line_count: int
    symbols: list[OutlineSymbol]

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-compatible representation of this outline."""
        return {
            "path": self.path,
            "line_count": self.line_count,
            "symbols": [symbol.to_dict() for symbol in self.symbols],
        }


def _line_start(node: ast.ClassDef | FunctionNode) -> int:
    if node.decorator_list:
        return node.decorator_list[0].lineno
    return node.lineno


def _line_end(node: ast.ClassDef | FunctionNode) -> int:
    return node.end_lineno if node.end_lineno is not None else node.lineno


def _decorators(node: ast.ClassDef | FunctionNode) -> list[str]:
    return [ast.unparse(decorator) for decorator in node.decorator_list]


def _unwrap_annotated(expr: ast.expr | None) -> ast.expr | None:
    """Collapse ``Annotated[T, ...]`` (and ``typing.Annotated[T, ...]``) to ``T``."""
    if expr is None:
        return None
    if isinstance(expr, ast.Subscript):
        value = expr.value
        is_annotated = (isinstance(value, ast.Name) and value.id == "Annotated") or (
            isinstance(value, ast.Attribute) and value.attr == "Annotated"
        )
        if is_annotated and isinstance(expr.slice, ast.Tuple) and expr.slice.elts:
            return _unwrap_annotated(expr.slice.elts[0])
    return expr


def _compact_arg(arg: ast.arg) -> ast.arg:
    return ast.arg(arg=arg.arg, annotation=_unwrap_annotated(arg.annotation))


def _compact_arguments(args: ast.arguments) -> ast.arguments:
    return ast.arguments(
        posonlyargs=[_compact_arg(a) for a in args.posonlyargs],
        args=[_compact_arg(a) for a in args.args],
        vararg=_compact_arg(args.vararg) if args.vararg is not None else None,
        kwonlyargs=[_compact_arg(a) for a in args.kwonlyargs],
        kw_defaults=list(args.kw_defaults),
        kwarg=_compact_arg(args.kwarg) if args.kwarg is not None else None,
        defaults=list(args.defaults),
    )


def _parameter_count(args: ast.arguments) -> int:
    count = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
    if args.vararg is not None:
        count += 1
    if args.kwarg is not None:
        count += 1
    return count


def _truncate_signature(
    full: str, prefix: str, name: str, suffix: str, param_count: int, limit: int
) -> str:
    if len(full) <= limit or param_count == 0:
        return full
    candidates = (
        f"{prefix} {name}(... [{param_count} params]){suffix}",
        f"{prefix} {name}(...){suffix}",
        f"{prefix} {name}(){suffix}",
    )
    for candidate in candidates:
        if len(candidate) <= limit:
            return candidate
    return candidates[-1]


def _function_signature(node: FunctionNode, max_sig_chars: int | None) -> str:
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    compact_args = _compact_arguments(node.args)
    suffix = ""
    if node.returns is not None:
        ret = _unwrap_annotated(node.returns)
        if ret is not None:
            suffix = f" -> {ast.unparse(ret)}"
    full = f"{prefix} {node.name}({ast.unparse(compact_args)}){suffix}"
    if max_sig_chars is None:
        return full
    return _truncate_signature(
        full, prefix, node.name, suffix, _parameter_count(node.args), max_sig_chars
    )


def _function_symbol(
    node: FunctionNode,
    kind: Literal["method", "function"],
    parent_class: str | None,
    max_sig_chars: int | None,
) -> OutlineSymbol:
    return OutlineSymbol(
        kind=kind,
        name=node.name,
        signature=_function_signature(node, max_sig_chars),
        line_start=_line_start(node),
        line_end=_line_end(node),
        is_async=isinstance(node, ast.AsyncFunctionDef),
        decorators=_decorators(node),
        parent_class=parent_class,
    )


def _class_symbol(node: ast.ClassDef) -> OutlineSymbol:
    return OutlineSymbol(
        kind="class",
        name=node.name,
        signature=f"class {node.name}",
        line_start=_line_start(node),
        line_end=_line_end(node),
        is_async=False,
        decorators=_decorators(node),
        parent_class=None,
    )


def _validate_max_sig_chars(max_sig_chars: int | None) -> None:
    if max_sig_chars is not None and max_sig_chars < 1:
        raise ValueError("max_sig_chars must be a positive integer")


def extract_outline(
    source: str, *, max_sig_chars: int | None = None
) -> list[OutlineSymbol]:
    """Extract top-level classes/functions and direct class methods from source.

    Raises:
        SyntaxError: If ``source`` is not valid Python.
        ValueError: If ``max_sig_chars`` is not positive.
    """
    _validate_max_sig_chars(max_sig_chars)
    tree = ast.parse(source)
    symbols: list[OutlineSymbol] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            symbols.append(_class_symbol(node))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append(
                        _function_symbol(item, "method", node.name, max_sig_chars)
                    )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(_function_symbol(node, "function", None, max_sig_chars))
    return symbols


def build_outline(
    path: str, source: str, *, max_sig_chars: int | None = None
) -> Outline:
    """Build an outline for ``source`` while preserving ``path`` as given."""
    _validate_max_sig_chars(max_sig_chars)
    return Outline(
        path=path,
        line_count=len(source.splitlines()),
        symbols=extract_outline(source, max_sig_chars=max_sig_chars),
    )


def parse_diff_changed_ranges(diff_text: str, line_count: int) -> list[LineRange]:
    """Parse unified diff hunk headers into inclusive current-file line ranges.

    New-side hunk ranges are clamped to ``[1, line_count]``. Deletion-only
    hunks (new-side count ``0``) map to the single line at their insertion
    point so a symbol containing a deleted line is still considered changed.
    """
    if line_count < 1:
        return []
    ranges: list[LineRange] = []
    for line in diff_text.splitlines():
        match = _HUNK_HEADER_RE.match(line)
        if match is None:
            continue
        start = int(match.group(1))
        count = int(match.group(2)) if match.group(2) is not None else 1
        if count == 0:
            clamped = max(1, min(line_count, start))
            ranges.append((clamped, clamped))
            continue
        end = start + count - 1
        clamped_start = max(1, start)
        clamped_end = min(line_count, end)
        if clamped_start <= clamped_end:
            ranges.append((clamped_start, clamped_end))
    return ranges


def _overlaps_changed_range(symbol: OutlineSymbol, ranges: list[LineRange]) -> bool:
    return any(
        symbol.line_start <= range_end and symbol.line_end >= range_start
        for range_start, range_end in ranges
    )


def _enclosing_class_index(
    symbols: list[OutlineSymbol], method_index: int
) -> int | None:
    method = symbols[method_index]
    candidates = [
        index
        for index, symbol in enumerate(symbols)
        if symbol.kind == "class"
        and symbol.name == method.parent_class
        and symbol.line_start <= method.line_start
        and method.line_end <= symbol.line_end
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda index: symbols[index].line_start)


def filter_outline_by_changed_lines(
    outline: Outline, changed_ranges: list[LineRange]
) -> Outline:
    """Return an outline keeping symbols that overlap ``changed_ranges``.

    Matched methods also keep their enclosing class header, without retaining
    untouched sibling methods. Original symbol order and metadata are
    preserved.
    """
    directly_matched = {
        index
        for index, symbol in enumerate(outline.symbols)
        if _overlaps_changed_range(symbol, changed_ranges)
    }
    selected = set(directly_matched)
    for index, symbol in enumerate(outline.symbols):
        if (
            index not in directly_matched
            or symbol.kind != "method"
            or symbol.parent_class is None
        ):
            continue
        enclosing = _enclosing_class_index(outline.symbols, index)
        if enclosing is not None:
            selected.add(enclosing)
    symbols = [
        symbol for index, symbol in enumerate(outline.symbols) if index in selected
    ]
    return Outline(path=outline.path, line_count=outline.line_count, symbols=symbols)


def is_test_file(path: str) -> bool:
    """Return whether ``path`` is classified as a test file without filesystem access."""
    parts = path.replace("\\", "/").split("/")
    filename = parts[-1]
    if any(segment in {"test", "tests"} for segment in parts[:-1]):
        return True
    if filename == "conftest.py":
        return True
    return fnmatch.fnmatchcase(filename, "test_*.py") or fnmatch.fnmatchcase(
        filename, "*_test.py"
    )


def matches_scope(path: str, scope: OutlineScope) -> bool:
    """Return whether ``path`` belongs to the requested ``scope``."""
    if scope == "all":
        return True
    is_test = is_test_file(path)
    return is_test if scope == "tests" else not is_test


def filter_outline_by_scope(outline: Outline, scope: OutlineScope) -> Outline:
    """Return a new outline filtered by ``scope``, preserving path and line count."""
    symbols = list(outline.symbols) if matches_scope(outline.path, scope) else []
    return Outline(path=outline.path, line_count=outline.line_count, symbols=symbols)


def _escape_non_printable(text: str) -> str:
    """Escape non-printable characters to prevent terminal control injection."""
    if text.isprintable():
        return text
    return "".join(
        ch if ch.isprintable() else ch.encode("unicode_escape").decode("ascii")
        for ch in text
    )


def render_text(outline: Outline) -> str:
    """Render an outline as compact plain text."""
    lines = [f"{_escape_non_printable(outline.path)} ({outline.line_count} lines)"]
    for symbol in outline.symbols:
        indent = "    " if symbol.kind == "method" else "  "
        lines.append(
            f"{indent}L{symbol.line_start}-{symbol.line_end} {symbol.signature}"
        )
    return "\n".join(lines)


def render_text_many(outlines: Sequence[Outline]) -> str:
    """Render multiple outlines as blank-line separated text blocks."""
    return "\n\n".join(render_text(outline) for outline in outlines)


def render_json(outline: Outline) -> str:
    """Render an outline as a single JSON object."""
    return json.dumps(outline.to_dict())


def render_json_many(outlines: Sequence[Outline]) -> str:
    """Render multiple outlines as a JSON array."""
    return json.dumps([outline.to_dict() for outline in outlines])
