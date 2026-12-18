"""Tests for the stateless ``outline`` CLI command."""

import json
from pathlib import Path

from click.testing import CliRunner
import pytest

from code_indexer.cli import cli
import code_indexer.persistence as persistence


SAMPLE_SOURCE = """\
@functools.total_ordering
class Service:
    def __init__(self, config: dict) -> None:
        self.config = config

    @property
    def name(self) -> str:
        return "svc"

    async def run(self, task: str) -> bool:
        return True


@functools.lru_cache(maxsize=8)
async def helper(x: int) -> str:
    return str(x)
"""


@pytest.fixture
def runner():
    return CliRunner()


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_outline_text_output(tmp_path, runner):
    path = _write(tmp_path, "sample.py", SAMPLE_SOURCE)

    result = runner.invoke(cli, ["outline", str(path)])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert "\x1b[" not in result.output
    assert result.stdout == (
        f"{path} (16 lines)\n"
        "  L1-11 class Service\n"
        "    L3-4 def __init__(self, config: dict) -> None\n"
        "    L6-8 def name(self) -> str\n"
        "    L10-11 async def run(self, task: str) -> bool\n"
        "  L14-16 async def helper(x: int) -> str\n"
    )


def test_outline_json_output(tmp_path, runner):
    source = """\
class Service:
    def __init__(self, config: dict) -> None:
        self.config = config

    async def run(self, task: str) -> bool:
        return True

def helper(x: int) -> str:
    return str(x)
"""
    path = _write(tmp_path, "sample.py", source)

    result = runner.invoke(cli, ["outline", str(path), "--format", "json"])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "path": str(path),
        "line_count": 9,
        "symbols": [
            {
                "kind": "class",
                "name": "Service",
                "signature": "class Service",
                "line_start": 1,
                "line_end": 6,
                "is_async": False,
                "decorators": [],
                "parent_class": None,
            },
            {
                "kind": "method",
                "name": "__init__",
                "signature": "def __init__(self, config: dict) -> None",
                "line_start": 2,
                "line_end": 3,
                "is_async": False,
                "decorators": [],
                "parent_class": "Service",
            },
            {
                "kind": "method",
                "name": "run",
                "signature": "async def run(self, task: str) -> bool",
                "line_start": 5,
                "line_end": 6,
                "is_async": True,
                "decorators": [],
                "parent_class": "Service",
            },
            {
                "kind": "function",
                "name": "helper",
                "signature": "def helper(x: int) -> str",
                "line_start": 8,
                "line_end": 9,
                "is_async": False,
                "decorators": [],
                "parent_class": None,
            },
        ],
    }


