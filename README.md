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

### Default Workspace Behavior

`search`, `get_source`, and `find-imports` default to the current workspace when no
codebase selector is provided. They resolve the active git worktree root from the
current working directory (cwd), automatically index it on first use, and
incrementally refresh changed, added, or deleted files before querying. Outside a
git worktree, the current directory itself is used as the workspace.

Use `--path <dir>` to target a different workspace directory from any working
directory. Explicit selections bypass implicit workspace refresh: `--codebase <id>`
queries only the named codebase, and `--all` queries all previously indexed
codebases. Combining `--path` with `--codebase` or `--all` is a usage error.

### Indexing a Codebase

```bash
code-indexer index /path/to/python/project
code-indexer index /path/to/python/project --name "My Project"
code-indexer index /path/to/python/project --format json
code-indexer index /path/to/python/project --verbose
```

### Outlining a File

`outline` parses a Python file directly with AST, with no indexing or database
access, and prints a compact skeleton of top-level classes/functions and direct
methods with line ranges and signatures:

```bash
code-indexer outline path/to/module.py
code-indexer outline path/to/module.py --format text
code-indexer outline path/to/module.py --format json
code-indexer outline path/to/module.py --max-sig-chars 80
code-indexer outline path/to/module.py --scope code
code-indexer outline path/to/module.py --diff HEAD~1
code-indexer outline --diff HEAD~1 --scope code
code-indexer outline --diff HEAD~1 --format json
```

`--diff <ref>` compares committed changes in `<ref>...HEAD` using git and emits
only symbols whose line range overlaps added or modified lines, preserving the
enclosing class header for matched methods. Unchanged files emit an empty
outline with exit `0` (header only in text, `"symbols": []` in JSON). Invalid
refs, non-git directories, targets outside the repository, and git failures
print an `Error:` message to stderr and exit `1`. Without `--diff`, git is not
invoked.

`FILE` is optional when `--diff <ref>` is provided: the command auto-discovers
changed `.py` files in `<ref>...HEAD`, skips deleted and non-Python paths,
applies `--scope` before outlining, and filters each file to its changed
symbols (omitting files with no matches). Multi-file text output separates
outlines with a blank line and prints nothing when no files match; multi-file
JSON output is an array `[Outline, ...]` (or `[]`). Omitting both `FILE` and
`--diff` is a usage error (exit `2`). Single-file `--format json` still emits a
single JSON object.

`--scope [all|code|tests]` defaults to `all`. Test files are paths with a
`tests/` or `test/` directory segment, or a filename matching `test_*.py`,
`*_test.py`, or `conftest.py`. `--scope code` excludes test files and
`--scope tests` keeps only test files. On a scope mismatch, the command exits
`0` and emits an empty outline: text prints only the header line, and JSON
keeps `path` and `line_count` with `"symbols": []`. File validation still runs
first, so missing or invalid files still exit `1`.

Long function and method signatures can be bounded with `--max-sig-chars <N>`
(positive integer). Omission disables truncation, preserving existing output.
When a signature exceeds `N`, its parameter list is truncated to
`... [<count> params]`, then `...`, then `()` while preserving the `def` /
`async def` prefix, symbol name, return annotation, and line ranges. Class
signatures are never truncated.

Text output starts with `<path> (<line_count> lines)`, followed by
`L<start>-<end> <signature>` lines indented two spaces for top-level symbols
and four spaces for methods. Decorated symbols start at their first decorator
line. JSON output is one object with `path`, `line_count`, and `symbols`; each
symbol has `kind` (`class`, `method`, or `function`), `name`, `signature`,
`line_start`, `line_end`, `is_async`, `decorators`, and `parent_class`.

Errors exit with code 1 and empty stdout: missing files print
`Error: file not found: <file>` to stderr, unreadable/undecodable files print
`Error: cannot read <file>: <reason>`, and syntax errors print
`Error: cannot parse <file>: <reason>`.

### Searching Symbols

```bash
# Implicitly resolve, refresh, and search the current workspace
code-indexer search "function_name"
code-indexer search "class_name"

# Search a specific workspace from another directory
code-indexer search "function_name" --path /path/to/project

# Query explicit codebases (bypasses implicit workspace refresh)
code-indexer search "function_name" --codebase <codebase_id>
code-indexer search "function_name" --all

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
code-indexer get_source function_name --path /path/to/project
code-indexer get_source function_name --codebase <codebase_id>
code-indexer get_source function_name --all
code-indexer get_source function_name --format json
```

### Finding Imports

```bash
code-indexer find-imports pydantic
code-indexer find-imports pydantic --path /path/to/project
code-indexer find-imports pydantic --codebase <codebase_id>
code-indexer find-imports pydantic --all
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

## Agent Skills & Non-MCP Usage

This repository provides dedicated agent skills in the `skills/` directory for AI coding assistants:

1. **MCP Server Integration (`code-indexer-mcp`)**:
   - Location: [`skills/code-indexer-mcp/SKILL.md`](skills/code-indexer-mcp/SKILL.md)
   - Use when an AI agent can connect directly via Model Context Protocol (stdio transport).

2. **CLI & Non-MCP Integration (`code-indexer-cli`)**:
   - Location: [`skills/code-indexer-cli/SKILL.md`](skills/code-indexer-cli/SKILL.md)
   - Dedicated Justfile: [`skills/code-indexer-cli/justfile`](skills/code-indexer-cli/justfile)
   - Use when an AI agent operates via command execution and cannot connect to MCP servers. Utilizes `--format json` outputs for reliable parsing.

#### Non-MCP Quick Start with `just`:
```bash
# Outline a file before reading targeted slices
just -f skills/code-indexer-cli/justfile outline file="src/module.py"

# Index a codebase directory
just -f skills/code-indexer-cli/justfile index path="/path/to/project" name="My Project"

# Search symbols across indexed codebases
just -f skills/code-indexer-cli/justfile search pattern="my_func" kind="function"

# Retrieve precise source code implementation
just -f skills/code-indexer-cli/justfile get-source qualified_name="package.module.func"

# Find all occurrences where a module is imported
just -f skills/code-indexer-cli/justfile find-imports module="pydantic"

# Inspect overall index status & database metrics
just -f skills/code-indexer-cli/justfile status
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


