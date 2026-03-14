"""Status command for code indexer."""

from datetime import datetime
import logging

import click

from ..formatters.base import FormatterContext, OutputFormatter
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..persistence import DatabaseManager


logger = logging.getLogger("code-indexer")


@click.command()
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def status_command(format: str, verbose: bool) -> None:
    """Show status of the global code index."""
    db = DatabaseManager()

    # Get database statistics
    stats = db.get_database_stats()
    codebases = db.list_codebases()

    formatter: OutputFormatter
    if format == "json":
        formatter = JSONFormatter()
        context = FormatterContext(
            data={
                "stats": stats,
                "codebases": codebases,
            },
            verbose=verbose,
        )
        click.echo(formatter.format(context))
        return

    # Text format
    formatter = TextFormatter()

    # Show summary
    click.echo("=== Code Indexer Status ===")
    click.echo(f"Database path: {db.db_path}")
    click.echo(f"Total codebases: {stats.get('total_codebases', 0)}")
    click.echo(f"Total files: {stats.get('total_files', 0)}")
    click.echo(f"Total symbols: {stats.get('total_symbols', 0)}")

    if stats.get("symbols_by_kind"):
        click.echo("\nSymbols by kind:")
        for kind, count in stats["symbols_by_kind"].items():
            click.echo(f"  {kind}: {count}")

    if codebases:
        click.echo("\nIndexed codebases:")
        for cb in codebases:
            name_display = cb["name"] or "(no name)"
            indexed_at = cb["indexed_at"]
            if isinstance(indexed_at, str):
                # Try to parse and format
                try:
                    dt = datetime.fromisoformat(indexed_at.replace("Z", "+00:00"))
                    indexed_display = dt.strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    indexed_display = indexed_at
            else:
                indexed_display = str(indexed_at)

            click.echo(f"  {cb['id']}: {name_display}")
            click.echo(f"    Path: {cb['path']}")
            click.echo(f"    Files: {cb['file_count']}, Symbols: {cb['symbol_count']}")
            click.echo(f"    Indexed: {indexed_display}")
    else:
        click.echo("\nNo codebases indexed yet.")

    if verbose:
        click.echo("\nDetailed database stats:")
        context = FormatterContext(data=stats, verbose=verbose)
        click.echo(formatter.format(context))
