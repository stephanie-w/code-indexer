import logging
from pathlib import Path
import time

import click

from ..core.indexer import index_directory
from ..formatters.base import FormatterContext
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..models import Index
from ..persistence import json_store
from ..utils import format_duration, IndexPathResolver, validate_directory_path


logger = logging.getLogger("code-indexer")


@click.command()
@click.argument("path", type=click.Path(exists=True), callback=validate_directory_path)
@click.option(
    "--output", "-o", type=click.Path(), help="Output path for the index file"
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def index_command(path: Path, output: str | None, format: str, verbose: bool) -> None:
    """Index a Python codebase at the given path."""
    start_time = time.time()

    click.echo(f"Indexing codebase at {path}...")

    symbols = index_directory(path)
    index = json_store.build_index(path, symbols)

    duration = time.time() - start_time

    index_path = Path(output) if output else IndexPathResolver.get_index_path(path)
    json_store.save_index(index, index_path)

    formatter = TextFormatter() if format == "text" else JSONFormatter()
    context = FormatterContext(data=index, verbose=verbose)

    click.echo(formatter.format(context))
    click.echo(f"Index saved to {index_path}")
    click.echo(
        f"Indexed {len(symbols)} symbols in {len(index.files)} files. Duration: {format_duration(duration)}"
    )
