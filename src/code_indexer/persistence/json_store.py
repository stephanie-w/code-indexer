from datetime import datetime
import hashlib
import json
import logging
from pathlib import Path

from ..models import FileEntry, Index, Symbol


def save_index(index: Index, index_path: Path) -> None:
    """Save the index to a JSON file."""
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(index.model_dump_json(indent=2))


def load_index(index_path: Path) -> Index | None:
    """Load the index from a JSON file."""
    if not index_path.exists():
        return None
    try:
        with open(index_path, encoding="utf-8") as f:
            data = json.load(f)
            return Index.model_validate(data)
    except Exception as e:
        print(f"Error loading index from {index_path}: {e}")
        return None


def compute_file_hash(file_path: Path) -> str:
    """Compute the SHA256 hash of a file's content."""
    hasher = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception as e:
        print(f"Error hashing file {file_path}: {e}")
        return ""


def check_file_staleness(file_path: Path, old_hash: str, old_mtime: float) -> bool:
    """Check if a file is stale based on mtime and hash."""
    if not file_path.exists():
        return True

    stat = file_path.stat()
    if stat.st_mtime == old_mtime:
        return False

    new_hash = compute_file_hash(file_path)
    return new_hash != old_hash


def create_file_entry(file_path: Path, root_path: Path, symbol_count: int) -> FileEntry:
    """Create a FileEntry for a file."""
    stat = file_path.stat()
    rel_path = str(file_path.relative_to(root_path))
    return FileEntry(
        relative_path=rel_path,
        mtime=stat.st_mtime,
        size_bytes=stat.st_size,
        content_hash=compute_file_hash(file_path),
        symbol_count=symbol_count,
    )


def build_index(
    root_path: Path, symbols: list[Symbol], version: str = "0.1.0"
) -> Index:
    """Build an Index object from a list of symbols and root path."""
    files = {}

    # Group symbols by file path to create FileEntry objects
    symbols_by_file: dict[str, list[Symbol]] = {}
    for s in symbols:
        if s.file_path not in symbols_by_file:
            symbols_by_file[s.file_path] = []
        symbols_by_file[s.file_path].append(s)

    for rel_path, file_symbols in symbols_by_file.items():
        file_path = root_path / rel_path
        if file_path.exists():
            files[rel_path] = create_file_entry(file_path, root_path, len(file_symbols))

    return Index(
        version=version,
        root_path=str(root_path.absolute()),
        indexed_at=datetime.now().isoformat(),
        files=files,
        symbols=symbols,
    )
