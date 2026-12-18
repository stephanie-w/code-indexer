"""Find imports command for code indexer."""

from pathlib import Path

import click

from ..formatters.base import FormatterContext, OutputFormatter
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..persistence import DatabaseManager
from .workspace import resolve_query_codebases


@click.command()
@click.argument("module")
@click.option(
    "--codebase",
    "-c",
    "codebase_ids",
    multiple=True,
    help="Explicit codebase ID(s) to search; bypasses implicit workspace refresh",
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
def find_imports_command(
    module: str,
    codebase_ids: tuple[str, ...],
    all_codebases: bool,
    path: Path | None,
    format: str,
    verbose: bool,
) -> None:
    """Find all imports of a module.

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
