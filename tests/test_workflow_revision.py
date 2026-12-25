"""Run only the two shell steps that check the revision input, without a runner."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
VALID = "0123456789abcdef" * 2 + "deadbeef"


@pytest.mark.parametrize(
    ("filename", "variable"),
    [
        ("gnn-conformance.yml", "REVISION"),
        ("readiness.yml", "STANDARD_REF"),
        ("calendar-release.yml", "REVISION"),
    ],
)
@pytest.mark.parametrize(
    ("value", "valid"),
    [
        (VALID, True),
        ("a" * 40, True),
        ("", False),
        ("main", False),
        (VALID.upper(), False),
        (VALID[1:], False),
        (VALID + "0", False),
        (VALID + " ", False),
        (VALID + "\n", False),
        ("extra\n" + VALID, False),
        (VALID + "\nextra", False),
        (VALID + "\n" + VALID, False),
    ],
)
def test_exact_revision(filename: str, variable: str, value: str, valid: bool) -> None:
    workflow = yaml.safe_load((WORKFLOWS / filename).read_text(encoding="utf-8"))
    (job,) = workflow["jobs"].values()
    (step,) = (
        item
        for item in job["steps"]
        if variable in item.get("env", {})
        and ("40-hex" in item.get("run", "") or "^[0-9a-f]{40}$" in item.get("run", ""))
    )
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-e", "-c", step["run"]],
        env={
            "PATH": os.environ["PATH"],
            variable: value,
            "GITHUB_REF_TYPE": "",
            "GITHUB_REF_NAME": "",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == (0 if valid else 1)
    assert ("::error::" in result.stdout) == (not valid)
    if not valid and value:
        assert value not in result.stdout + result.stderr
