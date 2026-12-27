"""SQLite database storage for code indexer."""

from datetime import datetime
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any

from xdg_base_dirs import xdg_cache_home

from ..models import Symbol, SymbolKind


logger = logging.getLogger("code-indexer.db")


SCHEMA_VERSION = 2


def get_database_path() -> Path:
    """Get the path to the global SQLite database."""
    cache_dir = xdg_cache_home() / "code-indexer"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "code-indexer.db"


def _execute_migrations(conn: sqlite3.Connection) -> None:
    """Execute database migrations up to the current schema version."""
    cursor = conn.cursor()

    # Create migrations table if it doesn't exist
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Get current version
    cursor.execute("SELECT MAX(version) FROM schema_migrations")
    result = cursor.fetchone()
    current_version = result[0] if result[0] is not None else 0

    # Apply missing migrations
    for version in range(current_version + 1, SCHEMA_VERSION + 1):
        logger.info(f"Applying database migration to version {version}")
        _apply_migration(conn, version)
        cursor.execute("INSERT INTO schema_migrations (version) VALUES (?)", (version,))

    conn.commit()


def _apply_migration(conn: sqlite3.Connection, version: int) -> None:
    """Apply a specific migration version."""
    cursor = conn.cursor()

    if version == 1:
        # Initial schema
        cursor.executescript("""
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
    elif version == 2:
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS imports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codebase_id TEXT NOT NULL REFERENCES codebases(id) ON DELETE CASCADE,
                file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
                imported_module TEXT NOT NULL,
                imported_name TEXT,
                line_number INTEGER NOT NULL,
                UNIQUE(codebase_id, file_id, imported_module, imported_name, line_number)
            );

            CREATE INDEX IF NOT EXISTS idx_imports_module ON imports(imported_module);
        """)
    else:
        raise ValueError(f"Unknown migration version: {version}")


