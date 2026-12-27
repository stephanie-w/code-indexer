"""Tests for the stateless ``outline`` CLI command."""

import json
from pathlib import Path
import subprocess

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
    assert (
        "uv run code-indexer outline {{quote(file)}} --format {{quote(format)}}"
        in justfile
    )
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
        f"{path} (2 lines)\n  L1-2 def long_function(... [4 params]) -> str\n"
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
    assert result.stdout == (f"{path} (2 lines)\n  L1-2 def long_function() -> str\n")


def test_outline_max_sig_chars_async_and_methods_text(tmp_path, runner):
    source = """\
class Service:
    async def run(self, a: int, b: str, c: float) -> bool:
        return True

async def helper(a: int, b: str, c: float) -> None:
    pass
"""
    path = _write(tmp_path, "async.py", source)

    result = runner.invoke(cli, ["outline", str(path), "--max-sig-chars", "40"])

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
    assert (
        payload["symbols"][2]["signature"] == "async def helper(... [3 params]) -> None"
    )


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

    for doc in (readme, skill):
        assert "--scope" in doc
        for value in ("all", "code", "tests"):
            assert value in doc
        assert "mismatch" in doc.lower() or "empty outline" in doc.lower()
        assert (
            "tests/" in doc or "test-file" in doc.lower() or "test file" in doc.lower()
        )


def test_outline_help_documents_scope(runner):
    result = runner.invoke(cli, ["outline", "--help"])

    assert result.exit_code == 0, result.output
    assert "--scope" in result.output
    for value in ("all", "code", "tests"):
        assert value in result.output


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def _init_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    for name, content in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")
    return repo


