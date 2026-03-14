import os
from pathlib import Path
import time

import click
from xdg_base_dirs import xdg_cache_home


def format_duration(seconds: float) -> str:
    """Format duration in seconds to a human-readable string."""
    if seconds < 1:
        return f"{seconds * 1000:.2f}ms"
    return f"{seconds:.2f}s"


def validate_directory_path(ctx: any, param: any, value: str) -> Path:
    """Click validator for directory paths."""
    path = Path(value)
    if not path.exists():
        raise click.BadParameter(f"Directory {value} does not exist.")
    if not path.is_dir():
        raise click.BadParameter(f"{value} is not a directory.")
    return path.absolute()


class IndexPathResolver:
    """Resolver for index file paths."""

    @staticmethod
    def get_index_path(root_path: Path) -> Path:
        """
        Get the path to the index file for a given codebase root.
        We store it in XDG_CACHE_HOME/code-indexer/indices/<hash_of_root_path>.json
        """
        import hashlib

        root_hash = hashlib.sha256(str(root_path.absolute()).encode()).hexdigest()[:16]
        cache_dir = xdg_cache_home() / "code-indexer" / "indices"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir / f"{root_hash}.json"
