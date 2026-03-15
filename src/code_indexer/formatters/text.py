from typing import Any

from .base import FormatterContext, OutputFormatter


class TextFormatter(OutputFormatter):
    def format(self, context: FormatterContext) -> str:
        data = context.data
        verbose = context.verbose

        if not data:
            return "No data"

        # Handle list of symbols (from search results)
        if isinstance(data, list):
            if not data:
                return "No symbols"

            # Check if it's imports results (has file_path and line_number)
            if (
                data
                and isinstance(data[0], dict)
                and "file_path" in data[0]
                and "line_number" in data[0]
            ):
                if verbose:
                    lines = []
                    for i, imp in enumerate(data, 1):
                        lines.append(f"{i}. {imp['file_path']}:{imp['line_number']}")
                        if imp.get("imported_name"):
                            lines.append(f"   Imported: {imp['imported_name']}")
                        lines.append("")
                    return "\n".join(lines)
                else:
                    return "\n".join(
                        f"{i}. {imp['file_path']}:{imp['line_number']}"
                        for i, imp in enumerate(data, 1)
                    )

            # Check if it's a list of symbol dictionaries
            if data and isinstance(data[0], dict) and "qualified_name" in data[0]:
                if verbose:
                    lines = []
                    for i, symbol in enumerate(data, 1):
                        lines.append(
                            f"{i}. {symbol['qualified_name']} ({symbol['kind']})"
                        )
                        lines.append(
                            f"   Codebase: {symbol.get('codebase_name', symbol['codebase_id'])}"
                        )
                        if symbol.get("signature"):
                            lines.append(f"   Signature: {symbol['signature']}")
                        if symbol.get("summary"):
                            lines.append(f"   Summary: {symbol['summary']}")
                        lines.append("")
                    return "\n".join(lines)
                else:
                    # Simple list
                    return "\n".join(
                        f"{i}. {symbol['qualified_name']} ({symbol['kind']})"
                        for i, symbol in enumerate(data, 1)
                    )

        # Fallback: convert to string
        return str(data)