def _commit_file(repo: Path, name: str, content: str, message: str = "change") -> None:
    (repo / name).write_text(content, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-qm", message)


@pytest.mark.parametrize(
    ("diff_text", "line_count", "expected"),
    [
        ("@@ -1,2 +1,2 @@\n-x\n+y\n", 10, [(1, 2)]),
        ("@@ -5 +7 @@\n-x\n+y\n", 10, [(7, 7)]),
        ("@@ -4,1 +4,0 @@\n-x\n", 10, [(4, 4)]),
        ("@@ -1,1 +12,0 @@\n-x\n", 10, [(10, 10)]),
        ("@@ -1 +1,5 @@\n", 3, [(1, 3)]),
        ("@@ -1 +0,0 @@\n", 0, []),
        ("not a hunk\n@@ broken @@\n", 10, []),
    ],
)
def test_parse_diff_changed_ranges_hunks(diff_text, line_count, expected):
    from code_indexer.core.outline import parse_diff_changed_ranges

    assert parse_diff_changed_ranges(diff_text, line_count) == expected


def test_filter_outline_by_changed_lines_overlap_boundaries():
    from code_indexer.core.outline import build_outline, filter_outline_by_changed_lines

    source = "def first():\n    pass\n\ndef second():\n    pass\n"
    outline = build_outline("sample.py", source)

    assert [s.name for s in filter_outline_by_changed_lines(outline, []).symbols] == []
    assert [
        s.name for s in filter_outline_by_changed_lines(outline, [(1, 1)]).symbols
    ] == ["first"]
    assert [
        s.name for s in filter_outline_by_changed_lines(outline, [(2, 2)]).symbols
    ] == ["first"]
    assert [
        s.name for s in filter_outline_by_changed_lines(outline, [(2, 3)]).symbols
    ] == ["first"]
    assert [
        s.name for s in filter_outline_by_changed_lines(outline, [(2, 4)]).symbols
    ] == ["first", "second"]
    assert [
        s.name for s in filter_outline_by_changed_lines(outline, [(4, 4)]).symbols
    ] == ["second"]
    assert [
        s.name for s in filter_outline_by_changed_lines(outline, [(6, 6)]).symbols
    ] == []


def test_filter_outline_preserves_enclosing_class_and_class_body_changes():
    from code_indexer.core.outline import build_outline, filter_outline_by_changed_lines

    source = """\
class Service:
    def first(self):
        return 1

    def second(self):
        return 2

    def third(self):
        return 3

    attr = 4
"""
    outline = build_outline("sample.py", source)

    method_match = filter_outline_by_changed_lines(outline, [(5, 5)])
    assert [
        (s.kind, s.name, s.line_start, s.line_end) for s in method_match.symbols
    ] == [
        ("class", "Service", 1, 11),
        ("method", "second", 5, 6),
    ]
    assert method_match.path == "sample.py"
    assert method_match.line_count == 11

    body_match = filter_outline_by_changed_lines(outline, [(11, 11)])
    assert [(s.kind, s.name) for s in body_match.symbols] == [("class", "Service")]


def test_filter_outline_preserves_only_actual_enclosing_class_with_duplicate_names():
    from code_indexer.core.outline import build_outline, filter_outline_by_changed_lines

    source = """\
class Service:
    def first(self):
        return 1

class Other:
    def unrelated(self):
        return 2

class Service:
    def changed(self):
        return 3

    def sibling(self):
        return 4
"""
    outline = build_outline("sample.py", source)
    filtered = filter_outline_by_changed_lines(outline, [(10, 10)])

    assert [(s.kind, s.name, s.line_start, s.line_end) for s in filtered.symbols] == [
        ("class", "Service", 9, 14),
        ("method", "changed", 10, 11),
    ]


def test_outline_without_diff_never_invokes_git(tmp_path, runner, monkeypatch):
    path = _write(tmp_path, "outside.py", "def f():\n    pass\n")

    def _fail(*args, **kwargs):
        raise AssertionError("outline without --diff must not invoke git")

    monkeypatch.setattr("code_indexer.commands.outline.subprocess.run", _fail)

    result = runner.invoke(cli, ["outline", str(path)])

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{path} (2 lines)\n  L1-2 def f()\n"


def test_outline_diff_filters_changed_symbols_and_preserves_class(tmp_path, runner):
    base = """\
class Service:
    def keep(self):
        return 1

    def changed(self):
        return 2

    def also_keep(self):
        return 3

def untouched():
    return 4

def top_changed():
    return 5
"""
    changed = base.replace("return 2", "return 20").replace("return 5", "return 50")
    repo = _init_repo(tmp_path, {"app.py": base})
    _commit_file(repo, "app.py", changed)
    path = repo / "app.py"

    result = runner.invoke(
        cli, ["outline", str(path), "--diff", "HEAD~1", "--format", "json"]
    )

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["path"] == str(path)
    assert payload["line_count"] == 15
    assert [
        (s["kind"], s["name"], s["line_start"], s["line_end"])
        for s in payload["symbols"]
    ] == [
        ("class", "Service", 1, 9),
        ("method", "changed", 5, 6),
        ("function", "top_changed", 14, 15),
    ]


def test_outline_diff_retains_symbol_for_deletion_only_hunk(tmp_path, runner):
    base = """\
def keep():
    return 1

def deleted():
    value = 1
    return value

def tail():
    return 3
"""
    changed = base.replace("    value = 1\n", "")
    repo = _init_repo(tmp_path, {"app.py": base})
    _commit_file(repo, "app.py", changed)

    result = runner.invoke(
        cli, ["outline", str(repo / "app.py"), "--diff", "HEAD~1", "-f", "json"]
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert [s["name"] for s in payload["symbols"]] == ["deleted"]


@pytest.mark.parametrize("fmt", ["text", "json"])
def test_outline_diff_unchanged_file_emits_empty_outline(tmp_path, runner, fmt):
    app = "def keep():\n    return 1\n"
    repo = _init_repo(tmp_path, {"app.py": app, "other.py": "x = 1\n"})
    _commit_file(repo, "other.py", "x = 2\n")
    path = repo / "app.py"

    result = runner.invoke(cli, ["outline", str(path), "--diff", "HEAD~1", "-f", fmt])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    if fmt == "json":
        assert json.loads(result.stdout) == {
            "path": str(path),
            "line_count": 2,
            "symbols": [],
        }
    else:
        assert result.stdout == f"{path} (2 lines)\n"


def test_outline_diff_composes_with_scope_and_max_sig_chars(tmp_path, runner):
    repo = _init_repo(
        tmp_path,
        {
            "tests/test_app.py": (
                "def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str:\n"
                "    return 'a'\n"
            )
        },
    )
    _commit_file(
        repo,
        "tests/test_app.py",
        (
            "def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str:\n"
            "    return 'b'\n"
        ),
    )
    path = repo / "tests/test_app.py"

    truncated = runner.invoke(
        cli,
        [
            "outline",
            str(path),
            "--diff",
            "HEAD~1",
            "--max-sig-chars",
            "40",
            "-f",
            "json",
        ],
    )
    scoped_out = runner.invoke(
        cli,
        ["outline", str(path), "--diff", "HEAD~1", "--scope", "code"],
    )

    assert truncated.exit_code == 0, truncated.output
    symbols = json.loads(truncated.stdout)["symbols"]
    assert [s["name"] for s in symbols] == ["long_function"]
    assert symbols[0]["signature"] == "def long_function(... [4 params]) -> str"

    assert scoped_out.exit_code == 0, scoped_out.output
    assert scoped_out.stderr == ""
    assert scoped_out.stdout == f"{path} (2 lines)\n"


@pytest.mark.parametrize("case", ["invalid_ref", "not_git", "missing_head"])
def test_outline_diff_git_errors_exit_nonzero(tmp_path, runner, case):
    if case == "not_git":
        path = _write(tmp_path, "app.py", "def f():\n    pass\n")
        ref = "HEAD"
    else:
        repo = _init_repo(tmp_path, {"app.py": "def f():\n    pass\n"})
        path = repo / "app.py"
        if case == "invalid_ref":
            ref = "does-not-exist"
        else:
            _git(repo, "update-ref", "-d", "HEAD")
            ref = "HEAD~1"

    result = runner.invoke(cli, ["outline", str(path), "--diff", ref])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error:")


def test_outline_diff_unavailable_git_is_reported(tmp_path, runner, monkeypatch):
    path = _write(tmp_path, "app.py", "def f():\n    pass\n")

    def _missing_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr("code_indexer.commands.outline.subprocess.run", _missing_git)

    result = runner.invoke(cli, ["outline", str(path), "--diff", "HEAD~1"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error:")


def test_outline_diff_target_outside_repository_is_reported(tmp_path, runner):
    _init_repo(tmp_path, {"app.py": "def f():\n    pass\n"})
    outside = _write(tmp_path, "outside.py", "def g():\n    pass\n")

    result = runner.invoke(cli, ["outline", str(outside), "--diff", "HEAD"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error:")


def test_outline_diff_help_and_docs(runner):
    result = runner.invoke(cli, ["outline", "--help"])
    readme = Path("README.md").read_text(encoding="utf-8")
    skill = Path("skills/code-indexer-cli/SKILL.md").read_text(encoding="utf-8")

    assert result.exit_code == 0, result.output
    assert "--diff" in result.output
    assert "<ref>...HEAD" in result.output
    assert "--diff <ref>" in readme
    assert "--diff" in skill


def test_outline_diff_rejects_empty_ref_cleanly(tmp_path, runner):
    repo = _init_repo(tmp_path, {"app.py": "def f():\n    pass\n"})

    result = runner.invoke(cli, ["outline", str(repo / "app.py"), "--diff", ""])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error:")


def test_outline_missing_file_and_diff_is_usage_error(runner):
    result = runner.invoke(cli, ["outline"])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Usage:" in result.stderr
    assert "FILE is required unless --diff <ref> is provided" in result.stderr
    assert isinstance(result.exception, SystemExit)


def test_outline_diff_autodiscovery_text_and_skips(tmp_path, runner, monkeypatch):
    alpha_base = """\
class Service:
    def keep(self):
        return 1

    def changed(self):
        return 2

def untouched():
    return 3
"""
    alpha_changed = alpha_base.replace("return 2", "return 20")
    repo = _init_repo(
        tmp_path,
        {
            "alpha.py": alpha_base,
            "beta.py": "def only():\n    return 1\n",
            "no_symbols.py": "value = 1\n",
            "notes.md": "old\n",
            "gone.py": "def removed():\n    pass\n",
        },
    )
    base = _git(repo, "rev-parse", "HEAD").strip()
    _commit_file(repo, "alpha.py", alpha_changed)
    _commit_file(
        repo, "beta.py", "def only():\n    return 1\n\ndef added():\n    return 2\n"
    )
    _commit_file(repo, "no_symbols.py", "value = 2\n")
    _commit_file(repo, "notes.md", "new\n")
    _git(repo, "rm", "-q", "gone.py")
    _git(repo, "commit", "-qm", "remove gone")
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, ["outline", "--diff", base])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert result.stdout == (
        "alpha.py (9 lines)\n"
        "  L1-6 class Service\n"
        "    L5-6 def changed(self)\n"
        "\n"
        "beta.py (5 lines)\n"
        "  L4-5 def added()\n"
    )


def test_outline_diff_autodiscovery_scope_and_max_sig_chars(
    tmp_path, runner, monkeypatch
):
    long_sig = (
        "def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str:\n"
        "    return '{}'\n"
    )
    repo = _init_repo(
        tmp_path,
        {
            "src/app.py": long_sig.format("a"),
            "tests/test_app.py": long_sig.format("a"),
            "README.md": "old\n",
        },
    )
    base = _git(repo, "rev-parse", "HEAD").strip()
    _commit_file(repo, "src/app.py", long_sig.format("b"))
    _commit_file(repo, "tests/test_app.py", long_sig.format("b"))
    _commit_file(repo, "README.md", "new\n")
    monkeypatch.chdir(repo)

    code = runner.invoke(
        cli,
        ["outline", "--diff", base, "--scope", "code", "--max-sig-chars", "40"],
    )
    tests = runner.invoke(cli, ["outline", "--diff", base, "--scope", "tests"])

    assert code.exit_code == 0, code.output
    assert code.stderr == ""
    assert code.stdout == (
        "src/app.py (2 lines)\n  L1-2 def long_function(... [4 params]) -> str\n"
    )
    assert tests.exit_code == 0, tests.output
    assert tests.stderr == ""
    assert tests.stdout == (
        "tests/test_app.py (2 lines)\n"
        "  L1-2 def long_function(alpha: int, beta: str, gamma: float, delta: bool) -> str\n"
    )


@pytest.mark.parametrize("fmt", ["text", "json"])
def test_outline_diff_autodiscovery_empty_and_non_symbol_matches(
    tmp_path, runner, monkeypatch, fmt
):
    repo = _init_repo(
        tmp_path,
        {
            "app.py": "def keep():\n    return 1\n",
            "no_symbols.py": "value = 1\n",
            "notes.md": "old\n",
        },
    )
    _commit_file(repo, "no_symbols.py", "value = 2\n")
    _commit_file(repo, "notes.md", "new\n")
    monkeypatch.chdir(repo)

    unchanged = runner.invoke(cli, ["outline", "--diff", "HEAD~1", "--format", fmt])
    no_commit_match = runner.invoke(cli, ["outline", "--diff", "HEAD", "--format", fmt])

    assert unchanged.exit_code == 0, unchanged.output
    assert unchanged.stderr == ""
    if fmt == "json":
        assert json.loads(unchanged.stdout) == []
    else:
        assert unchanged.stdout == ""
    assert no_commit_match.exit_code == 0, no_commit_match.output
    assert no_commit_match.stderr == ""
    if fmt == "json":
        assert json.loads(no_commit_match.stdout) == []
    else:
        assert no_commit_match.stdout == ""


def test_outline_diff_autodiscovery_json_array_and_single_object(
    tmp_path, runner, monkeypatch
):
    repo = _init_repo(
        tmp_path,
        {
            "a.py": "def first():\n    return 1\n",
            "tests/test_a.py": "def test_first():\n    assert True\n",
        },
    )
    base = _git(repo, "rev-parse", "HEAD").strip()
    _commit_file(repo, "a.py", "def first():\n    return 2\n")
    _commit_file(repo, "tests/test_a.py", "def test_first():\n    assert 1\n")
    monkeypatch.chdir(repo)

    multi = runner.invoke(cli, ["outline", "--diff", base, "--format", "json"])
    single = runner.invoke(
        cli,
        ["outline", "a.py", "--diff", base, "--format", "json"],
    )

    assert multi.exit_code == 0, multi.output
    assert multi.stderr == ""
    payload = json.loads(multi.stdout)
    assert isinstance(payload, list)
    assert [item["path"] for item in payload] == ["a.py", "tests/test_a.py"]
    assert [s["name"] for s in payload[0]["symbols"]] == ["first"]
    assert [s["name"] for s in payload[1]["symbols"]] == ["test_first"]

    assert single.exit_code == 0, single.output
    assert single.stderr == ""
    single_payload = json.loads(single.stdout)
    assert isinstance(single_payload, dict)
    assert single_payload["path"] == "a.py"
    assert [s["name"] for s in single_payload["symbols"]] == ["first"]


@pytest.mark.parametrize("ref", ["", "   ", "-HEAD"])
def test_outline_diff_autodiscovery_errors_bad_ref(tmp_path, runner, monkeypatch, ref):
    repo = _init_repo(tmp_path, {"app.py": "def f():\n    pass\n"})
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, ["outline", "--diff", ref])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error:")


@pytest.mark.parametrize(
    "case", ["not_git", "invalid_ref", "missing_head", "git_missing"]
)
def test_outline_diff_autodiscovery_errors(tmp_path, runner, monkeypatch, case):
    if case == "not_git":
        monkeypatch.chdir(tmp_path)
        ref = "HEAD"
    else:
        repo = _init_repo(tmp_path, {"app.py": "def f():\n    pass\n"})
        monkeypatch.chdir(repo)
        ref = "does-not-exist" if case == "invalid_ref" else "HEAD~1"
        if case == "missing_head":
            _git(repo, "update-ref", "-d", "HEAD")
        elif case == "git_missing":

            def _missing_git(*args, **kwargs):
                raise FileNotFoundError("git")

            monkeypatch.setattr(
                "code_indexer.commands.outline.subprocess.run", _missing_git
            )

    result = runner.invoke(cli, ["outline", "--diff", ref])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error:")


def test_outline_diff_autodiscovery_errors_parse_and_read(
    tmp_path, runner, monkeypatch
):
    repo = _init_repo(tmp_path, {"app.py": "def f():\n    pass\n"})
    (repo / "app.py").write_text("def broken(:\n", encoding="utf-8")
    _git(repo, "add", "app.py")
    _git(repo, "commit", "-qm", "break")
    monkeypatch.chdir(repo)

    parse_result = runner.invoke(cli, ["outline", "--diff", "HEAD~1"])
    assert parse_result.exit_code == 1
    assert parse_result.stdout == ""
    assert parse_result.stderr.startswith("Error: cannot parse app.py:")

    (tmp_path / "other").mkdir()
    repo2 = _init_repo(tmp_path / "other", {"app.py": "def f():\n    pass\n"})
    (repo2 / "app.py").write_bytes(b"\xff\xfe\x00")
    _git(repo2, "add", "app.py")
    _git(repo2, "commit", "-qm", "undecodable")
    monkeypatch.chdir(repo2)

    read_result = runner.invoke(cli, ["outline", "--diff", "HEAD~1"])
    assert read_result.exit_code == 1
    assert read_result.stdout == ""
    assert read_result.stderr.startswith("Error: cannot read app.py:")


def test_outline_diff_autodiscovery_skips_symlinks(tmp_path, runner, monkeypatch):
    repo = _init_repo(tmp_path, {"app.py": "def f():\n    return 1\n"})
    outside = tmp_path / "secret.py"
    outside.write_text("def leaked(value='secret'):\n    pass\n", encoding="utf-8")
    (repo / "leak.py").symlink_to(outside)
    _git(repo, "add", "leak.py")
    _git(repo, "commit", "-qm", "add symlink")
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, ["outline", "--diff", "HEAD~1"])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert result.stdout == ""
    assert "leaked" not in result.output


def test_outline_diff_autodiscovery_rejects_oversized_file(
    tmp_path, runner, monkeypatch
):
    repo = _init_repo(tmp_path, {"app.py": "def f():\n    return 1\n"})
    oversized = "# filler\n" * (1024 * 1024 // 9 + 2)
    _commit_file(repo, "big.py", oversized)
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, ["outline", "--diff", "HEAD~1"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error: cannot read big.py: file exceeds ")


def test_outline_diff_autodiscovery_escapes_control_chars_in_paths(
    tmp_path, runner, monkeypatch
):
    repo = _init_repo(tmp_path, {"app.py": "def f():\n    return 1\n"})
    weird = "bad\x1b[2J.py"
    (repo / weird).write_text("def g():\n    return 1\n", encoding="utf-8")
    _git(repo, "add", weird)
    _git(repo, "commit", "-qm", "weird name")
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, ["outline", "--diff", "HEAD~1"])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert "\x1b" not in result.stdout
    assert "bad\\x1b[2J.py" in result.stdout


def test_outline_diff_autodiscovery_scope_skips_unreadable_out_of_scope(
    tmp_path, runner, monkeypatch
):
    repo = _init_repo(tmp_path, {"tests/test_bad.py": "def f():\n    pass\n"})
    (repo / "tests/test_bad.py").write_text("def broken(:\n", encoding="utf-8")
    _git(repo, "add", "tests/test_bad.py")
    _git(repo, "commit", "-qm", "break test")
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, ["outline", "--diff", "HEAD~1", "--scope", "code"])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert result.stdout == ""


def test_outline_help_and_docs_auto_discovery(runner):
    result = runner.invoke(cli, ["outline", "--help"])
    readme = Path("README.md").read_text(encoding="utf-8")
    skill = Path("skills/code-indexer-cli/SKILL.md").read_text(encoding="utf-8")
    combined = readme + skill

    assert result.exit_code == 0, result.output
    assert "optional" in result.output.lower()
    assert "--diff" in result.output
    assert "auto-discover" in combined.lower()
    assert "multi-file" in combined.lower()
    assert "[Outline, ...]" in combined or "JSON array" in combined
    assert len(skill.splitlines()) <= 70
    assert len(skill.split()) <= 450


def test_outline_diff_handles_git_timeout(runner, monkeypatch):
    from code_indexer.commands import outline as outline_cmd

    def _timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(
            cmd=args[0], timeout=outline_cmd._GIT_TIMEOUT_SECONDS
        )

    monkeypatch.setattr(outline_cmd.subprocess, "run", _timeout)

    result = runner.invoke(cli, ["outline", "--diff", "HEAD~1"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error: git command timed out after ")


def test_outline_diff_passes_no_textconv_and_timeout(tmp_path, runner, monkeypatch):
    from code_indexer.commands import outline as outline_cmd

    repo = _init_repo(tmp_path, {"app.py": "def f():\n    return 1\n"})
    _commit_file(repo, "app.py", "def f():\n    return 2\n")
    monkeypatch.chdir(repo)

    real_run = subprocess.run
    recorded: list[tuple[list[str], dict[str, object]]] = []

    def _spy(cmd, *args, **kwargs):
        recorded.append((list(cmd), dict(kwargs)))
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(outline_cmd.subprocess, "run", _spy)

    result = runner.invoke(cli, ["outline", "--diff", "HEAD~1"])

    assert result.exit_code == 0, result.output
    assert recorded
    for cmd, kwargs in recorded:
        assert kwargs.get("timeout") == outline_cmd._GIT_TIMEOUT_SECONDS
        if "diff" in cmd:
            assert "--no-textconv" in cmd
