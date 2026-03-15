"""Find imports command for code indexer."""

import click

from ..formatters.base import FormatterContext, OutputFormatter
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..persistence import DatabaseManager


@click.command()
@click.argument("module")
@click.option(
    "--codebase",
    "-c",
    "codebase_ids",
    multiple=True,
    help="Codebase ID(s) to search (can be used multiple times)",
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def find_imports_command(
    module: str,
    codebase_ids: tuple[str, ...],
    format: str,
    verbose: bool,
) -> None:
    """Find all imports of a module across indexed codebases."""
    db = DatabaseManager()

    target_codebase_ids: list[str] | None = None
    if codebase_ids:
        target_codebase_ids = list(codebase_ids)

    results = db.find_imports(module, target_codebase_ids)

    total_results = len(results)

    if format == "json":
        formatter: OutputFormatter = JSONFormatter()
        context = FormatterContext(
            data={
                "results": results,
                "total": total_results,
                "module": module,
            },
            verbose=verbose,
        )
        click.echo(formatter.format(context))
        return

    if not results:
        click.echo(f"No imports found for module '{module}'.")
        return

    formatter = TextFormatter()
    context = FormatterContext(data=results, verbose=verbose)

    codebase_count = len({r["codebase_id"] for r in results})

    click.echo(
        f"Found {total_results} import(s) of '{module}' across {codebase_count} codebase(s)"
    )

    click.echo("\n" + formatter.format(context))
