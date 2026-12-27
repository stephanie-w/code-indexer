"""Outline command for code indexer."""

from pathlib import Path
import subprocess

import click

from ..core.outline import (
    build_outline,
    filter_outline_by_changed_lines,
    filter_outline_by_scope,
    LineRange,
    matches_scope,
    Outline,
    OutlineScope,
    parse_diff_changed_ranges,
    render_json,
    render_json_many,
    render_text,
    render_text_many,
)


_GIT_TIMEOUT_SECONDS = 30


class _GitError(Exception):
    """Raised when git cannot compute changed lines for a target file."""


def _run_git(cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(  # noqa: S603
            ["git", "-C", str(cwd), *args],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        raise _GitError("git is not installed or not available") from None
    except subprocess.TimeoutExpired:
        raise _GitError(
            f"git command timed out after {_GIT_TIMEOUT_SECONDS}s"
        ) from None
    except OSError as exc:
        raise _GitError(f"cannot run git: {exc}") from None


def _validate_diff_ref(diff_ref: str) -> None:
    if not diff_ref.strip():
        raise _GitError("--diff requires a non-empty git ref")
    if diff_ref.startswith("-"):
        raise _GitError(f"invalid git ref: {diff_ref}")


def _resolve_git_root(cwd: Path) -> Path:
    root_result = _run_git(cwd, ["rev-parse", "--show-toplevel"])
    if root_result.returncode != 0:
        detail = root_result.stderr.strip() or "not a git repository"
        raise _GitError(f"cannot resolve git repository: {detail}")
    root_output = root_result.stdout.strip()
    if not root_output:
        raise _GitError("cannot resolve git repository")
    return Path(root_output).resolve()


def _git_changed_files(root: Path, diff_ref: str) -> list[str]:
    _validate_diff_ref(diff_ref)
    result = _run_git(
        root,
        [
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--name-only",
            "-z",
            f"{diff_ref}...HEAD",
        ],
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or "git diff failed"
        raise _GitError(f"cannot diff against {diff_ref}: {detail}")
    return [entry for entry in result.stdout.split("\0") if entry]


def _git_changed_lines_in_repo(
    root: Path, relative_path: str, diff_ref: str, line_count: int
) -> list[LineRange]:
    diff_result = _run_git(
        root,
        [
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--unified=0",
            f"{diff_ref}...HEAD",
            "--",
            relative_path,
        ],
    )
    if diff_result.returncode != 0:
        detail = diff_result.stderr.strip() or "git diff failed"
        raise _GitError(f"cannot diff {relative_path} against {diff_ref}: {detail}")
    return parse_diff_changed_ranges(diff_result.stdout, line_count)


def _git_changed_lines(path: Path, diff_ref: str, line_count: int) -> list[LineRange]:
    _validate_diff_ref(diff_ref)
    target = path.resolve()
    try:
        root = _resolve_git_root(target.parent)
    except _GitError as exc:
        raise _GitError(f"{exc} for {path}") from None
    try:
        relative_path = target.relative_to(root)
    except ValueError:
        raise _GitError(f"file is outside git repository: {path}") from None
    return _git_changed_lines_in_repo(
        root, relative_path.as_posix(), diff_ref, line_count
    )


class _OutlineFileError(Exception):
    """Raised when a discovered file cannot be read or parsed."""


_MAX_SOURCE_BYTES = 1024 * 1024


def _resolve_discovered_file(root: Path, rel_path: str) -> Path | None:
    """Return the real path of a regular in-repo file, or ``None`` to skip it."""
    candidate = root / rel_path
    if candidate.is_symlink() or not candidate.is_file():
        return None
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return None
    if not resolved.is_relative_to(root) or not resolved.is_file():
        return None
    return resolved


def _outline_changed_files(
    diff_ref: str,
    scope: OutlineScope,
    max_sig_chars: int | None,
) -> list[Outline]:
    _validate_diff_ref(diff_ref)
    root = _resolve_git_root(Path.cwd())
    discovered = sorted(_git_changed_files(root, diff_ref))
    outlines: list[Outline] = []
    for rel_path in discovered:
        if not rel_path.endswith(".py"):
            continue
        if not matches_scope(rel_path, scope):
            continue
        file_path = _resolve_discovered_file(root, rel_path)
        if file_path is None:
            continue
        try:
            if file_path.stat().st_size > _MAX_SOURCE_BYTES:
                raise _OutlineFileError(
                    f"cannot read {rel_path}: file exceeds {_MAX_SOURCE_BYTES} bytes"
                )
            source = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise _OutlineFileError(f"cannot read {rel_path}: {exc}") from None
        except UnicodeDecodeError as exc:
            raise _OutlineFileError(f"cannot read {rel_path}: {exc}") from None
        try:
            outline = build_outline(rel_path, source, max_sig_chars=max_sig_chars)
        except SyntaxError as exc:
            reason = exc.msg or str(exc)
            raise _OutlineFileError(f"cannot parse {rel_path}: {reason}") from None
        changed_ranges = _git_changed_lines_in_repo(
            root, rel_path, diff_ref, outline.line_count
        )
        outline = filter_outline_by_changed_lines(outline, changed_ranges)
        if outline.symbols:
            outlines.append(outline)
    return outlines


@click.command()
@click.argument("file", required=False, default=None)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json"]),
    default="text",
    help="Output format",
)
@click.option(
    "--max-sig-chars",
    type=click.IntRange(min=1),
    default=None,
    help="Maximum function/method signature length (no truncation when omitted)",
)
@click.option(
    "--scope",
    type=click.Choice(["all", "code", "tests"]),
    default="all",
    help="Symbol scope: all, code (non-test files), or tests",
)
@click.option(
    "--diff",
    "diff_ref",
    default=None,
    help=(
        "Only emit symbols overlapping changed lines in <ref>...HEAD; when FILE "
        "is omitted, auto-discover changed .py files"
    ),
)
def outline_command(
    file: str | None,
    format: str,
    max_sig_chars: int | None,
    scope: OutlineScope,
    diff_ref: str | None,
) -> None:
    """Print a compact structural outline of a Python file without indexing.

    FILE is optional when --diff <ref> is provided, in which case changed .py
    files in <ref>...HEAD are discovered and outlined.
    """
    if file is None:
        if diff_ref is None:
            raise click.UsageError("FILE is required unless --diff <ref> is provided")
        try:
            outlines = _outline_changed_files(diff_ref, scope, max_sig_chars)
        except (_GitError, _OutlineFileError) as exc:
            click.echo(f"Error: {exc}", err=True)
            raise SystemExit(1) from None
        if format == "json":
            click.echo(render_json_many(outlines))
        elif outlines:
            click.echo(render_text_many(outlines))
        return

    path = Path(file)
    if not path.exists():
        click.echo(f"Error: file not found: {file}", err=True)
        raise SystemExit(1)

    try:
        source = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        click.echo(f"Error: file not found: {file}", err=True)
        raise SystemExit(1) from None
    except (OSError, UnicodeDecodeError) as exc:
        click.echo(f"Error: cannot read {file}: {exc}", err=True)
        raise SystemExit(1) from None

    try:
        outline = build_outline(file, source, max_sig_chars=max_sig_chars)
    except SyntaxError as exc:
        reason = exc.msg or str(exc)
        click.echo(f"Error: cannot parse {file}: {reason}", err=True)
        raise SystemExit(1) from None

    if diff_ref is not None:
        try:
            changed_ranges = _git_changed_lines(path, diff_ref, outline.line_count)
        except _GitError as exc:
            click.echo(f"Error: {exc}", err=True)
            raise SystemExit(1) from None
        outline = filter_outline_by_changed_lines(outline, changed_ranges)

    outline = filter_outline_by_scope(outline, scope)

    if format == "json":
        click.echo(render_json(outline))
    else:
        click.echo(render_text(outline))
