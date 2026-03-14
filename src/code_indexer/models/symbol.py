from enum import StrEnum

from pydantic import BaseModel, Field


class SymbolKind(StrEnum):
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    VARIABLE = "variable"
    CONSTANT = "constant"
    MODULE = "module"


class ParameterInfo(BaseModel):
    kind: SymbolKind
    name: str
    default: str | None
    required: bool
    annotation: str | None


class Symbol(BaseModel):
    qualified_name: str
    name: str
    kind: SymbolKind
    signature: str
    return_annotation: str
    is_async: bool
    is_private: bool
    parent_class: str | None
    base_classes: list[str]
    summary: str
    docstring: str
    parameters: list[ParameterInfo]
    decorators: list[str]
    file_path: str
    byte_start: int
    byte_end: int
    line_end: int
    content_hash: str
