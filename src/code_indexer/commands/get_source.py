"""Get source command for code indexer."""

import logging
from pathlib import Path
from typing import Any

import click

from ..formatters.base import FormatterContext
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..persistence import DatabaseManager
from .workspace import resolve_query_codebases


logger = logging.getLogger("code-indexer")


def get_symbol_by_qualified_name(
    db: DatabaseManager, qualified_name: str, codebase_id: str | None = None
) -> dict[str, Any] | None:
    """Get a symbol by its qualified name."""
    # Simple implementation: search for the symbol
    results = db.search_symbols(
        pattern=qualified_name,
        codebase_ids=[codebase_id] if codebase_id else None,
        limit=1,
    )

    for r in results:
        if r["qualified_name"].lower() == qualified_name.lower():
            return r
    return None


def retrieve_symbol_source(symbol: dict, codebase_root: Path) -> str:
    """Retrieve source code for a symbol from its file."""
    file_path = codebase_root / symbol["file_path"]
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file_path, encoding="utf-8") as f:
        content = f.read()

    # Extract using byte offsets with proper UTF-8 handling
    byte_start = symbol["byte_start"]
    byte_end = symbol["byte_end"]

    # Encode to bytes, slice, then decode back to string
    content_bytes = content.encode("utf-8")
    source_bytes = content_bytes[byte_start:byte_end]
    source = source_bytes.decode("utf-8")
    return source


@click.command()
@click.argument("qualified_name")
@click.option(
    "--codebase",
    "-c",
    "codebase_id",
    type=str,
    help="Explicit codebase ID; bypasses implicit workspace refresh",
)
@click.option(
    "--all",
    "-a",
    "all_codebases",
    is_flag=True,
    default=False,
    help="Search all indexed codebases; bypasses implicit workspace refresh",
)
@click.option(
    "--path",
    type=click.Path(exists=True, file_okay=False, dir_okay=True, path_type=Path),
    default=None,
    help=(
        "Workspace directory to resolve and refresh instead of the current "
        "working directory (cwd). Cannot be combined with --codebase or --all."
    ),
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def get_source_command(
    qualified_name: str,
    codebase_id: str | None,
    all_codebases: bool,
    path: Path | None,
    format: str,
    verbose: bool,
) -> None:
    """Retrieve source code for a symbol by its qualified name.

    By default, resolves the current git worktree/workspace (cwd) and
    incrementally refreshes changed files when no codebase selector is given.
    Explicit selectors (--codebase or --all) bypass implicit workspace refresh.
    """
    db = DatabaseManager()
    explicit_ids = (codebase_id,) if codebase_id is not None else ()
    resolved_ids = resolve_query_codebases(
        db,
        codebase_ids=explicit_ids,
        all_codebases=all_codebases,
        path=path,
    )
    target_codebase_id = resolved_ids[0] if resolved_ids else None

    # Find the symbol
    symbol = get_symbol_by_qualified_name(db, qualified_name, target_codebase_id)
    if not symbol:
        click.echo(f"Symbol not found: {qualified_name}", err=True)
        return

    # Get codebase path
    codebase_info = db.get_codebase(symbol["codebase_id"])
    if not codebase_info:
        click.echo(f"Codebase not found: {symbol['codebase_id']}", err=True)
        return

    codebase_root = Path(codebase_info["path"])

    # Retrieve source
    try:
        source = retrieve_symbol_source(symbol, codebase_root)
    except FileNotFoundError as e:
        click.echo(f"Error retrieving source: {e}", err=True)
        raise click.Abort() from e
    except Exception as e:
        logger.exception("Error retrieving source")
        click.echo(f"Error retrieving source: {e}", err=True)
        raise click.Abort() from e

    if format == "json":
        formatter = JSONFormatter()
        context = FormatterContext(
            data={
                "symbol": symbol,
                "source": source,
                "codebase": codebase_info,
            },
            verbose=verbose,
        )
        click.echo(formatter.format(context))
    else:
        # Text format
        click.echo(f"Symbol: {symbol['qualified_name']} ({symbol['kind']})")
        click.echo(f"Codebase: {codebase_info.get('name', symbol['codebase_id'])}")
        click.echo(f"File: {symbol['file_path']}")
        click.echo(f"\n--- Source ---\n{source}")
