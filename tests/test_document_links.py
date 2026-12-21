"""Offline reader links on an immutable Git tree and in a fresh rendered edition."""

import hashlib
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


def test_discover_public_guides_at_requested_commit(repo: Path) -> None:
    (repo / ".aii").mkdir()
    (repo / "docs/manuscript").mkdir()
    for name in [".aii/README.md", "docs/manuscript/AGENTS.md"]:
        (repo / name).write_text("[dataset](missing.csv)")
    (repo / "docs/manuscript/01_model.md").write_text("[staged](output/chart.svg)")
    (repo / "README.md").write_text("[guide](docs/guide.md)")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "docs")
    (repo / "docs/manuscript/AGENTS.md").unlink()
    (repo / "docs/README.md").write_text("new")
    result = invoke(repo, 1, "--public-guides")
    assert result["pages"] == [
        ".aii/README.md",
        "README.md",
        "docs/guide.md",
        "docs/manuscript/AGENTS.md",
        "docs/model (A).md",
    ]
    assert result["checked"] == 6
    assert len(result["missing"]) == 3
    prior = invoke(repo, 1, "--commit", "HEAD^", "--public-guides")
    assert prior["pages"] == ["docs/guide.md", "docs/model (A).md"]
    for args in [
        ("--stage", str(repo), "--renderer", "build"),
        ("README.md",),
    ]:
        invoke(repo, 2, "--public-guides", *args)
    invoke(repo, 2)


def test_repository_policy_matches_links_not_prose_or_prefixes(repo: Path) -> None:
    (repo / "README.md").write_text(
        "[guide](https://GitHub.com/Example/Restricted/tree/main/docs)\n"
        "![image](https://raw.githubusercontent.com/example/restrict%65d/main/image.png)\n"
        "[other](https://github.com/example/restricted-public)\n"
        "<https://example.org/team/restricted>\n"
        "`https://github.com/example/restricted`\n"
        "[file](docs/guide.md)"
    )
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "docs")
    assert invoke(repo, 0, "README.md")["checked"] == 1
    report = invoke(repo, 1, "--deny-github-repo", "example/restricted", "README.md")
    assert report["missing"] == []
    assert report["disallowed"] == [{"page": "README.md", "occurrences": 2}]
    assert "restricted" not in json.dumps(report)
    invoke(repo, 2, "--deny-github-repo", "missing-owner", "README.md")


def test_public_policy_catches_bare_urls_without_counting_examples_or_labels(repo: Path) -> None:
    page = repo / "README.md"
    page.write_text(
        "See https://github.com/Example/Restricted.\n\n"
        "| Source | Reader |\n| --- | --- |\n"
        "| https://raw.githubusercontent.com/example/restricted/main/README.md | Public |\n\n"
        "`https://github.com/example/restricted`\n\n"
        "~~~md\nhttps://github.com/example/restricted\n~~~\n\n"
        "[https://github.com/example/restricted](https://example.org/guide)\n"
        '<a href="https://example.org/guide">https://github.com/example/restricted</a>\n'
        "https://github.com/example/restricted-public\n"
        "Identifier Example/Restricted and domain text github.com/example/restricted\n"
        "[Local page](docs/guide.md)\n"
    )
    git(repo, "add", "README.md")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "links")
    page.write_text("Uncommitted correction")
    report = invoke(repo, 1, "--deny-github-repo", "example/restricted", "README.md")
    assert report["disallowed"] == [{"page": "README.md", "occurrences": 2}]
    assert report["checked"] == 1 and not report["missing"]
    assert "restricted" not in json.dumps(report)


def test_public_selection_requires_a_tracked_guide(repo: Path) -> None:
    git(repo, "rm", "-r", "docs")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "empty")
    invoke(repo, 2, "--public-guides")


