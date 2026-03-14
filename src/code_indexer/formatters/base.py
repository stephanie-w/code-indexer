from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class FormatterContext:
    data: Any
    verbose: bool


class OutputFormatter(ABC):
    @abstractmethod
    def format(self, context: FormatterContext) -> str:
        """Format data for output."""
        pass

    def escape_ansi(self, text: str) -> str:
        """Remove ANSI escape sequences from text"""
        return ""
