---
name: code-indexer-cli
description: Compact CLI and Just recipes for outlining, searching, and retrieving Python symbols without MCP.
---

# Code Indexer CLI

Use `uv run code-indexer <command>` or the dedicated recipes:
`just -f skills/code-indexer-cli/justfile <recipe>`.
Pass `--format json` for structured output; `outline` defaults to compact text.

## First Step: Outline Large Files

Before windowed reads of a large file, run `outline` to inspect its structure
statelessly (no index or database required):

```bash
uv run code-indexer outline path/to/file.py
uv run code-indexer outline path/to/file.py --format json
just -f skills/code-indexer-cli/justfile outline file="path/to/file.py"
```

It prints line ranges and signatures for top-level classes, functions, and
direct methods. Use the ranges to pick a focused read or `get_source` slice.

## Commands

| Command | Just recipe | Purpose |
| --- | --- | --- |
| `outline <file> [-f json]` | `outline file=...` | File skeleton with line ranges |
| `index <path> [--name N]` | `index path=... name=...` | Parse and store symbols/imports |
| `codebases list` | `list-codebases` | Show indexed codebases and IDs |
| `codebases info <id>` | `codebase-info codebase_id=...` | Show codebase details |
| `search [pattern]` | `search pattern=... kind=...` | Find symbols across codebases |
| `get_source <qualified_name>` | `get-source qualified_name=...` | Retrieve symbol source |
| `find-imports <module>` | `find-imports module=...` | Trace module imports |
| `status` / `db stats` | `status` / `db-stats` | Inspect index coverage |

Common `search` filters: `--kind class|function|method`, `--codebase <id>`,
`--async` / `--no-async`, `--private` / `--no-private`, `--limit N`.

## Workflow

1. **Outline** the target file to see structure and line ranges.
2. **Read** a targeted slice, or **index** the repository if cross-file search is needed.
3. **List** codebases to obtain `codebase_id`s for indexed queries.
4. **Search** by pattern/kind, then **get_source** the matching `qualified_name`.
5. **Trace** dependencies with **find-imports**.