def test_paired_edition_keeps_two_link_scopes(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    stage.mkdir()
    (stage / "index.html").write_text('<img src="table.csv">')
    table = stage / "table.csv"
    table.write_text("a,b\n")
    args = (
        "--stage",
        str(stage),
        "--renderer",
        "make edition",
        "--paired-guide",
        "docs/guide.md",
        "index.html",
    )
    public = invoke(repo, 1, *args)
    assert public["mode"] == "paired"
    assert public["tracked"]["missing"] == [
        {"page": "docs/guide.md", "target": "../output/table.csv?raw=1#cells"}
    ]
    assert public["staged"]["missing"] == []
    git(repo, "add", "-f", "output/table.csv")
    git(
        repo,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-qm",
        "archive the table",
    )
    good = invoke(repo, 0, *args)
    assert good["tracked"]["commit"] == good["staged"]["commit"] == git(repo, "rev-parse", "HEAD")
    table.write_text("updated\n")
    changed = invoke(repo, 0, *args)
    assert changed["tracked"] == good["tracked"]
    assert changed["staged"]["sha256"]["table.csv"] != good["staged"]["sha256"]["table.csv"]
    assert changed["staged"]["sha256"]["index.html"] == good["staged"]["sha256"]["index.html"]
    table.unlink()
    bad = invoke(repo, 1, *args)
    assert bad["tracked"]["missing"] == []
    assert bad["staged"]["missing"] == [{"page": "index.html", "target": "table.csv"}]


def test_pair_needs_distinct_stage_and_explicit_guides(repo: Path, tmp_path: Path) -> None:
    args = ("--paired-guide", "docs/model (A).md", "docs/guide.md")
    invoke(repo, 2, *args)
    invoke(repo, 2, "--stage", str(repo), "--renderer", "make", *args)
    invoke(repo, 2, "--stage", str(tmp_path), "--renderer", "make", "--public-guides", *args)


@pytest.mark.parametrize("paired", [True, False])
def test_explicit_stage_cannot_borrow_a_target_from_the_checkout(
    repo: Path, tmp_path: Path, paired: bool
) -> None:
    edition = tmp_path / "edition"
    edition.mkdir()
    (edition / "chapter.md").write_text("[data](../project/output/table.csv)")
    args = ["--renderer", "make"]
    if paired:
        args.extend(["--paired-guide", "docs/model (A).md"])
    invoke(repo, 2, *args, "--stage", str(tmp_path), "edition/chapter.md")
    invoke(repo, 2, *args, "--stage", str(repo), "docs/guide.md")
    result = invoke(repo, 1, *args, "--stage", str(edition), "chapter.md")
    stage = result["staged"] if paired else result
    assert stage["missing"] == [{"page": "chapter.md", "target": "../project/output/table.csv"}]


def test_pair_applies_policy_to_both_sides(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "out"
    stage.mkdir()
    text = "[info](https://github.com/example/old)"
    (stage / "intro.md").write_text(text)
    (repo / "guide.md").write_text(text)
    git(repo, "add", "guide.md")
    git(
        repo,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-qm",
        "other guide",
    )
    report = invoke(
        repo,
        1,
        "--deny-github-repo",
        "EXAMPLE/Old",
        "--stage",
        str(stage),
        "--renderer",
        "build",
        "--paired-guide",
        "guide.md",
        "--paired-guide",
        "docs/model (A).md",
        "intro.md",
    )
    for mode in ("tracked", "staged"):
        assert report[mode]["disallowed"][0]["occurrences"] == 1
    assert "example/old" not in json.dumps(report).casefold()


def test_paired_discovery_includes_generated_guides_at_the_same_commit(
    repo: Path, tmp_path: Path
) -> None:
    stage = tmp_path / "edition"
    stage.mkdir()
    (stage / "index.html").write_text('<img src="cover.png">')
    (stage / "cover.png").write_bytes(b"cover")
    (repo / "docs/guide.md").write_text("[model](model%20%28A%29.md)")
    (repo / ".aii").mkdir()
    generated = repo / ".aii/README.md"
    generated.write_text("[standard](https://github.com/example/private-standard)")
    original = generated.read_bytes()
    (repo / "docs/manuscript").mkdir()
    (repo / "docs/manuscript/01_model.md").write_text("[staged](charts/overview.svg)")
    (repo / "docs/validation").mkdir()
    (repo / "docs/validation/claims.md").write_text("[manifest](../../output/table.csv)")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "docs")
    commit = git(repo, "rev-parse", "HEAD")
    generated.write_text("[standard](../docs/guide.md)")
    args = (
        "--stage",
        str(stage),
        "--renderer",
        "make edition",
        "--deny-github-repo",
        "Example/Private-Standard",
    )
    # A hand-picked root misses a generated guide. The full check must find it
    # even when the working tree already contains a local repair.
    invoke(repo, 0, *args, "--paired-guide", "docs/guide.md", "index.html")
    pair = (*args, "--paired-public-guides", "index.html")
    report = invoke(repo, 1, *pair)
    assert report["mode"] == "paired"
    assert report["tracked"]["commit"] == report["staged"]["commit"] == commit
    assert report["tracked"]["pages"] == [".aii/README.md", "docs/guide.md", "docs/model (A).md"]
    assert report["tracked"]["disallowed"] == [{"page": ".aii/README.md", "occurrences": 1}]
    assert report["tracked"]["sha256"][".aii/README.md"] == hashlib.sha256(original).hexdigest()
    assert "private-standard" not in json.dumps(report).casefold()
    assert not report["tracked"]["missing"] and not report["staged"]["missing"]
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "fix")
    assert invoke(repo, 0, *pair)["tracked"]["disallowed"] == []
    (stage / "cover.png").unlink()
    missing = invoke(repo, 1, *pair)
    assert missing["tracked"]["disallowed"] == []
    assert missing["staged"]["missing"] == [{"page": "index.html", "target": "cover.png"}]
    invoke(repo, 2, "--paired-public-guides", "index.html")
    extra = invoke(
        repo,
        1,
        *args,
        "--paired-public-guides",
        "--paired-guide",
        "docs/validation/claims.md",
        "--paired-guide",
        "docs/guide.md",
        "index.html",
    )
    assert len(extra["tracked"]["pages"]) == 4
    assert extra["tracked"]["missing"] == [
        {"page": "docs/validation/claims.md", "target": "../../output/table.csv"}
    ]
    assert extra["staged"]["missing"] == missing["staged"]["missing"]
    invoke(repo, 2, *args, "--paired-public-guides", "--public-guides", "index.html")
    invoke(repo, 2, "--paired-public-guides", "--stage", str(repo), "--renderer", "make", "x.md")


