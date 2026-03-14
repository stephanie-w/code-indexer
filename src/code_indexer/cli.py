import asyncio

import click

from .commands import get_source_command, index_command, search_command, status_command


@click.group(
    invoke_without_command=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def cli() -> None:
    """Code indexer (MCP) - Cli interface for indexing and serching Python codebases"""
    pass


cli.add_command(index_command, name="index")
cli.add_command(search_command, name="search")
cli.add_command(get_source_command, name="get_source")
cli.add_command(status_command, name="status")


@cli.command()
def server() -> None:
    try:
        asyncio.run(server.main())
    except Exception:
        pass


def main() -> None:
    try:
        cli()
    except Exception:
        pass


if __name__ == "__main__":
    main()
