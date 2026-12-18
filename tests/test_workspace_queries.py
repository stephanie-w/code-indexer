"""CLI tests for implicit workspace refresh and explicit selection overrides."""

import os
from pathlib import Path
import subprocess

from click.testing import CliRunner
import pytest

from code_indexer.cli import cli
from code_indexer.core import indexer as core_indexer
from code_indexer.persistence import DatabaseManager


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture(autouse=True)
def isolated_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-cache"))


def make_repo(
    path: Path,
    files: dict[str, str] | None = None,
    *,
    git: bool = True,
) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    if git:
        subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    for relative_path, content in (files or {}).items():
        file_path = path / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
    return path


def commit_all(repo: Path, message: str) -> None:
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-q",
            "-m",
            message,
        ],
        cwd=repo,
        check=True,
    )


def codebase_paths() -> set[Path]:
    return {Path(cb["path"]) for cb in DatabaseManager().list_codebases()}


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["search", "needle_symbol"], "needle_symbol"),
        (["get_source", "app.needle_symbol"], "def needle_symbol"),
        (["find-imports", "needle_import_pkg"], "app.py"),
    ],
    ids=["search", "get_source", "find-imports"],
)
def test_first_implicit_use_registers_and_indexes_repo(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    expected: str,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {
            "app.py": (
                "import needle_import_pkg\n\ndef needle_symbol():\n    return 42\n"
            )
        },
    )
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, args)

    assert result.exit_code == 0, result.output
    assert expected in result.output
    assert codebase_paths() == {repo.resolve()}


def test_incremental_refresh_observes_new_symbol(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def initial_symbol():\n    return 1\n"},
    )
    monkeypatch.chdir(repo)

    first = runner.invoke(cli, ["search", "initial_symbol"])
    assert first.exit_code == 0, first.output
    assert "initial_symbol" in first.output

    app_py = repo / "app.py"
    app_py.write_text(
        app_py.read_text(encoding="utf-8")
        + "\ndef refreshed_symbol():\n    return 2\n",
        encoding="utf-8",
    )

    second = runner.invoke(cli, ["search", "refreshed_symbol"])

    assert second.exit_code == 0, second.output
    assert "refreshed_symbol" in second.output


def test_incremental_refresh_detects_same_size_same_mtime_edit(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def old_symbol():\n    return 1\n"},
    )
    app_py = repo / "app.py"
    original_stat = app_py.stat()
    monkeypatch.chdir(repo)
    first = runner.invoke(cli, ["search", "old_symbol"])
    assert first.exit_code == 0, first.output

    app_py.write_text("def new_symbol():\n    return 1\n", encoding="utf-8")
    os.utime(
        app_py,
        ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns),
    )

    second = runner.invoke(cli, ["search", "new_symbol"])

    assert second.exit_code == 0, second.output
    assert "new_symbol" in second.output
    assert "old_symbol" not in second.output


def test_unchanged_workspace_does_not_reindex(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def stable_symbol():\n    return 1\n"},
    )
    monkeypatch.chdir(repo)
    first = runner.invoke(cli, ["search", "stable_symbol"])
    assert first.exit_code == 0, first.output

    def fail_index(*args: object, **kwargs: object) -> None:
        raise AssertionError("unchanged workspace should not be re-indexed")

    monkeypatch.setattr(core_indexer, "index_directory", fail_index)
    second = runner.invoke(cli, ["search", "stable_symbol"])

    assert second.exit_code == 0, second.output
    assert "stable_symbol" in second.output


def test_incremental_refresh_observes_deleted_file(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def vanishing_symbol():\n    return 1\n"},
    )
    monkeypatch.chdir(repo)
    first = runner.invoke(cli, ["search", "vanishing_symbol"])
    assert first.exit_code == 0, first.output
    assert "vanishing_symbol" in first.output

    (repo / "app.py").unlink()
    second = runner.invoke(cli, ["search", "vanishing_symbol"])

    assert second.exit_code == 0, second.output
    assert "No symbols found." in second.output
    assert "vanishing_symbol" not in second.output