def write_receipt(repo: Path, stage: Path) -> Path:
    stage.mkdir()
    (stage / "index.html").write_text('<img src="cover.png">')
    (stage / "cover.png").write_bytes(b"cover")
    (stage / "paper.pdf").write_bytes(b"print edition")
    source = "docs/model (A).md"
    receipt = {
        "schema": "aii-manuscript-render/v1",
        "source": {"revision": git(repo, "rev-parse", "HEAD"), "dirty": False},
        "inputs": {source: hashlib.sha256((repo / source).read_bytes()).hexdigest()},
        "artifacts": {x.name: hashlib.sha256(x.read_bytes()).hexdigest() for x in stage.iterdir()},
    }
    path = stage / "render-receipt.json"
    path.write_text(json.dumps(receipt))
    return path


def test_paired_receipt_checks_source_and_unlinked_artifacts(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    receipt = write_receipt(repo, stage)
    args = (
        "--stage",
        str(stage),
        "--renderer",
        "build",
        "--paired-guide",
        "docs/model (A).md",
        "--render-receipt",
        str(receipt),
        "index.html",
    )
    (repo / "docs/model (A).md").write_text("local change")
    clean = invoke(repo, 0, *args)
    proof = clean["staged"]["receipt"]
    assert proof["sha256"] == hashlib.sha256(receipt.read_bytes()).hexdigest()
    assert proof["sources"] == 1 and proof["artifacts"] == 3
    assert not proof["findings"] and "receipt" not in clean["tracked"]
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "edit")
    mismatch = invoke(repo, 1, *args)
    assert mismatch["staged"]["receipt"]["findings"] == [
        {"kind": "revision"},
        {"kind": "source", "path": "docs/model (A).md"},
    ]
    assert not mismatch["tracked"]["missing"] and not mismatch["staged"]["missing"]
    assert invoke(repo, 0, "--commit", "HEAD^", *args) == clean
    (stage / "cover.png").write_bytes(b"updated")
    (stage / "paper.pdf").unlink()
    result = invoke(repo, 1, "--commit", "HEAD^", *args)
    assert result["staged"]["receipt"]["findings"] == [
        {"kind": "artifact", "path": "cover.png"},
        {"kind": "artifact", "path": "paper.pdf"},
    ]
    assert not result["staged"]["missing"]


