"""Exercise the calendar check on committed objects, including negative cases."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts/check_calendar_release.py"
TAG = "v2028.02.29.10"
REPO = "ActiveInferenceInstitute/Example"


def git(path: Path, *args: str) -> str:
    return subprocess.check_output(
        [
            "git",
            "-C",
            str(path),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        text=True,
    ).strip()


def fixture(path: Path, **changes: object) -> str:
    git(path, "init", "-q")
    spec = {
        "schema": 1,
        "repository": REPO,
        "tag": TAG,
        "anchors": ["pyproject.toml"],
        "mode": "python",
        "rationale": "Independent distribution.",
    }
    spec.update(changes)
    (path / ".github").mkdir()
    (path / ".github/calendar-release.json").write_text(json.dumps(spec))
    (path / "pyproject.toml").write_text('[project]\nversion = "2028.2.29.10"\n')
    return freeze(path)


def freeze(path: Path) -> str:
    git(path, "add", "-A")
    git(path, "commit", "-qm", "fixture")
    return git(path, "rev-parse", "HEAD")


def verify(
    path: Path, revision: str, *extra: str, tag: str = TAG, repo: str = REPO
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-B",
            CHECKER,
            "--root",
            path,
            "--repository",
            repo,
            "--commit",
            revision,
            *extra,
            "--",
            tag,
        ],
        text=True,
        capture_output=True,
        check=False,
    )


def test_exact_revision_and_monotonicity(tmp_path: Path) -> None:
    rev = fixture(tmp_path)
    (tmp_path / "pyproject.toml").write_text("uncommitted")
    res = verify(tmp_path, rev, "--previous", "v2028.02.29.9")
    assert res.returncode == 0, res.stderr
    receipt = json.loads(res.stdout)
    assert receipt["distribution"] == "2028.2.29.10"
    assert receipt["blobs"]["pyproject.toml"] == git(tmp_path, "rev-parse", "HEAD:pyproject.toml")
    assert verify(tmp_path, rev, "--previous", TAG).returncode == 1
    assert verify(tmp_path, rev, tag="v2028.03.01").returncode == 1
    assert verify(tmp_path, rev, repo="ActiveInferenceInstitute/Another").returncode == 1
    assert verify(tmp_path, "HEAD").returncode == 1
    assert verify(tmp_path, git(tmp_path, "rev-parse", "HEAD^{tree}")).returncode == 1
    assert verify(tmp_path, freeze(tmp_path)).returncode == 1


@pytest.mark.parametrize(
    "change",
    [
        {"schema": True},
        {"schema": 2},
        {"extra": 1},
        {"rationale": "  "},
        {"anchors": []},
        {"anchors": ["missing"]},
        {"anchors": ["../pyproject.toml"]},
        {"anchors": ["pyproject.toml"] * 2},
        {"anchors": [".github/calendar-release.json"]},
        {"anchors": ["*.toml"]},
        {"anchors": [".github"]},
        {"anchors": ["/etc/passwd"]},
        {"anchors": [None]},
        {"mode": "automatic"},
    ],
)
def test_reject_incomplete_or_ambiguous(tmp_path: Path, change: dict[str, object]) -> None:
    assert verify(tmp_path, fixture(tmp_path, **change)).returncode == 1


def test_snapshot_and_links(tmp_path: Path) -> None:
    rev = fixture(tmp_path, mode="snapshot")
    result = verify(tmp_path, rev)
    assert result.returncode == 0
    assert json.loads(result.stdout)["distribution"] is None
    project = tmp_path / "pyproject.toml"
    project.unlink()
    project.symlink_to(".github/calendar-release.json")
    assert verify(tmp_path, freeze(tmp_path)).returncode == 1
    manifest = tmp_path / ".github/calendar-release.json"
    manifest.write_text('{"schema":1,' + manifest.read_text()[1:])
    project.unlink()
    project.write_text("original interface version")
    assert verify(tmp_path, freeze(tmp_path)).returncode == 1


def test_hatch_does_not_execute_python(tmp_path: Path) -> None:
    fixture(tmp_path, mode="hatch", anchors=["pyproject.toml", "version.py"])
    (tmp_path / "pyproject.toml").write_text(
        '[project]\ndynamic = ["version"]\n[tool.hatch.version]\npath = "version.py"\n'
    )
    version = tmp_path / "version.py"
    version.write_text('raise RuntimeError("not imported")\n__version__ = "2028.2.29.10"\n')
    assert verify(tmp_path, freeze(tmp_path)).returncode == 0
    for bad in ['"0.1.0"', "get_version()", '"2028.2.29.10"\n__version__ = "9"']:
        version.write_text(f"__version__ = {bad}\n")
        assert verify(tmp_path, freeze(tmp_path)).returncode == 1


def test_nested_package(tmp_path: Path) -> None:
    fixture(tmp_path, anchors=["software/pyproject.toml"])
    (tmp_path / "software").mkdir()
    p = tmp_path / "software/pyproject.toml"
    (tmp_path / "pyproject.toml").rename(p)
    assert verify(tmp_path, freeze(tmp_path)).returncode == 0
    p.write_text('[project]\nversion = "2028.02.29.10"')
    assert verify(tmp_path, freeze(tmp_path)).returncode == 1


def test_multiline_literal_is_not_a_hatch_version(tmp_path: Path) -> None:
    fixture(tmp_path, mode="hatch", anchors=["pyproject.toml", "version.py"])
    (tmp_path / "pyproject.toml").write_text(
        '[project]\ndynamic = ["version"]\n[tool.hatch.version]\npath = "version.py"\n'
    )
    (tmp_path / "version.py").write_text('__version__ = (\n"2028.2.29.10"\n)\n')
    assert verify(tmp_path, freeze(tmp_path)).returncode == 1


def test_reject_sha256_abbreviation(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "--object-format=sha256")
    rev = fixture(tmp_path)
    assert len(rev) == 64
    assert verify(tmp_path, rev).returncode == 0
    assert verify(tmp_path, rev[:40]).returncode == 1