def test_implicit_refresh_respects_gitignore_and_cache_dirs(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {
            ".gitignore": "ignored.py\n",
            "ignored.py": "def ignored_symbol():\n    return 1\n",
            ".venv/lib/venv_mod.py": "def venv_symbol():\n    return 1\n",
            "main.py": "def visible_symbol():\n    return 1\n",
        },
    )
    monkeypatch.chdir(repo)

    visible = runner.invoke(cli, ["search", "visible_symbol"])
    assert visible.exit_code == 0, visible.output
    assert "visible_symbol" in visible.output

    for symbol in ("ignored_symbol", "venv_symbol"):
        result = runner.invoke(cli, ["search", symbol])
        assert result.exit_code == 0, result.output
        assert symbol not in result.output
        assert "No symbols found." in result.output


def test_explicit_codebase_bypasses_current_workspace(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_a = make_repo(
        tmp_path / "repo-a",
        {"a.py": "def a_symbol():\n    return 1\n"},
    )
    repo_b = make_repo(
        tmp_path / "repo-b",
        {"b.py": "def b_symbol():\n    return 1\n"},
    )
    assert runner.invoke(cli, ["index", str(repo_a)]).exit_code == 0
    assert runner.invoke(cli, ["index", str(repo_b)]).exit_code == 0

    db = DatabaseManager()
    codebases = {Path(cb["path"]): cb for cb in db.list_codebases()}
    id_a = codebases[repo_a.resolve()]["id"]
    id_b = codebases[repo_b.resolve()]["id"]
    indexed_at_a = codebases[repo_a.resolve()]["indexed_at"]

    with open(repo_a / "a.py", "a", encoding="utf-8") as handle:
        handle.write("\ndef a_new_symbol():\n    return 2\n")

    monkeypatch.chdir(repo_a)
    result = runner.invoke(cli, ["search", "b_symbol", "--codebase", id_b])

    assert result.exit_code == 0, result.output
    assert "b_symbol" in result.output
    assert db.search_symbols(pattern="a_new_symbol", codebase_ids=[id_a]) == []
    updated = {Path(cb["path"]): cb for cb in db.list_codebases()}
    assert set(updated) == {repo_a.resolve(), repo_b.resolve()}
    assert updated[repo_a.resolve()]["indexed_at"] == indexed_at_a

    unindexed = make_repo(
        tmp_path / "repo-c",
        {"c.py": "def c_symbol():\n    return 1\n"},
    )
    monkeypatch.chdir(unindexed)
    explicit = runner.invoke(cli, ["search", "b_symbol", "--codebase", id_b])
    assert explicit.exit_code == 0, explicit.output
    assert codebase_paths() == {repo_a.resolve(), repo_b.resolve()}


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["search", "unlisted_needle", "--all"], "No symbols found."),
        (["get_source", "unlisted_needle", "--all"], "Symbol not found"),
        (["find-imports", "unlisted_mod", "--all"], "No imports found"),
    ],
    ids=["search", "get_source", "find-imports"],
)
def test_all_bypasses_unindexed_workspace(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    expected: str,
) -> None:
    indexed_repo = make_repo(
        tmp_path / "indexed",
        {
            "existing.py": (
                "import existing_mod\n\ndef existing_symbol():\n    return 1\n"
            )
        },
    )
    monkeypatch.chdir(indexed_repo)
    assert runner.invoke(cli, ["search", "existing_symbol"]).exit_code == 0

    temp_repo = make_repo(
        tmp_path / "unlisted",
        {"new.py": ("import unlisted_mod\n\ndef unlisted_needle():\n    return 1\n")},
    )
    monkeypatch.chdir(temp_repo)

    result = runner.invoke(cli, args)

    assert result.exit_code == 0, result.output
    assert expected in result.output
    assert codebase_paths() == {indexed_repo.resolve()}


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["search", "path_needle", "--path"], "path_needle"),
        (["get_source", "app.path_needle", "--path"], "def path_needle"),
        (["find-imports", "path_import_mod", "--path"], "app.py"),
    ],
    ids=["search", "get_source", "find-imports"],
)
def test_path_option_targets_workspace_from_elsewhere(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    expected: str,
) -> None:
    repo = make_repo(
        tmp_path / "target",
        {"app.py": ("import path_import_mod\n\ndef path_needle():\n    return 1\n")},
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.chdir(outside)

    result = runner.invoke(cli, [*args, str(repo)])

    assert result.exit_code == 0, result.output
    assert expected in result.output
    assert codebase_paths() == {repo.resolve()}


def test_nested_directory_resolves_to_git_top_level(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def top_level_symbol():\n    return 1\n"},
    )
    nested = repo / "packages" / "deep"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)

    result = runner.invoke(cli, ["search", "top_level_symbol"])

    assert result.exit_code == 0, result.output
    assert "top_level_symbol" in result.output
    assert codebase_paths() == {repo.resolve()}


