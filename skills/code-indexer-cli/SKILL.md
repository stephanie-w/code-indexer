---
name: code-indexer-cli
description: Symbol-level Python code exploration, search, import tracing, and source retrieval via command-line interface (CLI) or Just recipes when MCP servers are unavailable.
---

# Code Indexer CLI Skill (Non-MCP Environments)

This skill provides comprehensive instructions for AI agents and LLMs to explore, index, search, and retrieve Python symbol metadata and source code using the `code-indexer` CLI tools or dedicated `just` recipes when MCP server integration is unavailable.

---

## 🛠️ Execution Interfaces

Commands can be invoked directly via `uv run code-indexer` or through the dedicated `justfile` located at `skills/code-indexer-cli/justfile`.

> [!TIP]
> Always pass `--format json` (or use the default `format="json"` in `just` recipes) to receive structured, machine-readable JSON responses.

---

## 📋 Available Commands & Just Recipes

### 1. Index a Codebase
Parse AST symbols and imports from a Python project and record them in the global SQLite index.

- **CLI Command**:
  ```bash
  uv run code-indexer index /path/to/project --name "My Project" --format json
  ```
- **Just Recipe**:
  ```bash
  just -f skills/code-indexer-cli/justfile index path="/path/to/project" name="My Project"
  ```

### 2. List Indexed Codebases
Retrieve all indexed codebases, including their unique `codebase_id`, filesystem root path, file count, and symbol count.

- **CLI Command**:
  ```bash
  uv run code-indexer codebases list --format json
  ```
- **Just Recipe**:
  ```bash
  just -f skills/code-indexer-cli/justfile list-codebases
  ```

### 3. Search Symbols
Search for classes, functions, or methods across indexed codebases using pattern matching and optional filters.

- **CLI Command**:
  ```bash
  uv run code-indexer search "pattern" --kind class --codebase "<codebase_id>" --limit 50 --format json
  ```
- **Just Recipe**:
  ```bash
  just -f skills/code-indexer-cli/justfile search pattern="pattern" kind="class" codebase="<codebase_id>" limit="50"
  ```
- **Parameters**:
  - `pattern`: Substring match for symbol name or qualified name.
  - `kind`: Filter by symbol kind (`class`, `function`, or `method`).
  - `codebase` / `codebase_ids`: Restrict search to specific codebase ID(s).
  - `--async` / `--no-async`: Filter async functions/methods.
  - `--private` / `--no-private`: Filter private symbols starting with `_`.
  - `limit`: Maximum results to return (default 50, use 0 for unlimited).

### 4. Retrieve Symbol Source Code
Retrieve the exact source implementation snippet of a symbol using its fully qualified name.

- **CLI Command**:
  ```bash
  uv run code-indexer get_source "package.module.ClassName.method_name" --format json
  ```
- **Just Recipe**:
  ```bash
  just -f skills/code-indexer-cli/justfile get-source qualified_name="package.module.ClassName.method_name"
  ```

### 5. Find Module Imports
Locate all occurrences where a specific module or package is imported across indexed codebases.

- **CLI Command**:
  ```bash
  uv run code-indexer find-imports "module_name" --codebase "<codebase_id>" --format json
  ```
- **Just Recipe**:
  ```bash
  just -f skills/code-indexer-cli/justfile find-imports module="module_name" codebase="<codebase_id>"
  ```

### 6. Status and Database Statistics
Inspect global index coverage, total files, total symbols, and table breakdown.

- **CLI Command**:
  ```bash
  uv run code-indexer status --format json
  uv run code-indexer db stats --format json
  ```
- **Just Recipe**:
  ```bash
  just -f skills/code-indexer-cli/justfile status
  just -f skills/code-indexer-cli/justfile db-stats
  ```

---

## 🔄 Recommended Exploration Workflow

When investigating an unfamiliar codebase without MCP server access, follow this structured workflow:

```mermaid
flowchart TD
    A[1. Index Target Directory] -->|index| B(Store symbols in SQLite database)
    B --> C[2. List Codebases]
    C -->|list-codebases| D(Identify target codebase_id)
    D --> E[3. Search Symbols]
    E -->|search| F(Locate qualified_name & metadata)
    F --> G[4. Retrieve Source Code]
    G -->|get-source| H(Analyze exact implementation snippet)
    D --> I[5. Find Imports]
    I -->|find-imports| J(Trace dependencies & usages)
```

1. **Index**: Run `index` on the repository path if it has not been indexed yet.
2. **Discover**: Call `list-codebases` to inspect registered projects and retrieve `codebase_id`s.
3. **Search**: Run `search` with `pattern` or `kind` filters to locate target classes, functions, or methods.
4. **Inspect Source**: Call `get-source` with the matching `qualified_name` to read exact Python code.
5. **Trace Usage**: Call `find-imports` with a module name to see where and how modules are imported.

---

## 💡 JSON Output Schema Examples

### `codebases list` Output Example
```json
[
  {
    "id": "cb_12345678",
    "name": "My Project",
    "path": "/absolute/path/to/project",
    "file_count": 42,
    "symbol_count": 350,
    "indexed_at": "2026-08-02T20:00:00Z"
  }
]
```

### `search` Output Example
```json
{
  "results": [
    {
      "codebase_id": "cb_12345678",
      "file_path": "src/module/service.py",
      "name": "process_data",
      "qualified_name": "src.module.service.process_data",
      "kind": "function",
      "is_async": true,
      "is_private": false,
      "line_number": 45,
      "end_line_number": 60,
      "docstring": "Process input payload asynchronously."
    }
  ],
  "total": 1,
  "limit": 50
}
```

### `get_source` Output Example
```json
{
  "symbol": {
    "qualified_name": "src.module.service.process_data",
    "kind": "function",
    "file_path": "src/module/service.py"
  },
  "source": "async def process_data(payload: dict) -> bool:\n    \"\"\"Process input payload asynchronously.\"\"\"\n    return True\n",
  "codebase": {
    "id": "cb_12345678",
    "path": "/absolute/path/to/project"
  }
}
```
