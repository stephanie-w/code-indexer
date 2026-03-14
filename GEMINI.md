# GEMINI Context: Codebase Indexer

This project is a high-performance Python code indexer and search tool. It extracts symbol-level metadata (classes, functions, methods) from Python source code and provides efficient retrieval mechanisms, including a Model Context Protocol (MCP) server for integration with AI agents.

## Project Overview

-   **Core Purpose:** Index Python codebases at the symbol level to enable efficient code exploration by AI agents.
-   **Main Technologies:**
    -   **Python 3.14+:** Uses modern Python features and AST parsing.
    -   **uv:** Package and dependency management.
    -   **Pydantic:** Data modeling and validation.
    -   **Click:** CLI implementation.
    -   **MCP (Model Context Protocol):** Server-side integration for agentic workflows.
    -   **Just:** Task runner for common development operations.
-   **Architecture:**
    -   `cli.py` & `commands/`: CLI entry point and modular command implementations.
    -   `core/`: Core logic for indexing (`indexer.py`), searching (`searcher.py`), and source retrieval (`retriever.py`).
    -   `models/`: Structured data models for `Index`, `FileEntry`, and `Symbol`.
    -   `persistence/`: JSON-based storage for the indexed data.
    -   `server.py`: MCP server implementation.

## Building and Running

The project uses `uv` for all operations.

-   **Setup:** `just init` (syncs dependencies and sets up pre-commit).
-   **Run CLI:** `uv run code-indexer [COMMAND]`
    -   Available commands: `index`, `search`, `get-source`, `status`, `server`.
-   **Run MCP Server:** `uv run code-indexer server`
-   **Tests:** `just test` or `uv run pytest`.
-   **Linting & Formatting:** `just fix` (to apply fixes) or `just check` (to verify).

## Development Conventions

-   **Code Style:** Adheres to Ruff's default formatting and linting rules (configured in `pyproject.toml`).
-   **Type Safety:** Uses `mypy` for static type checking. All public APIs should have type annotations.
-   **Testing:** `pytest` is used for testing. Tests are located in the `tests/` directory. New features or bug fixes should be accompanied by tests.
-   **Layout:** Follows the `src/` layout pattern.
-   **Persistence:** The index is stored as a JSON file, with staleness detected via content hashing (SHA256) and mtime.
-   **Symbol Extraction:** AST parsing is the primary method for extracting symbols. Symbols include functions, classes, and methods, along with their signatures, docstrings, and location metadata.

## Key Files

-   `pyproject.toml`: Project configuration, dependencies, and tool settings.
-   `justfile`: Task runner definitions.
-   `src/code_indexer/core/indexer.py`: Logic for traversing directories and parsing symbols.
-   `src/code_indexer/models/symbol.py`: Definition of the `Symbol` data structure.
-   `src/code_indexer/server.py`: MCP server entry point.
