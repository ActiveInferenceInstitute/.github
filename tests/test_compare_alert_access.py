"""Exercise the offline comparison at the receipt boundary."""

import importlib
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

Row = dict[str, Any]


@pytest.fixture
def tool(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("compare_alert_access")


def receipt(*names: str) -> Row:
    return {
        "schema": "aii-native-alert-access/v1",
        "organization": "ActiveInferenceInstitute",
        "scope": "active-public",
        "status": "observed",
        "observed_on": "2026-12-12",
        "repository_count": len(names),
        "unavailable_count": 0,
        "observations": [
            {
                "repository": f"ActiveInferenceInstitute/{name}",
                "branch": "main",
                "scanner": scanner,
                "state": "has_open_alerts",
                "http_status": 200,
            }
            for name in names
            for scanner in ("dependabot", "code-scanning")
        ],
    }


def invoke(
    tool: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    a: Row,
    b: Row,
    exit_code: int,
) -> Row:
    old, new = tmp_path / "before", tmp_path / "after"
    old.write_text(json.dumps(a))
    new.write_text(json.dumps(b))
    monkeypatch.setattr(sys, "argv", ["compare", str(old), str(new)])
    assert tool.main() == exit_code
    stdout, stderr = capsys.readouterr()
    assert "Example" not in stdout and "sensitive" not in stdout and not stderr
    return json.loads(stdout)


def test_scope_and_visibility_never_count_as_resolution(
    tool: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    a = receipt("Example", "Gone", "Renamed")
    b = receipt("example", "Added", "Renamed")
    b["observed_on"] = "2026-12-13"
    b.update(status="incomplete", unavailable_count=1)
    b["observations"][0].update(state="unavailable", http_status=403)
    b["observations"][1]["state"] = "no_open_alerts"
    for row in b["observations"][4:]:
        row["branch"] = "other"
    report = invoke(tool, tmp_path, monkeypatch, capsys, a, b, 3)
    assert report["entered"] == report["departed"] == report["changed_branch"] == 1
    assert report["same_branch"] == 1
    details = report["scanners"]
    assert details["dependabot"]["open_to_empty"] == 0
    assert details["dependabot"]["visibility_lost"] == 1
    assert details["code-scanning"]["open_to_empty"] == 1
    assert all(sum(row.values()) == 1 for row in details.values())


@pytest.mark.parametrize(
    ("before", "after", "key"),
    [
        ("has_open_alerts", "has_open_alerts", "still_open"),
        ("no_open_alerts", "no_open_alerts", "still_empty"),
        ("has_open_alerts", "no_open_alerts", "open_to_empty"),
        ("no_open_alerts", "has_open_alerts", "empty_to_open"),
        ("unavailable", "has_open_alerts", "visibility_restored"),
        ("unavailable", "no_open_alerts", "visibility_restored"),
        ("no_open_alerts", "unavailable", "visibility_lost"),
        ("has_open_alerts", "unavailable", "visibility_lost"),
        ("unavailable", "unavailable", "still_unavailable"),
    ],
)
def test_transitions(
    tool: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    before: str,
    after: str,
    key: str,
) -> None:
    a, b = receipt("Example"), receipt("Example")
    for snap, state in [(a, before), (b, after)]:
        snap["observations"][0]["state"] = state
        # An unreadable payload can accompany a successful status.
        if state == "unavailable":
            snap.update(status="incomplete", unavailable_count=1)
    result = invoke(
        tool, tmp_path, monkeypatch, capsys, a, b, 3 if "unavailable" in (before, after) else 0
    )
    assert result["scanners"]["dependabot"][key] == 1
    assert result["scanners"]["code-scanning"]["still_open"] == 1


def test_failed_discovery_is_not_a_departure(
    tool: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    b = receipt()
    del b["repository_count"], b["unavailable_count"]
    b["status"] = "unavailable"
    result = invoke(tool, tmp_path, monkeypatch, capsys, receipt("Example"), b, 3)
    assert result["status"] == "unavailable" and "departed" not in result


@pytest.mark.parametrize(
    "defect",
    [
        "duplicate",
        "reversed",
        "date",
        "missing",
        "scanner",
        "branch",
        "count",
        "bool",
        "payload",
        "organization",
        "path-segment",
        "state",
        "code",
        "status",
        "unknown",
        "empty",
    ],
)
def test_contradictions(
    tool: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    defect: str,
) -> None:
    a, b = receipt("Example"), receipt("Example")
    rows = b["observations"]
    match defect:
        case "duplicate":
            rows.append(rows[0])
        case "path-segment":
            for row in rows:
                row["repository"] = "ActiveInferenceInstitute/.."
        case "reversed":
            b["observed_on"] = "2026-12-11"
        case "date":
            b["observed_on"] = "2026-02-29"
        case "missing":
            rows.pop()
        case "scanner":
            rows[0]["scanner"] = "other"
        case "branch":
            rows[1]["branch"] = "changed"
        case "count":
            b["repository_count"] = 2
        case "bool":
            b["repository_count"] = True
        case "payload":
            rows[0]["detail"] = "sensitive"
        case "organization":
            rows[0]["repository"] = "outside/Example"
        case "state":
            rows[0]["state"] = "resolved"
        case "code":
            rows[0]["http_status"] = 403
        case "status":
            b["status"] = "incomplete"
        case "unknown":
            b["unavailable_count"] = 1
        case "empty":
            b = receipt()
    assert invoke(tool, tmp_path, monkeypatch, capsys, a, b, 2)["status"] == "invalid"


def test_duplicate_keys_are_rejected(tool: ModuleType, tmp_path: Path) -> None:
    bad = tmp_path / "bad"
    bad.write_text(
        json.dumps(receipt("Example")).replace('{"schema":', '{"schema":"wrong","schema":')
    )
    with pytest.raises(ValueError):
        tool.read(bad)
