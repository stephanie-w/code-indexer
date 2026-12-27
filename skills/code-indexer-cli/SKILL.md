---
name: code-indexer-cli
description: Compact CLI for outlining, searching, and retrieving source symbols without MCP.
---

# Code Indexer CLI

**Rule:** When exploring the codebase, ALWAYS prefer `code-indexer` over `rg`
or full-file `read` to minimize token usage:
- Run `code-indexer outline <file>` BEFORE reading any large source file.
- Run `code-indexer search <pattern>` to locate classes/functions/methods across
  the repository instead of grepping for `def ` / `class `.
- Run `code-indexer get_source <qualified_name>` to fetch a single symbol's
  exact implementation instead of reading surrounding lines.

`search`, `get_source`, and `find-imports` default to the current working
directory and automatically index or incrementally refresh modified files.
Pass `--format json` for structured output; `outline` defaults to compact text.

## First Step: Outline Large Files

Before windowed reads of a large source file, run `outline` to inspect its
structure statelessly (no index or database required):

```bash
code-indexer outline path/to/file
code-indexer outline path/to/file --format json
code-indexer outline path/to/file --max-sig-chars 80
code-indexer outline path/to/file --scope code
code-indexer outline path/to/file --diff HEAD~1
code-indexer outline --diff HEAD~1 --scope code
```

It prints line ranges and signatures for top-level symbols and direct methods.
`--max-sig-chars <N>` bounds long function/method signatures (default disabled).
`--scope [all|code|tests]` (default `all`) filters by test-file path: a scope
mismatch exits `0` with an empty outline (header only in text, `"symbols": []`
in JSON). `--diff <ref>` filters to symbols overlapping changed lines in
`<ref>...HEAD` (keeping enclosing class headers); no matches exit `0` with an
empty outline, and git errors exit `1`. With `--diff <ref>` and no `FILE`, it
auto-discovers changed `.py` files (skipping deleted/non-Python files), applies
`--scope` per file, and prints blank-line separated text (empty when nothing
matches) or a JSON array (`[]` when nothing matches). Omitting both `FILE` and
`--diff` is a usage error (exit `2`); single-file JSON stays one object. Use the
ranges to pick a focused read or `get_source` slice.

## Commands

| Command | Purpose |
| --- | --- |
| `code-indexer outline [file] [-f json] [--max-sig-chars N] [--scope S] [--diff REF]` | File skeleton or changed-file outlines (stateless) |
| `code-indexer search [pattern]` | Find symbols in cwd (auto-indexes/refreshes) |
| `code-indexer get_source <qualified_name>` | Retrieve exact symbol source in cwd |
| `code-indexer find-imports <module>` | Trace module imports in cwd |
| `code-indexer index [path] [--name N]` | Explicitly index a path (optional) |
| `code-indexer status` | Inspect index coverage |

Common `search` filters: `--kind class|function|method`, `--codebase <id>`,
`--async` / `--no-async`, `--private` / `--no-private`, `--limit N`.

## Workflow

1. **Outline** large target files before reading slices of them.
2. **Search** by symbol pattern or `--kind` to locate definitions across the repo.
3. **Retrieve** only the needed symbol via `get_source <qualified_name>`.
4. **Trace** callers/dependencies via `find-imports <module>`.