def test_receipt_rejects_unrecorded_assets_and_dirty_builds(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    receipt = write_receipt(repo, stage)
    data = json.loads(receipt.read_bytes())
    data["source"]["dirty"] = True
    del data["artifacts"]["cover.png"]
    receipt.write_text(json.dumps(data))
    args = ("--stage", str(stage), "--renderer", "make", "--render-receipt", str(receipt))
    assert invoke(repo, 1, *args, "index.html")["receipt"]["findings"] == [
        {"kind": "dirty"},
        {"kind": "unlisted", "path": "cover.png"},
    ]
    page = stage / "index.html"
    page.write_text(page.read_text() + '<a href="https://github.com/example/denied">Source</a>')
    result = invoke(repo, 1, *args, "--deny-github-repo", "example/denied", "index.html")
    assert result["disallowed"] == [{"page": "index.html", "occurrences": 1}]
    assert {"kind": "artifact", "path": "index.html"} in result["receipt"]["findings"]
    assert "example/denied" not in json.dumps(result)
    data["source"]["dirty"] = 0
    receipt.write_text(json.dumps(data))
    invoke(repo, 2, *args, "index.html")
    invoke(repo, 2, "--render-receipt", str(receipt), "docs/guide.md")


def test_receipt_refuses_ambiguous_or_unsafe_records(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    receipt = write_receipt(repo, stage)
    args = ("--stage", str(stage), "--renderer", "make", "--render-receipt", str(receipt))
    valid = receipt.read_text()
    for malformed in (
        valid.replace('"schema":', '"schema":"unused","schema":'),
        valid.replace("aii-manuscript-render/v1", "other/v1"),
        valid.replace('"inputs":', '"unknown":'),
        valid.replace('"paper.pdf":', '"../external.pdf":'),
        valid.replace('"paper.pdf":', '"/absolute.pdf":'),
        valid.replace('"paper.pdf":', '"./paper.pdf":'),
        valid.replace(json.loads(valid)["artifacts"]["paper.pdf"], "not-a-digest"),
    ):
        receipt.write_text(malformed)
        invoke(repo, 2, *args, "index.html")
    receipt.write_text(valid)
    (stage / "paper.pdf").rename(tmp_path / "outside.pdf")
    (stage / "paper.pdf").symlink_to(tmp_path / "outside.pdf")
    assert invoke(repo, 1, *args, "index.html")["receipt"]["findings"] == [
        {"kind": "artifact", "path": "paper.pdf"}
    ]


def test_named_guide_trees_cover_new_pages_without_scanning_staged_chapters(
    repo: Path, tmp_path: Path
) -> None:
    folder = repo / "docs/validation"
    (folder / "evidence").mkdir(parents=True)
    (folder / "README.md").write_text("[nested](evidence/results.MARKDOWN)")
    (folder / "evidence/results.MARKDOWN").write_text(
        "[render](../../../output/table.csv) [source](https://github.com/example/hidden)"
    )
    (repo / "docs/validation-old").mkdir()
    (repo / "docs/validation-old/old.md").write_text("[moved](old)")
    (repo / "docs/manuscript").mkdir()
    (repo / "docs/manuscript/02.md").write_text("[staged](images/chart.svg)")
    (repo / "docs/guide.md").write_text("Valid")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "add")
    (folder / "evidence/results.MARKDOWN").unlink()
    (folder / "draft.md").write_text("untracked")
    args = ("--deny-github-repo", "example/hidden")
    invoke(repo, 0, "--public-guides", *args)
    roots = ("--guide-root", "docs/validation", "--guide-root", "docs/validation/evidence")
    report = invoke(repo, 1, "--public-guides", *roots, *args)
    page = "docs/validation/evidence/results.MARKDOWN"
    assert report["pages"] == [
        "docs/guide.md",
        "docs/model (A).md",
        "docs/validation/README.md",
        page,
    ]
    assert report["checked"] == 2
    assert report["missing"] == [{"page": page, "target": "../../../output/table.csv"}]
    assert report["disallowed"] == [{"page": page, "occurrences": 1}]
    assert "example/hidden" not in json.dumps(report)
    stage = tmp_path / "edition"
    stage.mkdir()
    (stage / "page.html").write_text('<img src="chart.svg">')
    pair = invoke(
        repo,
        1,
        "--paired-public-guides",
        *roots,
        *args,
        "--stage",
        str(stage),
        "--renderer",
        "make",
        "page.html",
    )
    assert pair["tracked"] == report
    assert pair["staged"]["missing"] == [{"page": "page.html", "target": "chart.svg"}]
    invoke(repo, 2, "--public-guides", *roots, "--commit", "HEAD^")
    invoke(repo, 2, "--guide-root", "docs/validation", "docs/guide.md")


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "../docs",
        "/docs",
        "./docs",
        "docs/",
        "docs//validation",
        "docs/guide.md",
        "output",
        "docs/*",
        "docs/absent",
        "docs/only-assets",
    ],
)
def test_guide_roots_require_a_nonempty_tracked_markdown_directory(repo: Path, name: str) -> None:
    (repo / "docs/only-assets").mkdir()
    (repo / "docs/only-assets/icon.svg").write_text("icon")
    (repo / "docs/only-assets/link.md").symlink_to("../guide.md")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "add")
    invoke(repo, 2, "--public-guides", "--guide-root", "docs", "--guide-root", name)


