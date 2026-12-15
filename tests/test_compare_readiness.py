"""Exercise paired public observations through the CLI, including its privacy boundary."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts/compare_readiness.py"
STANDARD = yaml.safe_load((ROOT / "standards/tiers.yaml").read_text())
NAME = "ActiveInferenceInstitute/Example"
SECRET = "do-not-publish"


def observation(path, name=NAME, commit="a" * 40, status="pass", blocking=True):
    path.mkdir()
    row = {
        "full_name": name,
        "private": False,
        "visibility": "public",
        "archived": False,
        "commit": commit,
        "default_branch": "main",
    }
    criteria = {item["id"]: {"status": "pass", "blocking": False} for item in STANDARD["criteria"]}
    criteria["CORE-README"] = {"status": status, "blocking": blocking, "evidence": SECRET}
    project = {
        "criteria": criteria,
        "tier": "python-library",
        "commit": commit,
        "default_branch": "main",
    }
    ledger = {
        "schema": "aii-readiness-ledger/v1",
        "public": {"repos": {name: project}, "count": 1},
        "private": {"count": 1, "summary": {"pass": 1}, "note": SECRET},
    }
    for k, value in (("inventory", [row]), ("ledger", ledger), ("context", {})):
        (path / f"{k}.json").write_text(json.dumps(value))
    return path


def run(a, b, code=0):
    result = subprocess.run(
        [sys.executable, TOOL, a, b], check=False, text=True, capture_output=True
    )
    assert result.returncode == code, result.stderr
    assert SECRET not in result.stderr + result.stdout
    if code:
        assert not result.stdout and "Invalid public observation" in result.stderr
        return None
    return result.stdout


def test_source_movement_is_not_criterion_drift(tmp_path):
    a = observation(tmp_path / "a")
    b = observation(tmp_path / "b", commit="b" * 40)
    result = run(a, b)
    assert run(a, b) == result
    doc = json.loads(result)
    assert len(doc["revisions"]) == 1 and not doc["outcomes"]
    assert doc["before"]["private"] == {"count": 1, "summary": {"pass": 1}}
    assert doc["before"]["context"]["checker"] is None


@pytest.mark.parametrize(
    ("old", "new"), [("pass", "unavailable"), ("waived", "fail"), ("pass", "pass")]
)
def test_fixed_revision_and_waiver_date(tmp_path, old, new):
    a = observation(tmp_path / "a", status=old)
    b = observation(tmp_path / "b", status=new, blocking=False)
    for p, day in [(a, 14), (b, 15)]:
        (p / "context.json").write_text(json.dumps({"waiver_date": f"2026-12-{day}"}))
    doc = json.loads(run(a, b))
    assert doc["context_changes"] == ["waiver_date"]
    assert not doc["revisions"]
    assert len(doc["blocking"]) == 1 and len(doc["outcomes"]) == int(old != new)
    assert doc["after"]["unavailable"] == int(new == "unavailable")


def test_membership_does_not_disclose_departures(tmp_path):
    a = observation(tmp_path / "a", name="ActiveInferenceInstitute/" + SECRET)
    b = observation(tmp_path / "b")
    doc = json.loads(run(a, b))
    assert doc["departed_count"] == 1 and doc["added"] == [NAME]


@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        ("ledger", NAME, SECRET),
        ("ledger", '"count": 1', '"count": 1, "count": 1'),
        ("ledger", '"blocking": true', '"blocking": 1'),
        ("ledger", '"pass"', '"invalid"'),
        ("ledger", "CORE-README", SECRET),
        ("inventory", '"private": false', '"private": true'),
        ("inventory", '"archived": false', '"archived": true'),
        ("inventory", "a" * 40, "e" * 40),
        ("context", "{}", '{"python":"' + SECRET + '"}'),
        ("context", "{}", '{"waiver_date":"2026-02-30"}'),
    ],
)
def test_refuse_incomplete_or_ambiguous_observations(tmp_path, file, old, new):
    a = observation(tmp_path / "a")
    b = observation(tmp_path / "b")
    f = b / f"{file}.json"
    f.write_text(f.read_text().replace(old, new))
    run(a, b, 2)


def test_tier_tools_and_catalog_are_independent(tmp_path):
    a = observation(tmp_path / "a")
    b = observation(tmp_path / "b")
    for p, v, d in ((a, "0.11.0", "a"), (b, "0.12.0", "b")):
        (p / "context.json").write_text(json.dumps({"shellcheck": v, "rules": d * 64}))
    f = b / "ledger.json"
    f.write_text(f.read_text().replace("python-library", "python-service"))
    doc = json.loads(run(a, b))
    assert doc["context_changes"] == ["rules", "shellcheck"]
    assert doc["tiers"] == [
        {"repository": NAME, "before": "python-library", "after": "python-service"}
    ]
    assert not doc["revisions"] and not doc["outcomes"]


def test_identity_collision_across_case(tmp_path):
    a = observation(tmp_path / "a")
    b = observation(tmp_path / "b")
    f = b / "inventory.json"
    row = json.loads(f.read_text())[0]
    f.write_text(json.dumps([row, dict(row, full_name=NAME.upper())]))
    run(a, b, 2)
