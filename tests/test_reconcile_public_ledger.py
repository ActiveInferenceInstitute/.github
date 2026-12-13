"""Public ledger reconciliation must preserve the public/private boundary."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reconcile_public_ledger.py"
OWNER = "ActiveInferenceInstitute"


def _row(name: str, *, archived: bool = False) -> dict[str, Any]:
    return {
        "full_name": f"{OWNER}/{name}",
        "archived": archived,
        "private": False,
        "visibility": "public",
    }


def _run(
    tmp_path: Path, inventory: list[dict[str, Any]], names: list[str], *args: str
) -> subprocess.CompletedProcess[str]:
    ledger_path = tmp_path / "ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema": "aii-readiness-ledger/v1",
                "public": {
                    "count": len(names),
                    "repos": {f"{OWNER}/{name}": {} for name in names},
                },
            }
        ),
        encoding="utf-8",
    )
    inventory_path = tmp_path / "inventory.json"
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--ledger",
            str(ledger_path),
            "--inventory",
            str(inventory_path),
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_membership_report_is_deterministic_and_keeps_unverified_names_private(
    tmp_path: Path,
) -> None:
    inventory = [_row("ActiveTwo"), _row("Archived", archived=True), _row("ActiveOne")]
    names = ["archived", "activeone", "UnlistedExample"]
    first = _run(tmp_path, inventory, names)
    second = _run(tmp_path, list(reversed(inventory)), names, "--check")
    assert first.returncode == 0
    assert second.returncode == 1
    assert second.stdout == first.stdout
    assert "UnlistedExample" not in first.stdout
    assert json.loads(first.stdout)["coverage"] == {
        "active_present_count": 1,
        "active_missing": [f"{OWNER}/ActiveTwo"],
        "archived_present": [f"{OWNER}/Archived"],
        "outside_public_inventory_count": 1,
    }


def test_check_accepts_exact_active_membership(tmp_path: Path) -> None:
    result = _run(
        tmp_path, [_row("Active"), _row("Archived", archived=True)], ["active"], "--check"
    )
    assert result.returncode == 0


@pytest.mark.parametrize(
    "inventory",
    [
        [],
        [_row("Example"), _row("example")],
        [_row("Active"), {**_row("HiddenExample"), "visibility": "internal"}],
        [_row("Active"), {**_row("HiddenExample"), "private": True}],
        [_row("Active"), {**_row("HiddenExample"), "archived": 0}],
        [_row("Active"), {**_row("HiddenExample"), "full_name": "outside/HiddenExample"}],
    ],
)
def test_refuses_a_nonpublic_or_invalid_inventory_without_echoing_rows(
    tmp_path: Path, inventory: list[dict[str, Any]]
) -> None:
    result = _run(tmp_path, inventory, ["active"])
    assert result.returncode == 2
    assert not result.stdout
    assert "HiddenExample" not in result.stderr


def test_refuses_case_colliding_ledger_keys(tmp_path: Path) -> None:
    result = _run(tmp_path, [_row("Active")], ["Active", "active"])
    assert result.returncode == 2
    assert not result.stdout


def test_revision_check_fails_on_missing_or_invalid_pin_without_leaking_rows(
    tmp_path: Path,
) -> None:
    for fields in (
        {},
        {"default_branch": "main", "commit": "abcd"},
        {"default_branch": "", "commit": "a" * 40},
    ):
        result = _run(tmp_path, [{**_row("Example"), **fields}], ["Example"], "--check-revisions")
        assert result.returncode == 2
        assert "Example" not in result.stderr
        assert not result.stdout


def test_revision_check_is_opt_in_and_detects_mismatches(tmp_path: Path) -> None:
    rows = [
        {**_row("Active"), "default_branch": "main", "commit": "a" * 40},
        _row("Archived", archived=True),
    ]
    assert _run(tmp_path, rows, ["active"], "--check").returncode == 0
    missing = _run(tmp_path, rows, ["active"], "--check-revisions")
    assert missing.returncode == 1
    assert json.loads(missing.stdout)["revisions"]["mismatched"] == [f"{OWNER}/Active"]
    repeated = _run(tmp_path, list(reversed(rows)), ["active"], "--check-revisions")
    assert repeated.stdout == missing.stdout


def test_shipped_inventory_replays_exact_revisions_and_detects_drift(tmp_path: Path) -> None:
    root = SCRIPT.parents[1]
    path = root / "standards" / "public-inventory.json"
    command = [sys.executable, str(SCRIPT), "--inventory", str(path), "--check-revisions"]
    baseline = subprocess.run(command, capture_output=True, text=True, check=False)
    assert baseline.returncode == 0, baseline.stderr
    report = json.loads(baseline.stdout)
    assert report["revisions"]["mismatched"] == []
    assert report["inventory"]["active_count"] == report["revisions"]["matched_count"]
    inventory = json.loads(path.read_text(encoding="utf-8"))
    sample = next(item for item in inventory if not item["archived"])
    for key, changed in (("default_branch", "other-branch"), ("commit", "0" * 40)):
        old = sample[key]
        sample[key] = changed
        altered = tmp_path / "changed.json"
        altered.write_text(json.dumps(inventory), encoding="utf-8")
        command[3] = str(altered)
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        assert result.returncode == 1
        assert json.loads(result.stdout)["revisions"]["mismatched"] == [sample["full_name"]]
        sample[key] = old
