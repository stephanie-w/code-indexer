"""Async SQLite database storage for code indexer."""

from datetime import datetime
import json
import logging
from pathlib import Path
from typing import Any

import aiosqlite
from xdg_base_dirs import xdg_cache_home

from ..models import Symbol, SymbolKind


logger = logging.getLogger("code-indexer.db.async")


SCHEMA_VERSION = 1


def get_database_path() -> Path:
    """Get the path to the global SQLite database."""
    cache_dir = xdg_cache_home() / "code-indexer"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "code-indexer.db"


async def _execute_migrations(conn: aiosqlite.Connection) -> None:
    """Execute database migrations up to the current schema version."""
    cursor = await conn.cursor()

    # Create migrations table if it doesn't exist
    await cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Get current version
    await cursor.execute("SELECT MAX(version) FROM schema_migrations")
    result = await cursor.fetchone()
    if result is None:
        current_version = 0
    else:
        current_version = result[0] if result[0] is not None else 0

    # Apply missing migrations
    for version in range(current_version + 1, SCHEMA_VERSION + 1):
        logger.info(f"Applying database migration to version {version}")
        await _apply_migration(conn, version)
        await cursor.execute(
            "INSERT INTO schema_migrations (version) VALUES (?)", (version,)
        )

    await conn.commit()


async def _apply_migration(conn: aiosqlite.Connection, version: int) -> None:
    """Apply a specific migration version."""
    cursor = await conn.cursor()

    if version == 1:
        # Initial schema (same as synchronous version)
        await cursor.executescript("""
            -- Core tables
            CREATE TABLE codebases (
                id TEXT PRIMARY KEY,
                name TEXT,
                path TEXT UNIQUE NOT NULL,
                indexed_at TIMESTAMP NOT NULL,
                file_count INTEGER NOT NULL DEFAULT 0,
                symbol_count INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codebase_id TEXT NOT NULL REFERENCES codebases(id) ON DELETE CASCADE,
                relative_path TEXT NOT NULL,
                mtime REAL NOT NULL,
                size_bytes INTEGER NOT NULL,
                content_hash TEXT NOT NULL,
                symbol_count INTEGER NOT NULL DEFAULT 0,
                UNIQUE(codebase_id, relative_path)
            );

            CREATE TABLE symbols (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codebase_id TEXT NOT NULL REFERENCES codebases(id) ON DELETE CASCADE,
                file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
                qualified_name TEXT NOT NULL,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                signature TEXT,
                return_annotation TEXT,
                is_async BOOLEAN NOT NULL,
                is_private BOOLEAN NOT NULL,
                parent_class TEXT,
                base_classes TEXT,
                summary TEXT,
                docstring TEXT,
                parameters TEXT,
                decorators TEXT,
                file_path TEXT NOT NULL,
                byte_start INTEGER NOT NULL,
                byte_end INTEGER NOT NULL,
                line_end INTEGER NOT NULL,
                content_hash TEXT NOT NULL,
                UNIQUE(codebase_id, qualified_name)
            );

            -- Full-text search table (FTS5)
            CREATE VIRTUAL TABLE symbols_fts USING fts5(
                qualified_name,
                name,
                signature,
                docstring,
                content=symbols,
                content_rowid=id
            );

            -- Indexes for common queries
            CREATE INDEX idx_symbols_kind ON symbols(kind);
            CREATE INDEX idx_symbols_is_async ON symbols(is_async);
            CREATE INDEX idx_symbols_is_private ON symbols(is_private);
            CREATE INDEX idx_symbols_parent_class ON symbols(parent_class);
            CREATE INDEX idx_symbols_file_path ON symbols(file_path);
            CREATE INDEX idx_symbols_qualified_name ON symbols(qualified_name);
        """)
    else:
        raise ValueError(f"Unknown migration version: {version}")

    await conn.commit()