def test_linked_worktree_is_distinct_from_primary_checkout(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary = make_repo(
        tmp_path / "primary",
        {"base.py": "def base_symbol():\n    return 1\n"},
    )
    commit_all(primary, "initial")
    worktree = tmp_path / "linked-worktree"
    subprocess.run(
        [
            "git",
            "worktree",
            "add",
            "-q",
            "-b",
            "linked-worktree-branch",
            str(worktree),
        ],
        cwd=primary,
        check=True,
    )

    (primary / "primary_only.py").write_text(
        "def primary_only_symbol():\n    return 1\n", encoding="utf-8"
    )
    (worktree / "worktree_only.py").write_text(
        "def worktree_only_symbol():\n    return 1\n", encoding="utf-8"
    )
    primary_nested = primary / "pkg" / "deep"
    worktree_nested = worktree / "pkg" / "deep"
    primary_nested.mkdir(parents=True)
    worktree_nested.mkdir(parents=True)

    monkeypatch.chdir(primary_nested)
    primary_result = runner.invoke(cli, ["search", "primary_only_symbol"])
    assert primary_result.exit_code == 0, primary_result.output
    assert "primary_only_symbol" in primary_result.output

    monkeypatch.chdir(worktree_nested)
    worktree_result = runner.invoke(cli, ["search", "worktree_only_symbol"])
    assert worktree_result.exit_code == 0, worktree_result.output
    assert "worktree_only_symbol" in worktree_result.output

    assert codebase_paths() == {primary.resolve(), worktree.resolve()}

    cross_result = runner.invoke(cli, ["search", "primary_only_symbol"])
    assert cross_result.exit_code == 0, cross_result.output
    assert "No symbols found." in cross_result.output


@pytest.mark.parametrize(
    ("command_args", "conflict_args"),
    [
        (["search", "needle"], ["--codebase", "missing-id"]),
        (["search", "needle"], ["--all"]),
        (["get_source", "app.needle"], ["--codebase", "missing-id"]),
        (["get_source", "app.needle"], ["--all"]),
        (["find-imports", "os"], ["--codebase", "missing-id"]),
        (["find-imports", "os"], ["--all"]),
    ],
    ids=[
        "search-codebase",
        "search-all",
        "get_source-codebase",
        "get_source-all",
        "find-imports-codebase",
        "find-imports-all",
    ],
)
def test_path_conflicts_with_explicit_selectors(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    command_args: list[str],
    conflict_args: list[str],
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def needle():\n    return 1\n"},
    )
    monkeypatch.chdir(repo)

    result = runner.invoke(
        cli,
        [*command_args, "--path", str(repo), *conflict_args],
    )

    assert result.exit_code != 0
    assert "--path" in result.output
    assert "combined" in result.output
    assert DatabaseManager().list_codebases() == []


def test_missing_path_is_rejected_without_indexing(
    tmp_path: Path,
    runner: CliRunner,
) -> None:
    missing = tmp_path / "does-not-exist"

    result = runner.invoke(cli, ["search", "needle", "--path", str(missing)])

    assert result.exit_code != 0
    assert DatabaseManager().list_codebases() == []


def test_failed_first_refresh_does_not_register_workspace(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def needle():\n    return 1\n"},
    )
    monkeypatch.chdir(repo)

    def fail_apply(*args: object, **kwargs: object) -> None:
        raise RuntimeError("synthetic apply failure")

    monkeypatch.setattr(DatabaseManager, "apply_file_changes", fail_apply)
    result = runner.invoke(cli, ["search", "needle"])

    assert result.exit_code != 0
    assert "synthetic apply failure" in result.output
    assert DatabaseManager().list_codebases() == []


def test_implicit_refresh_skips_symlinks_outside_workspace(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"visible.py": "def visible_symbol():\n    return 1\n"},
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.py"
    secret.write_text("def private_symbol():\n    return 1\n", encoding="utf-8")
    (repo / "leak.py").symlink_to(secret)
    monkeypatch.chdir(repo)

    result = runner.invoke(cli, ["search", "private_symbol"])

    assert result.exit_code == 0, result.output
    assert "private_symbol" not in result.output
    assert "No symbols found." in result.output


def test_implicit_refresh_skips_oversized_python_files(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {
            "small.py": "def small_symbol():\n    return 1\n",
            "huge.py": "def huge_symbol():\n    return 1\n" + ("# pad\n" * 20),
        },
    )
    monkeypatch.chdir(repo)
    monkeypatch.setattr(core_indexer, "MAX_INDEXABLE_FILE_SIZE_BYTES", 64)

    oversized = runner.invoke(cli, ["search", "huge_symbol"])
    assert oversized.exit_code == 0, oversized.output
    assert "huge_symbol" not in oversized.output
    assert "No symbols found." in oversized.output

    normal = runner.invoke(cli, ["search", "small_symbol"])
    assert normal.exit_code == 0, normal.output
    assert "small_symbol" in normal.output


def test_compute_file_hash_streams_in_chunks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample = tmp_path / "sample.py"
    sample.write_bytes(b"abc")

    def fail_read_bytes(self: Path) -> bytes:
        raise AssertionError("compute_file_hash should not read the whole file")

    monkeypatch.setattr(Path, "read_bytes", fail_read_bytes)

    assert (
        core_indexer.compute_file_hash(sample)
        == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_index_command_keeps_explicit_path_and_name_semantics(
    tmp_path: Path,
    runner: CliRunner,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {
            "app.py": "def app_symbol():\n    return 1\n",
            "sub/nested.py": "def nested_symbol():\n    return 1\n",
        },
    )

    first = runner.invoke(cli, ["index", str(repo / "sub"), "--name", "first"])
    assert first.exit_code == 0, first.output
    codebases = DatabaseManager().list_codebases()
    assert [Path(cb["path"]) for cb in codebases] == [(repo / "sub").absolute()]
    assert codebases[0]["name"] == "first"

    second = runner.invoke(
        cli,
        ["index", str(repo / "sub"), "--name", "renamed", "--format", "json"],
    )
    assert second.exit_code == 0, second.output
    codebases = DatabaseManager().list_codebases()
    assert len(codebases) == 1
    assert codebases[0]["name"] == "renamed"
    assert '"symbols_count": 1' in second.output


def test_refresh_error_aborts_before_query(
    tmp_path: Path,
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_repo(
        tmp_path / "repo",
        {"app.py": "def existing_needle():\n    return 1\n"},
    )
    monkeypatch.chdir(repo)
    first = runner.invoke(cli, ["search", "existing_needle"])
    assert first.exit_code == 0, first.output

    with open(repo / "app.py", "a", encoding="utf-8") as handle:
        handle.write("\ndef added_needle():\n    return 2\n")

    def fail_index(*args: object, **kwargs: object) -> None:
        raise RuntimeError("synthetic refresh failure")

    monkeypatch.setattr(core_indexer, "index_directory", fail_index)
    result = runner.invoke(cli, ["search", "existing_needle"])

    assert result.exit_code != 0
    assert "synthetic refresh failure" in result.output
    assert "existing_needle" not in result.output
    assert "Found" not in result.output


@pytest.mark.parametrize("command", ["search", "get_source", "find-imports"])
def test_help_documents_implicit_workspace_and_overrides(
    runner: CliRunner,
    command: str,
) -> None:
    result = runner.invoke(cli, [command, "--help"])

    assert result.exit_code == 0, result.output
    output = result.output.lower()
    assert "--path" in output
    assert "cwd" in output
    assert "refresh" in output
    assert "bypass" in output or "explicit" in output


def test_readme_documents_default_workspace_and_overrides() -> None:
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    lowered = readme.lower()

    assert "--path" in lowered
    assert "incrementally refresh" in lowered
    assert "--codebase" in lowered
    assert "--all" in lowered
    assert "bypass" in lowered