def test_stage_roots_find_nested_pages_and_keep_the_public_boundary(
    repo: Path, tmp_path: Path
) -> None:
    stage = tmp_path / "edition"
    (stage / "chapters/data").mkdir(parents=True)
    (stage / "chapters-old").mkdir()
    (stage / "chapters-old/index.html").write_text('<img src="archived.png">')
    (stage / "index.html").write_text('<a href="chapters/intro.HTM">Read</a>')
    (stage / "chapters/intro.HTM").write_text('<img src="../cover.png">')
    (stage / "cover.png").write_bytes(b"cover")
    page = "chapters/data/results.MARKDOWN"
    (stage / page).write_text("[data](table.csv) [source](https://github.com/example/internal)")
    (stage / "chapters/data/notes.md").write_text("# Notes")
    args = (
        "--stage",
        str(stage),
        "--renderer",
        "build",
        "--paired-guide",
        "docs/model (A).md",
        "--deny-github-repo",
        "example/internal",
    )
    # A named entry page alone checks its direct links, even if a chapter is broken.
    before = invoke(repo, 0, *args, "index.html")
    roots = ("--stage-root", "chapters", "--stage-root", "chapters/data")
    report = invoke(repo, 1, *args, *roots, "index.html", "chapters/intro.HTM")
    assert report["tracked"] == before["tracked"]
    staged = report["staged"]
    assert staged["stage_roots"] == ["chapters", "chapters/data"]
    assert staged["pages"] == ["chapters/data/notes.md", page, "chapters/intro.HTM", "index.html"]
    assert staged["checked"] == 3
    assert staged["missing"] == [{"page": page, "target": "table.csv"}]
    assert staged["disallowed"] == [{"page": page, "occurrences": 1}]
    assert "example/internal" not in json.dumps(report)
    assert set(staged["sha256"]) == {*staged["pages"], "cover.png"}
    (stage / "chapters/data/table.csv").write_text("value\n")
    (stage / page).write_text("[data](table.csv)")
    repaired = invoke(repo, 0, *args, *roots, "index.html")
    assert "chapters/data/table.csv" in repaired["staged"]["sha256"]
    assert invoke(repo, 1, *args, "--stage-root", ".")["staged"]["missing"] == [
        {"page": "chapters-old/index.html", "target": "archived.png"}
    ]


