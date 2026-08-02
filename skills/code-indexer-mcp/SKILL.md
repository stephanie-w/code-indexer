---
name: code-indexer-mcp
description: Symbol-level Python code exploration and source retrieval using Code Indexer Model Context Protocol (MCP) server.
---

# Code Indexer MCP Skill

This skill provides comprehensive instructions for using the `code-indexer-mcp` server to explore, search, and retrieve Python symbols (classes, functions, methods) across indexed codebases using the Model Context Protocol (MCP).

## 🚀 Server Startup & Transport

The MCP server runs over standard input/output (stdio).

- **Executable command**: `uv run code-indexer server` (or `code-indexer server`)
- **Transport**: `stdio`
- **Server Name**: `code-indexer-mcp`

---

## 🛠️ Available MCP Tools

### 1. `list_codebases`
List all indexed codebases with statistics (file count, symbol count, indexed date, and root path).

- **Parameters**: None
- **Use Case**: Discover available indexed codebases and obtain `codebase_id` values for filtering search operations.

### 2. `search_symbols`
Search for symbol metadata across indexed codebases using pattern matching and criteria filtering.

- **Parameters**:
  - `pattern` (*string*, optional): Substring or pattern to match against symbol names.
  - `kind` (*string*, optional): Filter by symbol kind (`class`, `function`, or `method`).
  - `codebase_id` (*string*, optional): Restrict search to a specific codebase ID.
  - `is_async` (*boolean*, optional): Filter for async functions/methods (`true` or `false`).
  - `is_private` (*boolean*, optional): Filter for private symbols (starting with `_`) (`true` or `false`).
  - `limit` (*integer*, optional, default `50`): Maximum number of results to return (1-1000).
- **Use Case**: Find implementations, locate class definitions, or survey module signatures without loading entire source files.

### 3. `get_symbol_source`
Retrieve the precise implementation source code for a symbol by its qualified name.

- **Parameters**:
  - `qualified_name` (*string*, required): Fully qualified symbol name (e.g., `my_module.MyClass.my_method` or `package.submodule.func`).
  - `codebase_id` (*string*, optional): Specific codebase ID to search within.
- **Use Case**: Inspect complete implementation details of a specific function, class, or method with O(1) byte-offset retrieval.

### 4. `get_codebase_stats`
Get aggregate metrics about the underlying SQLite index database.

- **Parameters**: None
- **Use Case**: Verify index coverage, check symbol distribution by kind, and inspect total table row counts.

---

## 🔄 Recommended Exploration Workflow

When performing code analysis or feature investigation, follow this step-by-step workflow:

```mermaid
flowchart TD
    A[1. Discover Codebases] -->|list_codebases| B(Obtain codebase_id & path)
    B --> C[2. Search Symbols]
    C -->|search_symbols pattern/kind| D(Identify qualified_name)
    D --> E[3. Retrieve Source Code]
    E -->|get_symbol_source| F(Analyze exact implementation)
```

1. **Discover**: Run `list_codebases` to view all available projects and identify target `codebase_id`s.
2. **Search**: Call `search_symbols` with a `pattern` or `kind` filter to locate candidate classes or methods.
3. **Examine**: Pass the matching `qualified_name` to `get_symbol_source` to read the exact implementation snippet.
4. **Verify / Diagnose**: Use `get_codebase_stats` if you suspect missing symbols or an unindexed project directory.

---

## 📋 Example Scenarios & Call Patterns

### Find all classes in a specific codebase
```json
{
  "tool": "search_symbols",
  "arguments": {
    "kind": "class",
    "codebase_id": "<codebase_id>"
  }
}
```

### Search for async helper functions
```json
{
  "tool": "search_symbols",
  "arguments": {
    "pattern": "fetch",
    "kind": "function",
    "is_async": true
  }
}
```

### Get source code of a specific method
```json
{
  "tool": "get_symbol_source",
  "arguments": {
    "qualified_name": "code_indexer.core.indexer.CodeIndexer.index_directory"
  }
}
```

---

## 💡 CLI Indexing Operations

Before querying symbols via MCP, codebases must be indexed into the SQLite database. Use the CLI commands when managing indices:

- **Index a codebase**:
  ```bash
  uv run code-indexer index /path/to/python/project --name "My Project"
  ```
- **Check overall index status**:
  ```bash
  uv run code-indexer status
  ```
- **List codebases via CLI**:
  ```bash
  uv run code-indexer codebases list
  ```
