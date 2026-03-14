from pydantic import BaseModel, Field

from .symbol import Symbol, SymbolKind


class FileEntry(BaseModel):
    relative_path: str
    mtime: float
    size_bytes: int
    content_hash: str
    symbol_count: int


class Index(BaseModel):
    version: str
    root_path: str
    indexed_at: str
    files: dict[str, FileEntry]
    symbols: list[Symbol]

    @property
    def symbol_count(self) -> int:
        return len(self.symbols)

    @property
    def file_count(self) -> int:
        return len(self.files)


class SearchQuery(BaseModel):
    pattern: str
    kind: SymbolKind | None
    module_path: str | None
    is_async: bool | None
    is_private: bool | None
    parent_class: str
    limit: int


class SearchResult(BaseModel):
    symbol: Symbol
    is_stale: bool

    @property
    def context_tokens(self) -> int:
        """Estimated token count for this result's metadata."""
        return 0


class SearchResponse(BaseModel):
    results: list[SearchResult]
    total_matches: int
    has_stale: bool

    @property
    def context_tokens(self) -> int:
        """Estimated token count for all results' metadata."""
        return 0


class SourceResponse(BaseModel):
    qualified_name: str
    source: str
    is_stale: bool
    file_path: str
    line_start: int
    line_end: int
