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


LONG_SOURCE = """\
def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str:
    return "x"
"""


def test_outline_max_sig_chars_truncates_long_function(tmp_path, runner):
    path = _write(tmp_path, "long.py", LONG_SOURCE)

    result = runner.invoke(cli, ["outline", str(path), "--max-sig-chars", "40"])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert result.stdout == (
        f"{path} (2 lines)\n"
        "  L1-2 def long_function(... [4 params]) -> str\n"
    )


def test_outline_max_sig_chars_omitted_is_unchanged(tmp_path, runner):
    path = _write(tmp_path, "long.py", LONG_SOURCE)

    result = runner.invoke(cli, ["outline", str(path)])

    assert result.exit_code == 0, result.output
    assert result.stdout == (
        f"{path} (2 lines)\n"
        "  L1-2 def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str\n"
    )


def test_outline_max_sig_chars_boundary(tmp_path, runner):
    path = _write(tmp_path, "long.py", LONG_SOURCE)
    full = "def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str"

    at_limit = runner.invoke(
        cli, ["outline", str(path), "--max-sig-chars", str(len(full))]
    )
    over_limit = runner.invoke(
        cli, ["outline", str(path), "--max-sig-chars", str(len(full) - 1)]
    )

    assert at_limit.exit_code == 0, at_limit.output
    assert f"L1-2 {full}\n" in at_limit.stdout
    assert over_limit.exit_code == 0, over_limit.output
    assert "L1-2 def long_function(... [4 params]) -> str\n" in over_limit.stdout


def test_outline_max_sig_chars_fallbacks_and_skips(tmp_path, runner):
    source = """\
def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str:
    return "x"

def no_params() -> dict[str, list[int]]:
    return {}

class Empty:
    pass
"""
    path = _write(tmp_path, "fallback.py", source)

    # Preferred candidate is 40 chars; 39 forces the "..." fallback.
    fallback = runner.invoke(
        cli, ["outline", str(path), "--max-sig-chars", "39", "-f", "json"]
    )
    # Skeleton "def long_function() -> str" is 26 chars; 28 forces skeleton.
    skeleton = runner.invoke(
        cli, ["outline", str(path), "--max-sig-chars", "28", "-f", "json"]
    )

    assert fallback.exit_code == 0, fallback.output
    symbols = json.loads(fallback.stdout)["symbols"]
    assert symbols[0]["signature"] == "def long_function(...) -> str"
    assert symbols[1]["signature"] == "def no_params() -> dict[str, list[int]]"
    assert symbols[2]["signature"] == "class Empty"

    assert skeleton.exit_code == 0, skeleton.output
    symbols = json.loads(skeleton.stdout)["symbols"]
    assert symbols[0]["signature"] == "def long_function() -> str"
    assert symbols[1]["signature"] == "def no_params() -> dict[str, list[int]]"
    assert symbols[2]["signature"] == "class Empty"


def test_outline_max_sig_chars_truncates_many_params_to_skeleton(tmp_path, runner):
    path = _write(tmp_path, "long.py", LONG_SOURCE)

    result = runner.invoke(cli, ["outline", str(path), "--max-sig-chars", "1"])

    assert result.exit_code == 0, result.output
    assert result.stdout == (
        f"{path} (2 lines)\n"
        "  L1-2 def long_function() -> str\n"
    )


def test_outline_max_sig_chars_async_and_methods_text(tmp_path, runner):
    source = """\
class Service:
    async def run(self, a: int, b: str, c: float) -> bool:
        return True

async def helper(a: int, b: str, c: float) -> None:
    pass
"""
    path = _write(tmp_path, "async.py", source)

    result = runner.invoke(
        cli, ["outline", str(path), "--max-sig-chars", "40"]
    )

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert result.stdout == (
        f"{path} (6 lines)\n"
        "  L1-3 class Service\n"
        "    L2-3 async def run(... [4 params]) -> bool\n"
        "  L5-6 async def helper(... [3 params]) -> None\n"
    )