def test_stage_discovery_checks_receipt_coverage_of_new_pages(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    receipt = write_receipt(repo, stage)
    args = (
        "--stage",
        str(stage),
        "--renderer",
        "build",
        "--stage-root",
        ".",
        "--render-receipt",
        str(receipt),
    )
    assert invoke(repo, 0, *args)["pages"] == ["index.html"]
    (stage / "appendix.md").write_text("[print](paper.pdf)")
    result = invoke(repo, 1, *args)
    assert not result["missing"]
    assert result["receipt"]["findings"] == [{"kind": "unlisted", "path": "appendix.md"}]


@pytest.mark.parametrize(
    "name",
    [
        "",
        "..",
        "../project",
        "/docs",
        "./docs",
        "docs/",
        "docs//a",
        "DocS/a",
        "bad\\name",
        "missing",
        "only-assets",
        "docs/page.md",
        "alias",
        "alias/a",
    ],
)
def test_stage_root_must_select_real_pages_in_a_canonical_directory(
    repo: Path, tmp_path: Path, name: str
) -> None:
    stage = tmp_path / "edition"
    (stage / "docs/a").mkdir(parents=True)
    (stage / "docs/page.md").write_text("# Read")
    (stage / "docs/a/intro.html").write_text("Read")
    (stage / "only-assets").mkdir()
    (stage / "only-assets/file.csv").write_text("x")
    (stage / "alias").symlink_to("docs")
    invoke(
        repo,
        2,
        "--stage",
        str(stage),
        "--renderer",
        "build",
        "--stage-root",
        "docs",
        "--stage-root",
        name,
    )


def test_discovery_refuses_symlinks_and_requires_a_separate_edition(
    repo: Path, tmp_path: Path
) -> None:
    stage = tmp_path / "edition"
    stage.mkdir()
    (stage / "intro.md").write_text("# Read")
    args = ("--stage-root", ".")
    invoke(repo, 2, *args, "docs/guide.md")
    invoke(repo, 2, *args, "--stage", str(repo), "--renderer", "build")
    invoke(repo, 2, *args, "--stage", str(tmp_path), "--renderer", "build")
    for name, target in [
        ("outside.md", repo / "docs/guide.md"),
        ("directory", repo / "docs"),
        ("cycle", stage),
    ]:
        link = stage / name
        link.symlink_to(target)
        invoke(repo, 2, *args, "--stage", str(stage), "--renderer", "build")
        link.unlink()


def test_named_repository_ignores_enclosing_git_environment(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = invoke(repo, 1, "docs/guide.md")
    other = tmp_path / "other"
    git(repo, "clone", "-q", "--no-local", str(repo), str(other))
    git(
        other,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "--allow-empty",
        "-qm",
        "other source",
    )
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    assert invoke(repo, 1, "docs/guide.md") == expected


def test_paired_edition_uses_original_commit_even_with_local_replacements(
    repo: Path, tmp_path: Path
) -> None:
    stage = tmp_path / "edition"
    receipt = write_receipt(repo, stage)
    original = git(repo, "rev-parse", "HEAD")
    args = (
        "--commit",
        original,
        "--stage",
        str(stage),
        "--renderer",
        "build",
        "--render-receipt",
        str(receipt),
        "--paired-guide",
        "docs/guide.md",
        "index.html",
    )
    expected = invoke(repo, 1, *args)
    assert expected["tracked"]["missing"] and not expected["staged"]["receipt"]["findings"]
    (repo / "docs/model (A).md").write_text("different input")
    git(repo, "add", "-f", "docs/model (A).md", "output/table.csv")
    git(
        repo,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-qm",
        "alternate model and table",
    )
    git(repo, "replace", original, "HEAD")
    assert invoke(repo, 1, *args) == expected


def test_stage_checks_decoded_case_in_every_path_component(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    chapter = stage / "Chapter"
    chapter.mkdir(parents=True)
    (chapter / "Plot 1.svg").write_text("<svg/>")
    (stage / "index.html").write_text(
        '<a href="Chapter/">links</a><img src="Chapter/Plot%201.svg">'
        '<a href="chapter/">wrong</a><img src="chapter/Plot%201.svg">'
        '<img src="Chapter/%70lot%201.svg">'
    )
    args = ("--stage", str(stage), "--renderer", "build")
    report = invoke(repo, 1, *args, "--stage-root", ".")
    assert report["missing"] == [
        {"page": "index.html", "target": name}
        for name in ("chapter/", "chapter/Plot%201.svg", "Chapter/%70lot%201.svg")
    ]
    assert set(report["sha256"]) == {"index.html", "Chapter/Plot 1.svg"}
    invoke(repo, 2, *args, "Index.html")


def test_unlinked_receipt_member_needs_exact_spelling(repo: Path, tmp_path: Path) -> None:
    stage = tmp_path / "edition"
    receipt = write_receipt(repo, stage)
    data = json.loads(receipt.read_bytes())
    data["artifacts"]["Paper.pdf"] = data["artifacts"].pop("paper.pdf")
    receipt.write_text(json.dumps(data))
    report = invoke(
        repo,
        1,
        "--stage",
        str(stage),
        "--renderer",
        "build",
        "--render-receipt",
        str(receipt),
        "index.html",
    )
    assert report["receipt"]["findings"] == [{"kind": "artifact", "path": "Paper.pdf"}]
