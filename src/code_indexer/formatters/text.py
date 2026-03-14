from typing import Any

from .base import FormatterContext, OutputFormatter


class TextFormatter(OutputFormatter):
    def format(self, context: FormatterContext) -> str:
        return ""