class DatabaseManager:
    """Manages SQLite database connections and operations."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or get_database_path()
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        """Ensure database schema is up to date."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")  # Better concurrency
            _execute_migrations(conn)

    def get_connection(self) -> sqlite3.Connection:
        """Get a database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def add_codebase(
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

        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Upsert codebase
            cursor.execute(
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

            result = cursor.fetchone()
            conn.commit()

            if not result:
                raise RuntimeError(f"Failed to add codebase: {path}")

            return str(result[0])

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

    def update_symbols(
        self,
        codebase_id: str,
        symbols: list[Symbol],
        imports_by_file: dict[str, list[dict[str, Any]]] | None = None,
    ) -> None:
        """Update symbols for a codebase (replaces existing symbols).

        Args:
            codebase_id: The codebase ID
            symbols: List of Symbol objects
            imports_by_file: Optional dict mapping file_path to list of import dicts
        """
        # Group symbols by file path to create file entries
        symbols_by_file: dict[str, list[Symbol]] = {}
        for s in symbols:
            if s.file_path not in symbols_by_file:
                symbols_by_file[s.file_path] = []
            symbols_by_file[s.file_path].append(s)

        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Start transaction
            cursor.execute("BEGIN")

            try:
                # Delete existing symbols for this codebase
                cursor.execute(
                    "DELETE FROM symbols WHERE codebase_id = ?", (codebase_id,)
                )

                # Delete existing imports for this codebase
                cursor.execute(
                    "DELETE FROM imports WHERE codebase_id = ?", (codebase_id,)
                )

                # Delete existing files for this codebase
                cursor.execute(
                    "DELETE FROM files WHERE codebase_id = ?", (codebase_id,)
                )

                # Insert files and get their IDs
                file_ids: dict[str, int] = {}
                for file_path, file_symbols in symbols_by_file.items():
                    # Use content_hash from the first symbol (all symbols from same file have same hash)
                    content_hash = file_symbols[0].content_hash if file_symbols else ""
                    cursor.execute(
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

                    result = cursor.fetchone()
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

                cursor.executemany(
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

                # Insert imports
                if imports_by_file:
                    import_rows = []
                    for file_path, file_imports in imports_by_file.items():
                        fid = file_ids.get(file_path)
                        if fid is None:
                            continue
                        for imp in file_imports:
                            import_rows.append(
                                (
                                    codebase_id,
                                    fid,
                                    imp["imported_module"],
                                    imp.get("imported_name"),
                                    imp["line_number"],
                                )
                            )
                    if import_rows:
                        cursor.executemany(
                            """
                            INSERT OR IGNORE INTO imports (
                                codebase_id, file_id, imported_module, imported_name, line_number
                            )
                            VALUES (?, ?, ?, ?, ?)
                        """,
                            import_rows,
                        )

                # Update codebase statistics
                cursor.execute(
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

                conn.commit()

            except Exception:
                conn.rollback()
                raise

    def list_codebases(self) -> list[dict[str, Any]]:
        """List all indexed codebases."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, name, path, indexed_at, file_count, symbol_count
                FROM codebases
                ORDER BY indexed_at DESC
            """)

            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row, strict=False)) for row in cursor.fetchall()]

    def get_codebase(self, codebase_id: str) -> dict[str, Any] | None:
        """Get details for a specific codebase."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, name, path, indexed_at, file_count, symbol_count
                FROM codebases
                WHERE id = ?
            """,
                (codebase_id,),
            )

            row = cursor.fetchone()
            if not row:
                return None

            columns = [desc[0] for desc in cursor.description]
            return dict(zip(columns, row, strict=False))

    def get_codebase_by_path(self, path: Path) -> dict[str, Any] | None:
        """Get details for the codebase registered at a filesystem path."""
        normalized_path = str(path.absolute())
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, name, path, indexed_at, file_count, symbol_count
                FROM codebases
                WHERE path = ?
            """,
                (normalized_path,),
            )

            row = cursor.fetchone()
            if not row:
                return None

            columns = [desc[0] for desc in cursor.description]
            return dict(zip(columns, row, strict=False))

    def get_codebase_files(self, codebase_id: str) -> dict[str, dict[str, Any]]:
        """Return indexed file metadata keyed by relative path."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT relative_path, mtime, size_bytes, content_hash, symbol_count
                FROM files
                WHERE codebase_id = ?
            """,
                (codebase_id,),
            )

            columns = [desc[0] for desc in cursor.description]
            return {
                row[0]: dict(zip(columns, row, strict=False))
                for row in cursor.fetchall()
            }

    def apply_file_changes(
        self,
        codebase_id: str,
        *,
        file_metadata: dict[str, tuple[float, int, str]],
        changed_paths: list[str],
        removed_paths: list[str],
        metadata_updates: dict[str, tuple[float, int]],
        symbols: list[Symbol],
        imports_by_file: dict[str, list[dict[str, Any]]],
    ) -> None:
        """Apply an incremental set of file changes to a codebase."""
        symbols_by_file: dict[str, list[Symbol]] = {}
        for symbol in symbols:
            symbols_by_file.setdefault(symbol.file_path, []).append(symbol)

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN")
            try:
                for relative_path in removed_paths:
                    cursor.execute(
                        "DELETE FROM files WHERE codebase_id = ? AND relative_path = ?",
                        (codebase_id, relative_path),
                    )

                for relative_path in changed_paths:
                    cursor.execute(
                        "DELETE FROM files WHERE codebase_id = ? AND relative_path = ?",
                        (codebase_id, relative_path),
                    )

                    mtime, size_bytes, content_hash = file_metadata[relative_path]
                    file_symbols = symbols_by_file.get(relative_path, [])
                    cursor.execute(
                        """
                        INSERT INTO files (
                            codebase_id, relative_path, mtime, size_bytes,
                            content_hash, symbol_count
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        RETURNING id
                    """,
                        (
                            codebase_id,
                            relative_path,
                            mtime,
                            size_bytes,
                            content_hash,
                            len(file_symbols),
                        ),
                    )

                    result = cursor.fetchone()
                    if not result:
                        raise RuntimeError(f"Failed to insert file: {relative_path}")
                    file_id = result[0]

                    if file_symbols:
                        symbol_rows = [
                            self._symbol_to_db_row(symbol, codebase_id, file_id)
                            for symbol in file_symbols
                        ]
                        cursor.executemany(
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

                    file_imports = imports_by_file.get(relative_path, [])
                    if file_imports:
                        import_rows = [
                            (
                                codebase_id,
                                file_id,
                                imp["imported_module"],
                                imp.get("imported_name"),
                                imp["line_number"],
                            )
                            for imp in file_imports
                        ]
                        cursor.executemany(
                            """
                            INSERT OR IGNORE INTO imports (
                                codebase_id, file_id, imported_module, imported_name, line_number
                            )
                            VALUES (?, ?, ?, ?, ?)
                        """,
                            import_rows,
                        )

                for relative_path, (mtime, size_bytes) in metadata_updates.items():
                    cursor.execute(
                        """
                        UPDATE files
                        SET mtime = ?, size_bytes = ?
                        WHERE codebase_id = ? AND relative_path = ?
                    """,
                        (mtime, size_bytes, codebase_id, relative_path),
                    )

                cursor.execute(
                    """
                    SELECT COUNT(*), COALESCE(SUM(symbol_count), 0)
                    FROM files
                    WHERE codebase_id = ?
                """,
                    (codebase_id,),
                )
                counts = cursor.fetchone()
                file_count = counts[0] if counts else 0
                symbol_count = counts[1] if counts else 0

                cursor.execute(
                    """
                    UPDATE codebases
                    SET file_count = ?, symbol_count = ?, indexed_at = ?
                    WHERE id = ?
                """,
                    (file_count, symbol_count, datetime.now().isoformat(), codebase_id),
                )

                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def remove_codebase(self, codebase_id: str) -> bool:
        """Remove a codebase and all its symbols from the database.

        Returns True if a codebase was removed.
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM codebases WHERE id = ?", (codebase_id,))
            conn.commit()
            return cursor.rowcount > 0

    def search_symbols(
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
        with self.get_connection() as conn:
            cursor = conn.cursor()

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

            cursor.execute(query, params)

            columns = [desc[0] for desc in cursor.description]
            results = []
            for row in cursor.fetchall():
                symbol_dict = dict(zip(columns, row, strict=False))
                # Parse JSON fields
                for field in ["base_classes", "parameters", "decorators"]:
                    if symbol_dict[field]:
                        symbol_dict[field] = json.loads(symbol_dict[field])
                results.append(symbol_dict)

            return results

    def get_database_stats(self) -> dict[str, Any]:
        """Get database statistics."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            stats = {}

            # Table row counts - validate table names against allowlist
            allowed_tables = {"codebases", "files", "symbols"}
            for table in ["codebases", "files", "symbols"]:
                if table not in allowed_tables:
                    raise ValueError(f"Invalid table name: {table}")
                cursor.execute(f"SELECT COUNT(*) FROM {table}")  # noqa: S608
                stats[f"{table}_count"] = cursor.fetchone()[0]

            # Symbol counts by kind
            cursor.execute("""
                SELECT kind, COUNT(*)
                FROM symbols
                GROUP BY kind
                ORDER BY COUNT(*) DESC
            """)
            stats["symbols_by_kind"] = dict(cursor.fetchall())

            # Codebase statistics
            cursor.execute("""
                SELECT
                    COUNT(*) as codebase_count,
                    SUM(file_count) as total_files,
                    SUM(symbol_count) as total_symbols
                FROM codebases
            """)
            row = cursor.fetchone()
            if row:
                stats.update(
                    {
                        "total_codebases": row[0],
                        "total_files": row[1] or 0,
                        "total_symbols": row[2] or 0,
                    }
                )

            return stats

    def update_imports(
        self,
        codebase_id: str,
        file_id: int,
        imports: list[dict[str, Any]],
    ) -> None:
        """Update imports for a file."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("BEGIN")
            try:
                # Delete existing imports for this file
                cursor.execute(
                    "DELETE FROM imports WHERE codebase_id = ? AND file_id = ?",
                    (codebase_id, file_id),
                )

                # Insert new imports
                if imports:
                    import_rows = [
                        (
                            codebase_id,
                            file_id,
                            imp["imported_module"],
                            imp.get("imported_name"),
                            imp["line_number"],
                        )
                        for imp in imports
                    ]
                    cursor.executemany(
                        """
                        INSERT OR IGNORE INTO imports (
                            codebase_id, file_id, imported_module, imported_name, line_number
                        )
                        VALUES (?, ?, ?, ?, ?)
                    """,
                        import_rows,
                    )

                conn.commit()

            except Exception:
                conn.rollback()
                raise

    def find_imports(
        self,
        module: str,
        codebase_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Find all imports of a module.

        Returns list of dicts with file_path, line_number, imported_name, imported_module.
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()

            query = """
                SELECT
                    i.imported_module,
                    i.imported_name,
                    i.line_number,
                    f.relative_path as file_path,
                    c.id as codebase_id,
                    c.name as codebase_name,
                    c.path as codebase_path
                FROM imports i
                JOIN files f ON i.file_id = f.id
                JOIN codebases c ON i.codebase_id = c.id
                WHERE i.imported_module = ?
            """
            params: list[Any] = [module]

            if codebase_ids:
                placeholders = ",".join("?" * len(codebase_ids))
                query += f" AND i.codebase_id IN ({placeholders})"
                params.extend(codebase_ids)

            query += " ORDER BY f.relative_path, i.line_number"

            cursor.execute(query, params)

            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row, strict=False)) for row in cursor.fetchall()]