def test_outline_signatures_and_decorators(tmp_path, runner):
    source = """\
@app.route("/items", methods=["GET"])
@log_call
def find(a, /, b: int = 1, *, c: str = "x", **kwargs) -> list[int]:
    return []

class Box:
    @classmethod
    async def create(cls, value: float = 1.5, *args) -> "Box":
        return cls()
"""
    path = _write(tmp_path, "signatures.py", source)

    result = runner.invoke(cli, ["outline", str(path), "-f", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["line_count"] == 9
    assert payload["symbols"] == [
        {
            "kind": "function",
            "name": "find",
            "signature": (
                "def find(a, /, b: int=1, *, c: str='x', **kwargs) -> list[int]"
            ),
            "line_start": 1,
            "line_end": 4,
            "is_async": False,
            "decorators": [
                "app.route('/items', methods=['GET'])",
                "log_call",
            ],
            "parent_class": None,
        },
        {
            "kind": "class",
            "name": "Box",
            "signature": "class Box",
            "line_start": 6,
            "line_end": 9,
            "is_async": False,
            "decorators": [],
            "parent_class": None,
        },
        {
            "kind": "method",
            "name": "create",
            "signature": "async def create(cls, value: float=1.5, *args) -> 'Box'",
            "line_start": 7,
            "line_end": 9,
            "is_async": True,
            "decorators": ["classmethod"],
            "parent_class": "Box",
        },
    ]


def test_outline_skips_nested_definitions(tmp_path, runner):
    source = """\
class Outer:
    class Inner:
        def inner_method(self) -> None:
            pass

    def outer_method(self) -> None:
        def local_helper() -> int:
            return 1
        return None

def top_level() -> None:
    class LocalClass:
        def local_method(self) -> None:
            pass

    def local_function() -> None:
        pass
"""
    path = _write(tmp_path, "nested.py", source)

    result = runner.invoke(cli, ["outline", str(path), "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert [(s["kind"], s["name"]) for s in payload["symbols"]] == [
        ("class", "Outer"),
        ("method", "outer_method"),
        ("function", "top_level"),
    ]


def test_outline_empty_file(tmp_path, runner):
    path = _write(tmp_path, "empty.py", "")

    text_result = runner.invoke(cli, ["outline", str(path)])
    assert text_result.exit_code == 0
    assert text_result.stdout == f"{path} (0 lines)\n"

    json_result = runner.invoke(cli, ["outline", str(path), "--format", "json"])
    assert json_result.exit_code == 0
    assert json.loads(json_result.stdout) == {
        "path": str(path),
        "line_count": 0,
        "symbols": [],
    }


def test_outline_missing_file(tmp_path, runner):
    missing = tmp_path / "missing.py"

    result = runner.invoke(cli, ["outline", str(missing)])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.strip() == f"Error: file not found: {missing}"


def test_outline_syntax_error(tmp_path, runner):
    path = _write(tmp_path, "broken.py", "def broken(:\n    pass\n")

    result = runner.invoke(cli, ["outline", str(path)])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith(f"Error: cannot parse {path}:")
    assert "Traceback" not in result.output


@pytest.mark.parametrize("kind", ["undecodable", "directory"])
def test_outline_unreadable_target(tmp_path, runner, kind):
    target = tmp_path / kind
    if kind == "undecodable":
        target.write_bytes(b"\xff\xfe\x00")
    else:
        target.mkdir()

    result = runner.invoke(cli, ["outline", str(target)])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith(f"Error: cannot read {target}:")


def test_outline_is_stateless(tmp_path, runner, monkeypatch):
    path = _write(tmp_path, "sample.py", "def f():\n    pass\n")
    cache_home = tmp_path / "cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache_home))

    def _fail(*args, **kwargs):
        raise AssertionError("outline must not use the database")

    monkeypatch.setattr(persistence, "DatabaseManager", _fail)

    result = runner.invoke(cli, ["outline", str(path)])

    assert result.exit_code == 0, result.output
    assert result.stdout == (f"{path} (2 lines)\n  L1-2 def f()\n")
    assert not (cache_home / "code-indexer" / "code-indexer.db").exists()


def test_skill_docs_slim_and_outline_first():
    skill_path = Path("skills/code-indexer-cli/SKILL.md")
    skill = skill_path.read_text(encoding="utf-8")

    assert len(skill.splitlines()) <= 70
    assert len(skill.split()) <= 450
    assert "outline" in skill
    assert "mermaid" not in skill.lower()
    assert "```json" not in skill


def test_skill_justfile_and_readme_document_outline():
    justfile = Path("skills/code-indexer-cli/justfile").read_text(encoding="utf-8")
    readme = Path("README.md").read_text(encoding="utf-8")

    assert 'outline file format="text"' in justfile
    assert "uv run code-indexer outline {{quote(file)}} --format {{quote(format)}}" in justfile
    assert "outline" in readme
    assert "Error: file not found:" in readme
    assert "Error: cannot parse" in readme


def test_outline_unwraps_annotated_metadata():
    from code_indexer.core.outline import build_outline

    source = (
        "from typing import Annotated\n"
        "def cmd(x: Annotated[int | None, Option('--x', help='long help')]=None) -> Annotated[str, 'meta']:\n"
        "    return ''\n"
    )
    outline = build_outline("cli.py", source)
    assert len(outline.symbols) == 1
    assert outline.symbols[0].signature == "def cmd(x: int | None=None) -> str"
