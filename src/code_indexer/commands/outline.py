"""Outline command for code indexer."""

from pathlib import Path

import click

from ..core.outline import build_outline, render_json, render_text


@click.command()
@click.argument("file")
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
def outline_command(file: str, format: str) -> None:
    """Print a compact structural outline of a Python file without indexing."""
    path = Path(file)
    if not path.exists():
        click.echo(f"Error: file not found: {file}", err=True)
        raise SystemExit(1)

    try:
        source = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        click.echo(f"Error: file not found: {file}", err=True)
        raise SystemExit(1) from None
    except (OSError, UnicodeDecodeError) as exc:
        click.echo(f"Error: cannot read {file}: {exc}", err=True)
        raise SystemExit(1) from None

    try:
        outline = build_outline(file, source)
    except SyntaxError as exc:
        reason = exc.msg or str(exc)
        click.echo(f"Error: cannot parse {file}: {reason}", err=True)
        raise SystemExit(1) from None

    if format == "json":
        click.echo(render_json(outline))
    else:
        click.echo(render_text(outline))
