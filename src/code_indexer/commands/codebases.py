"""Codebase management commands."""

import logging
from typing import Any

import click

from ..formatters.base import FormatterContext, OutputFormatter
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..persistence import DatabaseManager


logger = logging.getLogger("code-indexer")


@click.group(name="codebases")
def codebases_group() -> None:
    """Manage indexed codebases."""
    pass


@codebases_group.command(name="list")
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
def list_codebases(format: str) -> None:
    """List all indexed codebases."""
    db = DatabaseManager()
    codebases = db.list_codebases()

    if format == "json":
        formatter = JSONFormatter()
        context = FormatterContext(data=codebases, verbose=False)
        click.echo(formatter.format(context))
        return

    # Text format
    if not codebases:
        click.echo("No codebases indexed.")
        return

    click.echo("Indexed codebases:")
    for cb in codebases:
        name_display = cb["name"] or "(no name)"
        click.echo(f"  {cb['id']}: {name_display}")
        click.echo(f"    Path: {cb['path']}")
        click.echo(f"    Files: {cb['file_count']}, Symbols: {cb['symbol_count']}")
        click.echo(f"    Indexed: {cb['indexed_at']}")
        click.echo()


@codebases_group.command(name="info")
@click.argument("codebase_id")
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
def info_codebase(codebase_id: str, format: str) -> None:
    """Show detailed information about a codebase."""
    db = DatabaseManager()
    codebase = db.get_codebase(codebase_id)

    if not codebase:
        click.echo(f"Codebase not found: {codebase_id}", err=True)
        return

    if format == "json":
        formatter = JSONFormatter()
        context = FormatterContext(data=codebase, verbose=False)
        click.echo(formatter.format(context))
        return

    # Text format
    click.echo(f"Codebase ID: {codebase['id']}")
    click.echo(f"Name: {codebase['name'] or '(no name)'}")
    click.echo(f"Path: {codebase['path']}")
    click.echo(f"Files: {codebase['file_count']}")
    click.echo(f"Symbols: {codebase['symbol_count']}")
    click.echo(f"Indexed at: {codebase['indexed_at']}")


@codebases_group.command(name="remove")
@click.argument("codebase_id")
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation prompt")
def remove_codebase(codebase_id: str, yes: bool) -> None:
    """Remove a codebase from the index."""
    db = DatabaseManager()
    codebase = db.get_codebase(codebase_id)

    if not codebase:
        click.echo(f"Codebase not found: {codebase_id}", err=True)
        return

    if not yes:
        name_display = codebase["name"] or "(no name)"
        click.echo(f"Codebase: {name_display}")
        click.echo(f"Path: {codebase['path']}")
        click.echo(
            f"Files: {codebase['file_count']}, Symbols: {codebase['symbol_count']}"
        )
        click.confirm(
            f"Are you sure you want to remove codebase {codebase_id}?",
            abort=True,
        )

    removed = db.remove_codebase(codebase_id)
    if removed:
        click.echo(f"Removed codebase: {codebase_id}")
    else:
        click.echo(f"Failed to remove codebase: {codebase_id}", err=True)


# Export the group
__all__ = ["codebases_group"]
