import os
from pathlib import Path
import time
from typing import Any

import click
from xdg_base_dirs import xdg_cache_home


def format_duration(seconds: float) -> str:
    """Format duration in seconds to a human-readable string."""
    if seconds < 1:
        return f"{seconds * 1000:.2f}ms"
    return f"{seconds:.2f}s"


def validate_directory_path(ctx: Any, param: Any, value: str) -> Path:
    """Click validator for directory paths."""
    path = Path(value)
    if not path.exists():
        raise click.BadParameter(f"Directory {value} does not exist.")
    if not path.is_dir():
        raise click.BadParameter(f"{value} is not a directory.")
    return path.absolute()


def generate_codebase_id(path: Path) -> str:
    """Generate a unique ID for a codebase from its normalized path."""
    import hashlib

    normalized_path = str(path.absolute())
    return hashlib.sha256(normalized_path.encode()).hexdigest()[:16]
