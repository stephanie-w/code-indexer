import json
from typing import Any

from .base import FormatterContext, OutputFormatter


class JSONFormatter(OutputFormatter):
    def __init__(self, indent: int | None = 2, sort_keys: bool = False) -> None:
        self.indent = indent
        self.sort_keys = sort_keys

    def format(self, context: FormatterContext) -> str:
        """Format the context data into a JSON string."""
        data = context.data
        if hasattr(data, "model_dump"):
            data = data.model_dump()
        elif (
            isinstance(data, list) and len(data) > 0 and hasattr(data[0], "model_dump")
        ):
            data = [item.model_dump() for item in data]

        return json.dumps(
            data, indent=self.indent, sort_keys=self.sort_keys, default=str
        )


class CompactJSONFormatter(JSONFormatter):
    def __init__(self) -> None:
        super().__init__(indent=None, sort_keys=False)
