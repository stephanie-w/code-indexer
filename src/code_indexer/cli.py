import asyncio
import logging
import sys

import click

from .commands import (
    codebases_group,
    db_group,
    find_imports_command,
    get_source_command,
    index_command,
    outline_command,
    search_command,
    status_command,
)


@click.group(
    invoke_without_command=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def cli() -> None:
    """Code indexer (MCP) - CLI interface for indexing and searching Python codebases"""
    pass


cli.add_command(index_command, name="index")
cli.add_command(outline_command, name="outline")
cli.add_command(search_command, name="search")
cli.add_command(find_imports_command, name="find-imports")
cli.add_command(get_source_command, name="get_source")
cli.add_command(status_command, name="status")
cli.add_command(codebases_group, name="codebases")
cli.add_command(db_group, name="db")


@cli.command()
def server() -> None:
    """Start the MCP server (stdio)."""
    from .server import run_server

    try:
        asyncio.run(run_server())
    except KeyboardInterrupt:
        pass
    except Exception:
        logger = logging.getLogger("code-indexer")
        logger.exception("Server failed to start")
        sys.exit(1)


def main() -> None:
    try:
        cli()
    except KeyboardInterrupt:
        pass
    except Exception:
        logger = logging.getLogger("code-indexer")
        logger.exception("CLI error")
        sys.exit(1)


if __name__ == "__main__":
    main()