def test_outline_max_sig_chars_async_and_methods(tmp_path, runner):
    source = """\
class Service:
    async def run(self, a: int, b: str, c: float) -> bool:
        return True

async def helper(a: int, b: str, c: float) -> None:
    pass
"""
    path = _write(tmp_path, "async.py", source)

    result = runner.invoke(
        cli, ["outline", str(path), "--max-sig-chars", "40", "-f", "json"]
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert set(payload) == {"path", "line_count", "symbols"}
    for symbol in payload["symbols"]:
        assert set(symbol) == {
            "kind",
            "name",
            "signature",
            "line_start",
            "line_end",
            "is_async",
            "decorators",
            "parent_class",
        }
    assert payload["symbols"][0]["kind"] == "class"
    assert payload["symbols"][0]["signature"] == "class Service"
    method = payload["symbols"][1]
    assert method["signature"] == "async def run(... [4 params]) -> bool"
    assert method["name"] == "run"
    assert method["is_async"] is True
    assert method["parent_class"] == "Service"
    assert method["line_start"] == 2
    assert method["line_end"] == 3
    assert payload["symbols"][2]["signature"] == "async def helper(... [3 params]) -> None"


def test_outline_help_documents_max_sig_chars(runner):
    result = runner.invoke(cli, ["outline", "--help"])

    assert result.exit_code == 0, result.output
    assert "--max-sig-chars" in result.output
    assert "truncation" in result.output.lower()


@pytest.mark.parametrize("value", ["0", "-1", "abc", "1.5"])
def test_outline_max_sig_chars_rejects_invalid(tmp_path, runner, value):
    path = _write(tmp_path, "sample.py", "def f():\n    pass\n")

    result = runner.invoke(cli, ["outline", str(path), "--max-sig-chars", value])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Error: Invalid value for '--max-sig-chars'" in result.stderr


def test_outline_docs_document_max_sig_chars():
    readme = Path("README.md").read_text(encoding="utf-8")
    skill = Path("skills/code-indexer-cli/SKILL.md").read_text(encoding="utf-8")

    assert "--max-sig-chars" in readme
    assert "truncat" in readme.lower()
    assert "--max-sig-chars" in skill
    assert "disabled" in (readme + skill).lower()

    assert len(skill.splitlines()) <= 70
    assert len(skill.split()) <= 450


@pytest.mark.parametrize("bad", [0, -5])
def test_build_outline_rejects_non_positive_max_sig_chars(bad):
    from code_indexer.core.outline import build_outline

    with pytest.raises(ValueError):
        build_outline("x.py", "def f(a): pass\n", max_sig_chars=bad)


@pytest.mark.parametrize(
    "path",
    [
        "tests/test_cli.py",
        "src/tests/helpers.py",
        "test/test_x.py",
        "test_foo.py",
        "pkg/foo_test.py",
        "conftest.py",
        "tests\\test_x.py",
    ],
)
def test_is_test_file_classifier_true(path):
    from code_indexer.core.outline import is_test_file

    assert is_test_file(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "src/contest.py",
        "src/latest.py",
        "src/testing/foo.py",
        "src/testsuite/foo.py",
        "src/test.py",
        "",
        "test.py",
        "tests",
    ],
)
def test_is_test_file_classifier_false(path):
    from code_indexer.core.outline import is_test_file

    assert is_test_file(path) is False


def test_outline_scope_all_matches_omitted(tmp_path, runner):
    (tmp_path / "src").mkdir()
    path = _write(tmp_path / "src", "sample.py", LONG_SOURCE)

    omitted = runner.invoke(cli, ["outline", str(path)])
    explicit = runner.invoke(cli, ["outline", str(path), "--scope", "all"])
    omitted_truncated = runner.invoke(
        cli, ["outline", str(path), "--max-sig-chars", "40"]
    )
    explicit_truncated = runner.invoke(
        cli, ["outline", str(path), "--scope", "all", "--max-sig-chars", "40"]
    )

    assert omitted.exit_code == 0, omitted.output
    assert explicit.exit_code == 0, explicit.output
    assert omitted_truncated.exit_code == 0, omitted_truncated.output
    assert explicit_truncated.exit_code == 0, explicit_truncated.output
    assert explicit.stdout == omitted.stdout
    assert explicit_truncated.stdout == omitted_truncated.stdout
    assert explicit.stderr == ""


def test_outline_scope_all_json_matches_omitted(tmp_path, runner):
    (tmp_path / "tests").mkdir()
    path = _write(tmp_path / "tests", "test_sample.py", LONG_SOURCE)

    omitted = runner.invoke(cli, ["outline", str(path), "-f", "json"])
    explicit = runner.invoke(
        cli, ["outline", str(path), "--scope", "all", "-f", "json"]
    )

    assert omitted.exit_code == 0, omitted.output
    assert explicit.exit_code == 0, explicit.output
    assert explicit.stdout == omitted.stdout
    assert json.loads(explicit.stdout)["symbols"]


