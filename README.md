# Codebase Indexer

A CLI for discovering and retrieving Python code by symbol. Can run a MCP server. Indexes Python codebases at the symbol level, enabling AI agents to efficiently explore large codebases while minimizing window usage.


## Features:

- Fast Symbol Indexing: Parse Python files using AST and extract symbol metadata
- Efficient Retrieval: O(1) source code retrieval using byte-offset seeking
- Rich Filtering: Search symbols by name pattern, kind, module, async status, and privacy
- Staleness Detection: Automatic detection of modified files using mtime and content hashing
- MCP Protocol: Integrated seamlessly with coding agents

## Installation

```bash
pip install code-indexer
```

Or install from source:

```bash
uv pip install -e .
```

## Usage

### Indexing a Codebase

```bash
code-indexer index /path/to/python/project
code-indexer index /path/to/python/project --name "My Project"
code-indexer index /path/to/python/project --format json
code-indexer index /path/to/python/project --verbose
```

### Searching Symbols

```bash
# Search all codebases
code-indexer search "function_name"
code-indexer search "class_name"

# Filter by kind
code-indexer search --kind function
code-indexer search --kind class
code-indexer search --kind method

# Filter by async/private status
code-indexer search "async_" --async
code-indexer search "_private" --private

# Limit results
code-indexer search "test" --limit 50

# Output as JSON
code-indexer search "function" --format json
```

### Retrieving Source Code

```bash
code-indexer get_source module.ClassName.method_name
code-indexer get_source module.function_name
code-indexer get_source function_name --codebase <codebase_id>
code-indexer get_source function_name --format json
```

### Checking Status

```bash
# Show overall status
code-indexer status
code-indexer status --verbose
code-indexer status --format json
```

### Managing Codebases

```bash
# List all indexed codebases
code-indexer codebases list

# Show detailed info about a codebase
code-indexer codebases info <codebase_id>

# Remove a codebase from the index
code-indexer codebases remove <codebase_id>
code-indexer codebases remove <codebase_id> --yes
```

### Database Commands

```bash
# Show database statistics
code-indexer db stats

# List database tables
code-indexer db tables

# Run a read-only SQL query (debugging)
code-indexer db query "SELECT * FROM symbols LIMIT 10"

# Export database to JSON
code-indexer db export /tmp/db_export.json

# Optimize database
code-indexer db vacuum
```

### Starting the MCP Server

```bash
code-indexer server
```

## Output Formats

All commands support `--format text` (default) or `--format json` output formats.

## Symbol Kinds

When filtering by kind, available options are:
- `class`
- `function`
- `method`
- `variable`
- `constant`
- `module`

