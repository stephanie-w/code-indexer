import logging
from pathlib import Path
import time

import click

from ..core.indexer import index_directory
from ..formatters.base import FormatterContext, OutputFormatter
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..models import Index
from ..persistence import DatabaseManager
from ..utils import format_duration, validate_directory_path


logger = logging.getLogger("code-indexer")


@click.command()
@click.argument("path", type=click.Path(exists=True), callback=validate_directory_path)
@click.option(
    "--name", "-n", type=str, help="Human-readable name for the codebase (optional)"
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def index_command(path: Path, name: str | None, format: str, verbose: bool) -> None:
    """Index a Python codebase and store symbols in global database."""
    start_time = time.time()

    click.echo(f"Indexing codebase at {path}...")

    # TODO: index_directory is still a stub - will need implementation
    symbols = index_directory(path)

    # Store in database
    db = DatabaseManager()
    codebase_id = db.add_codebase(path, name=name)
    db.update_symbols(codebase_id, symbols)

    duration = time.time() - start_time

    # Get updated codebase info
    codebase_info = db.get_codebase(codebase_id)

    # Format output
    if format == "json":
        formatter: OutputFormatter = JSONFormatter()
        context = FormatterContext(
            data={
                "codebase_id": codebase_id,
                "codebase_info": codebase_info,
                "symbols_count": len(symbols),
            },
            verbose=verbose,
        )
        click.echo(formatter.format(context))
    else:
        # Text format
        if codebase_info:
            click.echo(f"Codebase ID: {codebase_id}")
            if codebase_info.get("name"):
                click.echo(f"Name: {codebase_info['name']}")
            click.echo(f"Path: {codebase_info['path']}")
            click.echo(f"Files: {codebase_info['file_count']}")
            click.echo(f"Symbols: {codebase_info['symbol_count']}")
            click.echo(f"Indexed at: {codebase_info['indexed_at']}")

        if verbose and symbols:
            verbose_formatter: OutputFormatter = TextFormatter()
            context = FormatterContext(data=symbols, verbose=verbose)
            click.echo("\nSymbols:")
            click.echo(verbose_formatter.format(context))

    click.echo(f"Indexed {len(symbols)} symbols in {duration:.2f}s")
