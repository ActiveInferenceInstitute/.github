"""Calendar policy and public snapshot invariants."""

import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts/check_calendar.py"


def run(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, CHECK, *args], text=True, capture_output=True, check=False
    )


@pytest.mark.parametrize(
    "tag",
    [
        "v2026.02.29",
        "2026.02.28",
        "v2026.13.01",
        "v2026.2.02",
        "v2026.12.05.0",
        "v2026.12.05.01",
        "v2026.12.05+test",
        "v2026.12.05\n",
        "v2026.12.\uff10\uff15",
    ],
)
def test_invalid(tag: str) -> None:
    result = run(tag)
    assert result.returncode == 1 and "rejected" in result.stderr


def test_distribution(tmp_path: Path) -> None:
    project = tmp_path / "pyproject.toml"
    tag = "v2028.02.29.10"
    assert run(tag, "--project", project).returncode == 1
    project.write_text('[project]\nversion = "2028.2.29.10"\n', encoding="utf-8")
    result = run(tag, "--project", project, "--previous", "v2028.02.29.9")
    assert result.returncode == 0 and result.stdout.strip() == "2028.2.29.10"
    assert run("v2028.02.29", "--project", project).returncode == 1
    assert run(tag, "--previous", tag).returncode == 1
    assert run(tag, "--previous", "v2028.03.01").returncode == 1
    assert run("v2028.03.01", "--previous", tag).returncode == 0
    project.write_text('[project]\ndynamic = ["version"]\n', encoding="utf-8")
    assert run(tag, "--project", project).returncode == 1


def test_catalogue() -> None:
    data = json.loads((ROOT / "standards/calendar-baselines.json").read_bytes())
    date.fromisoformat(data["observed"])
    targets = data["repositories"]
    names = [x["repository"] for x in targets]
    assert names and names == sorted(set(names))
    for item in targets:
        assert re.fullmatch(r"ActiveInferenceInstitute/[A-Za-z0-9._-]+", item["repository"])
        assert re.fullmatch("[a-f0-9]{40}", item["baseline"])
        assert item["scope"] in {"repository", "manuscript", "gnn-software"}
        assert item["branch"]
    assert sum(t["scope"] == "gnn-software" for t in targets) == 8
    assert sum(t["scope"] == "manuscript" for t in targets) == 12
