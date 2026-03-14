import fnmatch
import logging
from pathlib import Path

from ..models import Index, Symbol, SymbolKind
from ..persistence import check_file_staleness


def glob_match(pattern: str, text: str) -> bool: ...


def filter_by_pattern(symbols: list[Symbol], pattern: str) -> list[Symbol]: ...


def filter_by_kind(symbols: list[Symbol], kind: str) -> list[Symbol]: ...


def filter_by_module_path(symbols: list[Symbol], module_path: str) -> list[Symbol]: ...


def filter_by_async(symbols: list[Symbol], is_async: bool) -> list[Symbol]: ...


def filter_by_privacy(symbols: list[Symbol], is_private: bool) -> list[Symbol]: ...


def filter_by_parent_class(
    symbols: list[Symbol], parent_class: str
) -> list[Symbol]: ...


def search_symbols(
    index: Index,
    pattern: str | None = None,
    kind: str | None = None,
    module_path: str | None = None,
    is_async: bool | None = None,
    is_private: bool | None = None,
    parent_class: str | None = None,
    limit: int = 0,
) -> list[Symbol]: ...


def check_staleness(
    index: Index, codebase_root: Path | None = None
) -> dict[str, bool]: ...