@pytest.mark.parametrize(
    ("directory", "filename", "scope"),
    [
        ("src", "module.py", "code"),
        ("tests", "test_module.py", "tests"),
    ],
)
@pytest.mark.parametrize("fmt", ["text", "json"])
def test_outline_scope_match_keeps_symbols(
    tmp_path, runner, monkeypatch, directory, filename, scope, fmt
):
    (tmp_path / directory).mkdir()
    _write(tmp_path / directory, filename, SAMPLE_SOURCE)
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        cli,
        ["outline", f"{directory}/{filename}", "--scope", scope, "--format", fmt],
    )

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    if fmt == "json":
        payload = json.loads(result.stdout)
        assert payload["path"] == f"{directory}/{filename}"
        assert payload["line_count"] == 16
        assert payload["symbols"]
    else:
        assert f"{directory}/{filename} (16 lines)\n" in result.stdout
        assert "class Service" in result.stdout


@pytest.mark.parametrize(
    ("directory", "filename", "scope"),
    [
        ("tests", "test_cli.py", "code"),
        ("src", "cli.py", "tests"),
    ],
)
@pytest.mark.parametrize("fmt", ["text", "json"])
def test_outline_scope_mismatch_emits_empty_outline(
    tmp_path, runner, monkeypatch, directory, filename, scope, fmt
):
    (tmp_path / directory).mkdir()
    _write(tmp_path / directory, filename, SAMPLE_SOURCE)
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        cli,
        ["outline", f"{directory}/{filename}", "--scope", scope, "--format", fmt],
    )

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    if fmt == "json":
        assert json.loads(result.stdout) == {
            "path": f"{directory}/{filename}",
            "line_count": 16,
            "symbols": [],
        }
    else:
        assert result.stdout == f"{directory}/{filename} (16 lines)\n"


@pytest.mark.parametrize("scope", ["docs", "", "ALL", "code,tests"])
def test_outline_scope_rejects_invalid(tmp_path, runner, scope):
    path = _write(tmp_path, "sample.py", SAMPLE_SOURCE)

    result = runner.invoke(cli, ["outline", str(path), "--scope", scope])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Error: Invalid value for '--scope'" in result.stderr


@pytest.mark.parametrize(
    ("kind", "scope"),
    [
        ("missing", "code"),
        ("missing", "tests"),
        ("syntax", "code"),
        ("syntax", "tests"),
        ("unreadable", "code"),
        ("unreadable", "tests"),
    ],
)
def test_outline_validation_runs_before_scope_filter(
    tmp_path, runner, monkeypatch, kind, scope
):
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    monkeypatch.chdir(tmp_path)
    if kind == "missing":
        result = runner.invoke(cli, ["outline", "src/missing.py", "--scope", scope])
        assert result.exit_code == 1
        assert result.stdout == ""
        assert result.stderr.strip() == "Error: file not found: src/missing.py"
    elif kind == "syntax":
        _write(tmp_path / "tests", "test_broken.py", "def broken(:\n")
        result = runner.invoke(
            cli, ["outline", "tests/test_broken.py", "--scope", scope]
        )
        assert result.exit_code == 1
        assert result.stdout == ""
        assert result.stderr.startswith("Error: cannot parse tests/test_broken.py:")
    else:
        (tmp_path / "tests" / "test_bad.py").write_bytes(b"\xff\xfe\x00")
        result = runner.invoke(cli, ["outline", "tests/test_bad.py", "--scope", scope])
        assert result.exit_code == 1
        assert result.stdout == ""
        assert result.stderr.startswith("Error: cannot read tests/test_bad.py:")


def test_outline_scope_help_and_docs():
    readme = Path("README.md").read_text(encoding="utf-8")
    skill = Path("skills/code-indexer-cli/SKILL.md").read_text(encoding="utf-8")
    combined = readme + skill

    assert "--scope" in combined
    for value in ("all", "code", "tests"):
        assert value in combined
    assert "mismatch" in combined.lower() or "empty outline" in combined.lower()
    assert "tests/" in combined or "test file" in combined.lower()


def test_outline_help_documents_scope(runner):
    result = runner.invoke(cli, ["outline", "--help"])

    assert result.exit_code == 0, result.output
    assert "--scope" in result.output
    for value in ("all", "code", "tests"):
        assert value in result.output
