"""Keep alert-access failures distinct from an observed empty alert response."""

import importlib
import json
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture
def audit(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return importlib.import_module("audit_alert_access")


def test_report_skips_non_public_and_archived_repositories(
    audit: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    requests: list[str] = []
    names = ("Public", "Private", "Archived")
    repos = [
        {
            "full_name": f"{audit.ORG}/{name}",
            "private": name == "Private",
            "archived": name == "Archived",
            "default_branch": "release/main",
        }
        for name in names
    ]

    class Client:
        def get(self, path: str) -> int:
            requests.append(path)
            return 403 if "dependabot" in path else 200

    def payload(path: str, *, timeout: int) -> list[dict[str, object]]:
        assert timeout == 30
        if path.startswith("orgs/"):
            return repos
        assert "code-scanning" in path
        return []

    monkeypatch.setattr(audit, "gh_json", payload)
    monkeypatch.setattr(audit, "GhCliClient", Client)
    assert audit.main() == 3
    report = json.loads(capsys.readouterr().out)
    assert report["repository_count"] == 1
    assert report["unavailable_count"] == 1
    assert [row["state"] for row in report["observations"]] == ["unavailable", "no_open_alerts"]
    assert {row["repository"] for row in report["observations"]} == {f"{audit.ORG}/Public"}
    assert any("ref=refs%2Fheads%2Frelease%2Fmain" in path for path in requests)


def test_live_payload_is_reduced_to_presence(
    audit: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Client:
        def get(self, path: str) -> int:
            assert "state=open" in path
            return 200

    monkeypatch.setattr(audit, "gh_json", lambda *_args, **_kwargs: [{"details": "discarded"}])
    record = audit.observe(audit.Repository(f"{audit.ORG}/Example", "main"), "dependabot", Client())
    assert record.state == "has_open_alerts"
    assert not hasattr(record, "details")
    monkeypatch.setattr(audit, "gh_json", lambda *_args, **_kwargs: {"message": "unusable"})
    record = audit.observe(audit.Repository(f"{audit.ORG}/Example", "main"), "dependabot", Client())
    assert record.state == "unavailable"


@pytest.mark.parametrize("second", ["main", "moved"])
def test_repeated_repository_in_discovery_loses_scope(
    audit: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    second: str,
) -> None:
    def payload(path: str, timeout: int) -> list[dict[str, object]]:
        return [
            {
                "full_name": f"{audit.ORG}/{name}",
                "default_branch": branch,
                "private": False,
                "archived": False,
            }
            for name, branch in [("Example", "main"), ("example", second)]
        ]

    class Client:
        def get(self, endpoint: str) -> int:
            return 403

    monkeypatch.setattr(audit, "GhCliClient", Client)
    monkeypatch.setattr(audit, "gh_json", payload)
    assert audit.main() == 3
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "unavailable" and not report["observations"]
