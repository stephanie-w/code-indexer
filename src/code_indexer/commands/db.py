"""Database investigation commands."""

import json
import logging
from pathlib import Path
import sqlite3
from typing import Any

import click

from ..formatters.base import FormatterContext, OutputFormatter
from ..formatters.json_fmt import JSONFormatter
from ..formatters.text import TextFormatter
from ..persistence import DatabaseManager, get_database_path


logger = logging.getLogger("code-indexer.db")


@click.group(name="db")
def db_group() -> None:
    """Database investigation and maintenance commands."""
    pass


@db_group.command(name="stats")
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
def db_stats(format: str) -> None:
    """Show database statistics."""
    db = DatabaseManager()
    stats = db.get_database_stats()

    if format == "json":
        formatter = JSONFormatter()
        context = FormatterContext(data=stats, verbose=False)
        click.echo(formatter.format(context))
        return

    # Text format
    click.echo("Database Statistics:")
    click.echo(f"Total codebases: {stats.get('total_codebases', 0)}")
    click.echo(f"Total files: {stats.get('total_files', 0)}")
    click.echo(f"Total symbols: {stats.get('total_symbols', 0)}")

    if stats.get("symbols_by_kind"):
        click.echo("\nSymbols by kind:")
        for kind, count in stats["symbols_by_kind"].items():
            click.echo(f"  {kind}: {count}")

    click.echo("\nTable row counts:")
    for key, value in stats.items():
        if key.endswith("_count") and key not in (
            "total_codebases",
            "total_files",
            "total_symbols",
        ):
            table_name = key.replace("_count", "")
            click.echo(f"  {table_name}: {value}")


@db_group.command(name="tables")
def db_tables() -> None:
    """List all tables with row counts."""
    db_path = get_database_path()
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table'
            ORDER BY name
        """)
        tables = cursor.fetchall()

        click.echo("Database tables:")
        for (table_name,) in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
            count = cursor.fetchone()[0]
            click.echo(f"  {table_name}: {count} rows")


@db_group.command(name="query")
@click.argument("sql")
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
def db_query(sql: str, format: str) -> None:
    """Execute a read-only SQL query (for debugging).

    WARNING: Only use for debugging. The query must be read-only.
    """
    # Basic safety check: reject queries that modify data
    sql_lower = sql.lower().strip()
    forbidden_keywords = [
        "insert",
        "update",
        "delete",
        "drop",
        "alter",
        "create",
        "replace",
    ]
    for keyword in forbidden_keywords:
        if f" {keyword} " in f" {sql_lower} ":
            click.echo(f"Error: Query contains forbidden keyword '{keyword}'", err=True)
            click.echo("Only read-only queries are allowed.", err=True)
            return

    db_path = get_database_path()
    try:
        with sqlite3.connect(db_path) as conn:
            conn.execute("BEGIN")
            cursor = conn.cursor()
            cursor.execute(sql)

            # Try to fetch results (might be empty for non-SELECT)
            try:
                rows = cursor.fetchall()
                columns = (
                    [desc[0] for desc in cursor.description]
                    if cursor.description
                    else []
                )
            except sqlite3.ProgrammingError:
                # No results (e.g., PRAGMA)
                rows = []
                columns = []

            conn.rollback()  # Ensure no changes are committed

            if format == "json":
                result = {
                    "columns": columns,
                    "rows": rows,
                    "rowcount": len(rows),
                }
                formatter = JSONFormatter()
                context = FormatterContext(data=result, verbose=False)
                click.echo(formatter.format(context))
                return

            # Text format
            if columns:
                click.echo(" | ".join(columns))
                click.echo("-" * (len(" | ".join(columns))))
                for row in rows:
                    click.echo(" | ".join(str(cell) for cell in row))
                click.echo(f"\n{len(rows)} row(s)")
            else:
                click.echo("Query executed successfully (no results)")

    except sqlite3.Error as e:
        click.echo(f"SQL error: {e}", err=True)


@db_group.command(name="export")
@click.argument("output_path", type=click.Path())
def db_export(output_path: str) -> None:
    """Export database contents to a JSON file (for debugging)."""
    DatabaseManager()
    db_path = get_database_path()

    if not db_path.exists():
        click.echo("Database does not exist.", err=True)
        return

    # Collect data from all tables
    data = {}
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table'
            ORDER BY name
        """)
        tables = cursor.fetchall()

        for (table_name,) in tables:
            cursor.execute(f"SELECT * FROM {table_name}")
            rows = cursor.fetchall()
            data[table_name] = [dict(row) for row in rows]

    # Write to file
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)

    click.echo(f"Database exported to {output_path}")


@db_group.command(name="vacuum")
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation prompt")
def db_vacuum(yes: bool) -> None:
    """Run VACUUM to optimize database storage."""
    if not yes:
        click.confirm(
            "Running VACUUM will rebuild the database file and may take a while. Continue?",
            abort=True,
        )

    db_path = get_database_path()
    with sqlite3.connect(db_path) as conn:
        conn.execute("VACUUM")

    click.echo("Database optimized.")


# Export the group
__all__ = ["db_group"]
