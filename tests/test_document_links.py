"""Offline reader links on an immutable Git tree and in a fresh rendered edition."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parents[1] / "scripts" / "check_document_links.py"


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    (root / "docs").mkdir()
    (root / "output").mkdir()
    (root / ".gitignore").write_text("output/\n")
    (root / "output/table.csv").write_text("a,b\n")
    (root / "docs/model (A).md").write_text("# Model")
    (root / "docs/guide.md").write_text(
        "[inputs](.) [model][m] [data](../output/table.csv?raw=1#cells)\n\n"
        "[m]: <model (A).md>\n\n"
        "\x60[example](ignore.md)\x60\n\n~~~md\n[example](ignore.md)\n~~~\n"
        "[online](https://example.org) [here](#heading)\n"
    )
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-qm",
        "fixture",
    )
    return root


def invoke(repo: Path, expected: int, *args: str) -> dict:
    result = subprocess.run(
        [sys.executable, CHECK, "--repo", repo, *args], check=False, capture_output=True, text=True
    )
    assert result.returncode == expected, result.stdout + result.stderr
    return json.loads(result.stdout) if expected != 2 else {}


def test_public_reads_both_pages_and_targets_at_the_commit(repo: Path) -> None:
    (repo / "docs/guide.md").write_text("uncommitted fix")
    (repo / "docs/model (A).md").unlink()
    report = invoke(repo, 1, "docs/guide.md")
    assert report["commit"] == git(repo, "rev-parse", "HEAD")
    assert report["mode"] == "tracked"
    assert report["checked"] == 3
    assert report["missing"] == [
        {"page": "docs/guide.md", "target": "../output/table.csv?raw=1#cells"}
    ]
    invoke(repo, 2, "output/table.csv")
    invoke(repo, 2, "--commit", "does-not-exist", "docs/guide.md")


def test_staged_checks_relative_to_the_rendered_page(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    (stage / "chapter").mkdir(parents=True)
    (stage / "chapter/index.html").write_text(
        '<a href="../trace%201.csv#row">trace</a><img src="poster.svg">'
    )
    (stage / "chapter/poster.svg").write_text("<svg/>")
    trace = stage / "trace 1.csv"
    trace.write_text("x\n")
    args = ("--stage", str(stage), "--renderer", "make edition", "chapter/index.html")
    report = invoke(repo, 0, *args)
    assert report["checked"] == 2 and report["mode"] == "staged"
    assert report["stage"] == str(stage) and report["renderer"] == "make edition"
    trace.unlink()
    assert invoke(repo, 1, *args)["missing"] == [
        {"page": "chapter/index.html", "target": "../trace%201.csv#row"}
    ]
    trace.symlink_to(repo / "output/table.csv")
    assert invoke(repo, 1, *args)["missing"]
    invoke(repo, 2, "--stage", str(stage), "chapter/index.html")


def test_staged_markdown_rejects_escapes_and_missing_figure(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    stage.mkdir()
    (stage / "guide.md").write_text(
        '![figure](missing.svg) [up](%2e%2e/project/docs/guide.md) <a href="missing.html">raw</a>\n'
    )
    args = ("--stage", str(stage), "--renderer", "make", "guide.md")
    assert len(invoke(repo, 1, *args)["missing"]) == 3
    invoke(repo, 2, *args[:-1], "../project/docs/guide.md")
    invoke(repo, 2, *args[:-1], "missing.md")


def test_old_revision_does_not_borrow_targets_from_newer_commit(repo: Path) -> None:
    git(repo, "add", "-f", "output/table.csv")
    git(
        repo,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-qm",
        "publish",
    )
    assert invoke(repo, 0, "docs/guide.md")["missing"] == []
    assert invoke(repo, 1, "--commit", "HEAD^", "docs/guide.md")["missing"]


def test_unsupported_html_base_is_not_silently_certified(repo: Path) -> None:
    (repo / "output/index.html").write_text('<base href="sub/"><a href="table.csv">T</a>')
    invoke(repo, 2, "--stage", str(repo / "output"), "--renderer", "make", "index.html")
