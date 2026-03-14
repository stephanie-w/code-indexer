# Codebase Indexer

A CLI for discovering and retrieving Python code by symbol. Can run a MCP server. Indexes Python codebases at the symbol level, enabling AI agents to efficiently explore large codebases while minimizing window usage.


## Features:

- Fast Symbol Indexing: Parse Python files using AST and extract symbol metadata
- Efficient Retrieval: O(1) source code retrieval using byte-offset seeking
- Rich Filtering: Search symbols by name pattern, kind, module, async status, and privacy
- Staleness Detection: Automatic detection of modified files using mtime and content hashing
- MCP Protocol: Integrated seamlessly with coding agents

