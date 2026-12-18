"""Stateless AST outline extraction and rendering."""

from __future__ import annotations

import ast
from dataclasses import dataclass
import json
from typing import Any, Literal


SymbolKind = Literal["class", "method", "function"]
FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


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


def _function_signature(node: FunctionNode) -> str:
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    signature = f"{prefix} {node.name}({ast.unparse(node.args)})"
    if node.returns is not None:
        signature += f" -> {ast.unparse(node.returns)}"
    return signature


def _function_symbol(
    node: FunctionNode, kind: Literal["method", "function"], parent_class: str | None
) -> OutlineSymbol:
    return OutlineSymbol(
        kind=kind,
        name=node.name,
        signature=_function_signature(node),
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


def extract_outline(source: str) -> list[OutlineSymbol]:
    """Extract top-level classes/functions and direct class methods from source.

    Raises:
        SyntaxError: If ``source`` is not valid Python.
    """
    tree = ast.parse(source)
    symbols: list[OutlineSymbol] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            symbols.append(_class_symbol(node))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append(_function_symbol(item, "method", node.name))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(_function_symbol(node, "function", None))
    return symbols


def build_outline(path: str, source: str) -> Outline:
    """Build an outline for ``source`` while preserving ``path`` as given."""
    return Outline(
        path=path,
        line_count=len(source.splitlines()),
        symbols=extract_outline(source),
    )


def render_text(outline: Outline) -> str:
    """Render an outline as compact plain text."""
    lines = [f"{outline.path} ({outline.line_count} lines)"]
    for symbol in outline.symbols:
        indent = "    " if symbol.kind == "method" else "  "
        lines.append(
            f"{indent}L{symbol.line_start}-{symbol.line_end} {symbol.signature}"
        )
    return "\n".join(lines)


def render_json(outline: Outline) -> str:
    """Render an outline as a single JSON object."""
    return json.dumps(outline.to_dict())
