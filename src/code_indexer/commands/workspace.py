"""Workspace resolution and implicit refresh helpers for query commands."""

from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Any

import click

from ..core import indexer as core_indexer
from ..models import Symbol
from ..persistence import DatabaseManager


logger = logging.getLogger("code-indexer")


@dataclass
class WorkspaceIndexResult:
    """Outcome of refreshing a workspace before a query."""

    codebase_id: str
    symbols: list[Symbol]
    imports_by_file: dict[str, list[dict[str, Any]]]
    changed_paths: list[str]
    removed_paths: list[str]


def find_git_worktree_root(target: Path) -> Path | None:
    """Return the enclosing git worktree root, if any."""
    resolved = target.resolve()
    start = resolved if resolved.is_dir() else resolved.parent
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def resolve_workspace_root(target: Path) -> Path:
    """Resolve the canonical workspace root for an implicit query."""
    resolved = target.resolve()
    if not resolved.exists():
        raise click.BadParameter(f"Directory {target} does not exist.")
    if not resolved.is_dir():
        raise click.BadParameter(f"{target} is not a directory.")
    git_root = find_git_worktree_root(resolved)
    return (git_root or resolved).resolve()


def _analyze_workspace(
    root_path: Path,
    existing_files: dict[str, dict[str, Any]],
) -> tuple[
    dict[str, tuple[float, int, str]],
    list[str],
    list[str],
    dict[str, tuple[float, int]],
]:
    current_files = core_indexer.discover_python_files(root_path)
    current_paths = [str(path.relative_to(root_path)) for path in current_files]

    metadata: dict[str, tuple[float, int, str]] = {}
    changed_paths: list[str] = []
    metadata_updates: dict[str, tuple[float, int]] = {}

    for file_path, relative_path in zip(current_files, current_paths, strict=False):
        stat = file_path.stat()
        mtime = stat.st_mtime
        size_bytes = stat.st_size
        existing = existing_files.get(relative_path)

        # Always hash existing files: mtime and size alone can miss edits that
        # preserve both (restored timestamps, coarse timestamp resolution).
        content_hash = core_indexer.compute_file_hash(file_path)
        metadata[relative_path] = (mtime, size_bytes, content_hash)

        if existing is None or existing["content_hash"] != content_hash:
            changed_paths.append(relative_path)
        elif existing["mtime"] != mtime or existing["size_bytes"] != size_bytes:
            metadata_updates[relative_path] = (mtime, size_bytes)

    removed_paths = sorted(set(existing_files) - set(current_paths))
    return metadata, changed_paths, removed_paths, metadata_updates


def refresh_workspace(
    target: Path,
    db: DatabaseManager,
    *,
    name: str | None = None,
) -> WorkspaceIndexResult:
    """Register a workspace if needed and incrementally refresh changed files."""
    root_path = resolve_workspace_root(target)
    existing = db.get_codebase_by_path(root_path)

    if existing is None:
        existing_id = None
        existing_files: dict[str, dict[str, Any]] = {}
    else:
        existing_id = str(existing["id"])
        existing_files = db.get_codebase_files(existing_id)

    metadata, changed_paths, removed_paths, metadata_updates = _analyze_workspace(
        root_path, existing_files
    )

    if (
        existing_id is not None
        and not changed_paths
        and not removed_paths
        and not metadata_updates
    ):
        return WorkspaceIndexResult(existing_id, [], {}, [], [])

    if changed_paths:
        if existing_id is None:
            symbols, imports_by_file = core_indexer.index_directory(root_path)
        else:
            changed_file_paths = [root_path / path for path in sorted(changed_paths)]
            symbols, imports_by_file = core_indexer.index_directory(
                root_path, files=changed_file_paths
            )
    else:
        symbols = []
        imports_by_file = {}

    created_codebase = existing_id is None
    if existing_id is None:
        codebase_id = db.add_codebase(root_path, name=name)
    else:
        codebase_id = existing_id

    try:
        db.apply_file_changes(
            codebase_id,
            file_metadata=metadata,
            changed_paths=sorted(changed_paths),
            removed_paths=removed_paths,
            metadata_updates=metadata_updates,
            symbols=symbols,
            imports_by_file=imports_by_file,
        )
    except Exception:
        if created_codebase:
            db.remove_codebase(codebase_id)
        raise

    return WorkspaceIndexResult(
        codebase_id,
        symbols,
        imports_by_file,
        sorted(changed_paths),
        removed_paths,
    )


def resolve_query_codebases(
    db: DatabaseManager,
    *,
    codebase_ids: tuple[str, ...],
    all_codebases: bool,
    path: Path | None,
) -> list[str] | None:
    """Resolve the codebase filter for a query command.

    Returns None to query all explicitly indexed codebases, or a single
    workspace codebase ID for implicit workspace mode.
    """
    if path is not None and (codebase_ids or all_codebases):
        raise click.UsageError("--path cannot be combined with --codebase or --all")

    if codebase_ids:
        return list(codebase_ids)
    if all_codebases:
        return None

    target = path if path is not None else Path.cwd()
    try:
        result = refresh_workspace(target, db)
    except click.ClickException:
        raise
    except Exception as exc:
        logger.exception("Failed to refresh workspace")
        raise click.ClickException(f"Failed to refresh workspace: {exc}") from exc
    return [result.codebase_id]
