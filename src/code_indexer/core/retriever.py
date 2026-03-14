import logging
from pathlib import Path

from ..models import Index, Symbol
from ..persistence.json_store import check_file_staleness


logger = logging.getLogger("json-stores")


def get_symbol_by_qualified_name(
    index: Index, qualified_name: str
) -> Symbol | None: ...


def retrieve_source_by_offset(
    source_text: str, byte_start: int, byte_end: int
) -> str: ...


def retrieve_symbol_source(
    symbol: Symbol,
    codebase_root: Path,
    index: Index | None = None,
) -> str: ...
