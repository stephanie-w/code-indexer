import json
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
from mcp.types import ServerCapabilities, TextContent, Tool, ToolsCapability

from .models import SymbolKind
from .persistence import AsyncDatabaseManager


server = Server("code-indexer-mcp")
db = AsyncDatabaseManager()


async def run_server() -> None:
    """Run the MCP server over stdio."""
    await db.initialize()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="code-indexer-mcp",
                server_version="0.1.0",
                capabilities=ServerCapabilities(tools=ToolsCapability()),
            ),
            False,
            False,
        )


@server.list_tools()  # type: ignore
async def list_tools() -> list[Tool]:
    """List all available MCP tools."""
    return [
        Tool(
            name="search_symbols",
            description="Search for symbols across indexed codebases",
            inputSchema={
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Pattern to search for in symbol names (optional)",
                    },
                    "kind": {
                        "type": "string",
                        "enum": ["class", "function", "method"],
                        "description": "Filter by symbol kind (optional)",
                    },
                    "codebase_id": {
                        "type": "string",
                        "description": "Filter by codebase ID (optional)",
                    },
                    "is_async": {
                        "type": "boolean",
                        "description": "Filter by async status (optional)",
                    },
                    "is_private": {
                        "type": "boolean",
                        "description": "Filter by private status (optional)",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 1000,
                        "default": 50,
                        "description": "Maximum number of results",
                    },
                },
            },
        ),
        Tool(
            name="get_symbol_source",
            description="Retrieve source code for a symbol by its qualified name",
            inputSchema={
                "type": "object",
                "properties": {
                    "qualified_name": {
                        "type": "string",
                        "description": "Fully qualified symbol name (e.g., 'my_module.MyClass.my_method')",
                    },
                    "codebase_id": {
                        "type": "string",
                        "description": "Codebase ID (optional, searches all codebases if not specified)",
                    },
                },
                "required": ["qualified_name"],
            },
        ),
        Tool(
            name="list_codebases",
            description="List all indexed codebases with statistics",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="get_codebase_stats",
            description="Get global database statistics",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
    ]


@server.call_tool()  # type: ignore
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Handle tool calls by dispatching to appropriate handlers."""
    if name == "search_symbols":
        return await handle_search_symbols(arguments)
    elif name == "get_symbol_source":
        return await handle_get_symbol_source(arguments)
    elif name == "list_codebases":
        return await handle_list_codebases(arguments)
    elif name == "get_codebase_stats":
        return await handle_get_codebase_stats(arguments)
    else:
        raise ValueError(f"Unknown tool: {name}")


async def handle_search_symbols(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle search_symbols tool call."""

    pattern = arguments.get("pattern")
    kind_str = arguments.get("kind")
    codebase_id = arguments.get("codebase_id")
    is_async = arguments.get("is_async")
    is_private = arguments.get("is_private")
    limit = arguments.get("limit", 50)

    kind = None
    if kind_str:
        kind = SymbolKind(kind_str)

    codebase_ids = [codebase_id] if codebase_id else None

    results = await db.search_symbols(
        pattern=pattern,
        kind=kind,
        codebase_ids=codebase_ids,
        is_async=is_async,
        is_private=is_private,
        limit=limit,
    )

    # Format results
    if not results:
        return [TextContent(type="text", text="No symbols found.")]

    lines = []
    for symbol in results:
        lines.append(
            f"{symbol['qualified_name']} ({symbol['kind']}) - {symbol['codebase_name'] or symbol['codebase_id']}"
        )
        if symbol.get("summary"):
            lines.append(f"  {symbol['summary']}")
        lines.append("")

    return [TextContent(type="text", text="\n".join(lines))]


async def handle_get_symbol_source(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle get_symbol_source tool call."""

    qualified_name = arguments["qualified_name"]
    codebase_id = arguments.get("codebase_id")

    symbol = await db.get_symbol_by_qualified_name(qualified_name, codebase_id)
    if not symbol:
        return [TextContent(type="text", text=f"Symbol not found: {qualified_name}")]

    # Get codebase path
    codebase_info = await db.get_codebase(symbol["codebase_id"])
    if not codebase_info:
        return [
            TextContent(
                type="text", text=f"Codebase not found: {symbol['codebase_id']}"
            )
        ]

    codebase_root = Path(codebase_info["path"])
    file_path = codebase_root / symbol["file_path"]

    try:
        with open(file_path, encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        return [TextContent(type="text", text=f"Error reading file: {e}")]

    # Extract source using byte offsets
    byte_start = symbol["byte_start"]
    byte_end = symbol["byte_end"]
    source = content[byte_start:byte_end]

    # Format output
    output = f"""Symbol: {symbol["qualified_name"]} ({symbol["kind"]})
Codebase: {codebase_info.get("name", symbol["codebase_id"])}
File: {symbol["file_path"]}

--- Source ---
{source}"""

    return [TextContent(type="text", text=output)]


async def handle_list_codebases(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle list_codebases tool call."""
    codebases = await db.list_codebases()

    if not codebases:
        return [TextContent(type="text", text="No codebases indexed.")]

    lines = []
    for cb in codebases:
        lines.append(
            f"{cb['name'] or cb['id']} ({cb['id'][:8]}): "
            f"{cb['file_count']} files, {cb['symbol_count']} symbols, "
            f"indexed {cb['indexed_at']}"
        )
        lines.append(f"  Path: {cb['path']}")
        lines.append("")

    return [TextContent(type="text", text="\n".join(lines))]


async def handle_get_codebase_stats(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle get_codebase_stats tool call."""
    stats = await db.get_database_stats()

    lines = [
        "Database Statistics:",
        f"- Total codebases: {stats.get('total_codebases', 0)}",
        f"- Total files: {stats.get('total_files', 0)}",
        f"- Total symbols: {stats.get('total_symbols', 0)}",
        "",
        "Symbols by kind:",
    ]

    for kind, count in stats.get("symbols_by_kind", {}).items():
        lines.append(f"  - {kind}: {count}")

    lines.append("")
    lines.append("Table counts:")
    for table in ["codebases", "files", "symbols"]:
        lines.append(f"  - {table}: {stats.get(f'{table}_count', 0)}")

    return [TextContent(type="text", text="\n".join(lines))]
