"""Search command for code indexer."""

import logging
from pathlib import Path

import click

from ..formatters.base import FormatterContext, OutputFormatter
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..models import SymbolKind
from ..persistence import DatabaseManager
from .workspace import resolve_query_codebases


logger = logging.getLogger("code-indexer")


@click.command()
@click.argument("pattern", required=False)
@click.option(
    "--kind",
    "-k",
    type=click.Choice([k.value for k in SymbolKind]),
    help="Filter by symbol kind",
)
@click.option(
    "--codebase",
    "-c",
    "codebase_ids",
    multiple=True,
    help="Explicit codebase ID(s) to search; bypasses implicit workspace refresh",
)
@click.option(
    "--all-codebases",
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
    "--async/--no-async",
    "is_async",
    default=None,
    help="Filter by async status",
)
@click.option(
    "--private/--no-private",
    "is_private",
    default=None,
    help="Filter by private status (starting with '_')",
)
@click.option(
    "--limit",
    "-l",
    type=int,
    default=100,
    help="Maximum number of results (0 for unlimited)",
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def search_command(
    pattern: str | None,
    kind: str | None,
    codebase_ids: tuple[str, ...],
    all_codebases: bool,
    path: Path | None,
    is_async: bool | None,
    is_private: bool | None,
    limit: int,
    format: str,
    verbose: bool,
) -> None:
    """Search symbols.

    By default, resolves the current git worktree/workspace (cwd) and
    incrementally refreshes changed files when no codebase selector is given.
    Explicit selectors (--codebase or --all) bypass implicit workspace refresh.
    """
    db = DatabaseManager()
    target_codebase_ids = resolve_query_codebases(
        db,
        codebase_ids=codebase_ids,
        all_codebases=all_codebases,
        path=path,
    )

    # Convert kind string to SymbolKind enum
    kind_enum: SymbolKind | None = None
    if kind:
        kind_enum = SymbolKind(kind)

    # Perform search
    results = db.search_symbols(
        pattern=pattern,
        kind=kind_enum,
        codebase_ids=target_codebase_ids,
        is_async=is_async,
        is_private=is_private,
        limit=limit if limit > 0 else 0,
    )

    total_results = len(results)

    # Format output
    formatter: OutputFormatter
    if format == "json":
        formatter = JSONFormatter()
        context = FormatterContext(
            data={
                "results": results,
                "total": total_results,
                "limit": limit,
            },
            verbose=verbose,
        )
        click.echo(formatter.format(context))
        return

    # Text format
    if not results:
        click.echo("No symbols found.")
        return

    formatter = TextFormatter()
    context = FormatterContext(data=results, verbose=verbose)

    # Show summary
    codebase_count = len({r["codebase_id"] for r in results})
    click.echo(f"Found {total_results} symbol(s) across {codebase_count} codebase(s)")
    if limit > 0 and total_results >= limit:
        click.echo(f"Limited to {limit} results. Use --limit 0 for unlimited.")

    # Show results (formatter handles verbose output)
    click.echo("\n" + formatter.format(context))
