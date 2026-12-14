"""Archived reading routes are dated observations outside readiness certification."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "docs/reference/archive-review.json"
GUIDE = REVIEW.with_name("archives.md")
INVENTORY = ROOT / "standards/public-inventory.json"


def run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_archive_guide.py"), *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_all_archives_have_pinned_reader_routes() -> None:
    result = run("--check", GUIDE)
    assert result.returncode == 0, result.stderr
    text = GUIDE.read_text()
    assert run().stdout == text
    inventory = json.loads(INVENTORY.read_bytes())
    rows = json.loads(REVIEW.read_bytes())["archives"]
    assert sorted(r["repository"] for r in rows) == sorted(
        r["full_name"] for r in inventory if r["archived"]
    )
    for row in rows:
        base = f"https://github.com/{row['repository']}"
        assert f"{base}/blob/{row['commit']}/{row['reader_page']}" in text
        assert f"{base}/tree/{row['commit']}" in text


@pytest.mark.parametrize(
    "edit", ["omit", "repeat", "move", "tree", "claim", "unreviewed", "missing"]
)
def test_do_not_publish_stale_or_unverified_rows(tmp_path: Path, edit: str) -> None:
    data = json.loads(REVIEW.read_bytes())
    rows = data["archives"]
    match edit:
        case "omit":
            rows.pop()
        case "repeat":
            rows.append(rows[0])
        case "move":
            rows[0]["commit"] = "0" * 40
        case "tree":
            rows[0]["tree"] = "f" * 40
        case "claim":
            rows[0]["certified"] = True
        case "unreviewed":
            rows[0]["anonymous_http"] = None
        case "missing":
            rows[0]["affected_pages"] = None
    review = tmp_path / "review.json"
    review.write_text(json.dumps(data))
    result = run("--review", review, "--check", GUIDE)
    assert result.returncode == (1 if edit in {"move", "tree"} else 2)
    assert not result.stdout and "Traceback" not in result.stderr
    assert ("differs" if result.returncode == 1 else "Invalid archive inputs") in result.stderr


def test_keep_unlisted_names_and_unverified_claims_out_of_the_guide(tmp_path: Path) -> None:
    altered = tmp_path / "guide.md"
    altered.write_text(GUIDE.read_text() + "Certified for use today.\n")
    assert run("--check", altered).returncode == 1
    data = json.loads(REVIEW.read_bytes())
    data["archives"][0]["repository"] = "ActiveInferenceInstitute/UndeclaredExample"
    source = tmp_path / "source.json"
    source.write_text(json.dumps(data))
    result = run("--review", source)
    assert result.returncode == 2
    assert not result.stdout and "UndeclaredExample" not in result.stderr