class AsyncDatabaseManager:
    """Async manager for SQLite database connections and operations."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or get_database_path()
        self._initialized = False

    async def initialize(self) -> None:
        """Ensure database schema is up to date (idempotent)."""
        if self._initialized:
            return

        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute("PRAGMA foreign_keys = ON")
            await conn.execute("PRAGMA journal_mode = WAL")  # Better concurrency
            await _execute_migrations(conn)

        self._initialized = True

    async def get_connection(self) -> aiosqlite.Connection:
        """Get a database connection (caller must close)."""
        conn = await aiosqlite.connect(self.db_path)
        await conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _symbol_to_db_row(
        self, symbol: Symbol, codebase_id: str, file_id: int
    ) -> tuple:
        """Convert a Symbol model to database row tuple."""
        return (
            codebase_id,
            file_id,
            symbol.qualified_name,
            symbol.name,
            symbol.kind.value,
            symbol.signature,
            symbol.return_annotation,
            symbol.is_async,
            symbol.is_private,
            symbol.parent_class,
            json.dumps(symbol.base_classes),
            symbol.summary,
            symbol.docstring,
            json.dumps([p.model_dump() for p in symbol.parameters]),
            json.dumps(symbol.decorators),
            symbol.file_path,
            symbol.byte_start,
            symbol.byte_end,
            symbol.line_end,
            symbol.content_hash,
        )

    async def add_codebase(
        self,
        path: Path,
        name: str | None = None,
        indexed_at: datetime | None = None,
    ) -> str:
        """Add or update a codebase in the database.

        Returns the codebase ID (hash of normalized path).
        """
        import hashlib

        normalized_path = str(path.absolute())
        codebase_id = hashlib.sha256(normalized_path.encode()).hexdigest()[:16]

        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute("PRAGMA foreign_keys = ON")
            cursor = await conn.cursor()

            # Upsert codebase
            await cursor.execute(
                """
                INSERT INTO codebases (id, name, path, indexed_at, file_count, symbol_count)
                VALUES (?, ?, ?, ?, 0, 0)
                ON CONFLICT(path) DO UPDATE SET
                    name = COALESCE(EXCLUDED.name, codebases.name),
                    indexed_at = EXCLUDED.indexed_at
                RETURNING id
            """,
                (
                    codebase_id,
                    name,
                    normalized_path,
                    (indexed_at or datetime.now()).isoformat(),
                ),
            )

            result = await cursor.fetchone()
            await conn.commit()

            if not result:
                raise RuntimeError(f"Failed to add codebase: {path}")

            return str(result[0])

    async def update_symbols(
        self,
        codebase_id: str,
        symbols: list[Symbol],
    ) -> None:
        """Update symbols for a codebase (replaces existing symbols)."""
        # Group symbols by file path to create file entries
        symbols_by_file: dict[str, list[Symbol]] = {}
        for s in symbols:
            if s.file_path not in symbols_by_file:
                symbols_by_file[s.file_path] = []
            symbols_by_file[s.file_path].append(s)

        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute("PRAGMA foreign_keys = ON")
            cursor = await conn.cursor()

            # Start transaction
            await cursor.execute("BEGIN")

            try:
                # Delete existing symbols for this codebase
                await cursor.execute(
                    "DELETE FROM symbols WHERE codebase_id = ?", (codebase_id,)
                )

                # Delete existing files for this codebase
                await cursor.execute(
                    "DELETE FROM files WHERE codebase_id = ?", (codebase_id,)
                )

                # Insert files and get their IDs
                file_ids: dict[str, int] = {}
                for file_path, file_symbols in symbols_by_file.items():
                    # Use content_hash from the first symbol (all symbols from same file have same hash)
                    content_hash = file_symbols[0].content_hash if file_symbols else ""
                    await cursor.execute(
                        """
                        INSERT INTO files (
                            codebase_id, relative_path, mtime, size_bytes,
                            content_hash, symbol_count
                        )
                        VALUES (?, ?, 0, 0, ?, ?)
                        RETURNING id
                    """,
                        (
                            codebase_id,
                            file_path,
                            content_hash,
                            len(file_symbols),
                        ),
                    )

                    result = await cursor.fetchone()
                    if not result:
                        raise RuntimeError(f"Failed to insert file: {file_path}")

                    file_ids[file_path] = result[0]

                # Insert symbols
                symbol_rows = []
                for symbol in symbols:
                    file_id = file_ids[symbol.file_path]
                    symbol_rows.append(
                        self._symbol_to_db_row(symbol, codebase_id, file_id)
                    )

                await cursor.executemany(
                    """
                    INSERT OR IGNORE INTO symbols (
                        codebase_id, file_id, qualified_name, name, kind,
                        signature, return_annotation, is_async, is_private,
                        parent_class, base_classes, summary, docstring,
                        parameters, decorators, file_path, byte_start,
                        byte_end, line_end, content_hash
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    symbol_rows,
                )

                # Update codebase statistics
                await cursor.execute(
                    """
                    UPDATE codebases
                    SET file_count = ?, symbol_count = ?, indexed_at = ?
                    WHERE id = ?
                """,
                    (
                        len(symbols_by_file),
                        len(symbols),
                        datetime.now().isoformat(),
                        codebase_id,
                    ),
                )

                await conn.commit()

            except Exception:
                await conn.rollback()
                raise

    async def list_codebases(self) -> list[dict[str, Any]]:
        """List all indexed codebases."""
        async with aiosqlite.connect(self.db_path) as conn:
            cursor = await conn.cursor()
            await cursor.execute("""
                SELECT id, name, path, indexed_at, file_count, symbol_count
                FROM codebases
                ORDER BY indexed_at DESC
            """)

            columns = [desc[0] for desc in cursor.description]
            rows = await cursor.fetchall()
            return [dict(zip(columns, row, strict=False)) for row in rows]

    async def get_codebase(self, codebase_id: str) -> dict[str, Any] | None:
        """Get details for a specific codebase."""
        async with aiosqlite.connect(self.db_path) as conn:
            cursor = await conn.cursor()
            await cursor.execute(
                """
                SELECT id, name, path, indexed_at, file_count, symbol_count
                FROM codebases
                WHERE id = ?
            """,
                (codebase_id,),
            )

            row = await cursor.fetchone()
            if not row:
                return None

            columns = [desc[0] for desc in cursor.description]
            return dict(zip(columns, row, strict=False))

    async def remove_codebase(self, codebase_id: str) -> bool:
        """Remove a codebase and all its symbols from the database.

        Returns True if a codebase was removed.
        """
        async with aiosqlite.connect(self.db_path) as conn:
            cursor = await conn.cursor()
            await cursor.execute("DELETE FROM codebases WHERE id = ?", (codebase_id,))
            await conn.commit()
            return cursor.rowcount > 0

    async def search_symbols(
        self,
        pattern: str | None = None,
        kind: SymbolKind | None = None,
        codebase_ids: list[str] | None = None,
        is_async: bool | None = None,
        is_private: bool | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Search symbols with optional filters.

        Returns a list of symbol dictionaries with codebase context.
        """
        async with aiosqlite.connect(self.db_path) as conn:
            cursor = await conn.cursor()

            # Build query
            query = """
                SELECT
                    s.*,
                    c.name as codebase_name,
                    c.path as codebase_path
                FROM symbols s
                JOIN codebases c ON s.codebase_id = c.id
                WHERE 1=1
            """
            params: list[Any] = []

            if codebase_ids:
                placeholders = ",".join("?" * len(codebase_ids))
                query += f" AND s.codebase_id IN ({placeholders})"
                params.extend(codebase_ids)

            if kind:
                query += " AND s.kind = ?"
                params.append(kind.value)

            if is_async is not None:
                query += " AND s.is_async = ?"
                params.append(is_async)

            if is_private is not None:
                query += " AND s.is_private = ?"
                params.append(is_private)

            if pattern:
                # Simple LIKE pattern for now (could use FTS5 later)
                query += " AND (s.qualified_name LIKE ? OR s.name LIKE ?)"
                like_pattern = f"%{pattern}%"
                params.extend([like_pattern, like_pattern])

            query += " ORDER BY s.qualified_name"

            if limit > 0:
                query += " LIMIT ?"
                params.append(limit)

            await cursor.execute(query, params)
            rows = await cursor.fetchall()
            columns = [desc[0] for desc in cursor.description]
            results = []
            for row in rows:
                symbol_dict = dict(zip(columns, row, strict=False))
                # Parse JSON fields
                for field in ["base_classes", "parameters", "decorators"]:
                    if symbol_dict[field]:
                        symbol_dict[field] = json.loads(symbol_dict[field])
                results.append(symbol_dict)

            return results

    async def get_database_stats(self) -> dict[str, Any]:
        """Get database statistics."""
        async with aiosqlite.connect(self.db_path) as conn:
            cursor = await conn.cursor()

            stats = {}

            # Table row counts
            for table in ["codebases", "files", "symbols"]:
                await cursor.execute(f"SELECT COUNT(*) FROM {table}")  # noqa: S608
                row = await cursor.fetchone()
                if row:
                    stats[f"{table}_count"] = row[0]
                else:
                    stats[f"{table}_count"] = 0

            # Symbol counts by kind
            await cursor.execute("""
                SELECT kind, COUNT(*)
                FROM symbols
                GROUP BY kind
                ORDER BY COUNT(*) DESC
            """)
            rows = await cursor.fetchall()
            stats["symbols_by_kind"] = {row[0]: row[1] for row in rows}

            # Codebase statistics
            await cursor.execute("""
                SELECT
                    COUNT(*) as codebase_count,
                    SUM(file_count) as total_files,
                    SUM(symbol_count) as total_symbols
                FROM codebases
            """)
            row = await cursor.fetchone()
            if row:
                stats.update(
                    {
                        "total_codebases": row[0],
                        "total_files": row[1] or 0,
                        "total_symbols": row[2] or 0,
                    }
                )

            return stats

    async def get_symbol_by_qualified_name(
        self, qualified_name: str, codebase_id: str | None = None
    ) -> dict[str, Any] | None:
        """Get a symbol by its qualified name."""
        results = await self.search_symbols(
            pattern=qualified_name,
            codebase_ids=[codebase_id] if codebase_id else None,
            limit=1,
        )

        for r in results:
            if r["qualified_name"].lower() == qualified_name.lower():
                return r
        return None
