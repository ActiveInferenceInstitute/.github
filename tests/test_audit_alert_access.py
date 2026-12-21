"""Keep alert-access failures distinct from an observed empty alert response."""

import importlib
import json
import subprocess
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

    def payload(path: str, *, timeout: int) -> list[dict[str, object]]:
        assert timeout == 30
        assert path.startswith("orgs/")
        return repos

    def request(args: list[str], **options: object) -> subprocess.CompletedProcess[bytes]:
        assert args[:2] == ["gh", "api"] and "--include" in args and "--jq" in args
        assert options["timeout"] == 30
        path = next(arg for arg in args if arg.startswith("repos/"))
        requests.append(path)
        if "dependabot" in path:
            return subprocess.CompletedProcess(args, 1, b"HTTP/2.0 403 Forbidden\n\nprivate")
        return subprocess.CompletedProcess(args, 0, b"HTTP/2.0 200 OK\r\nDate: now\r\n\r\n0\n")

    monkeypatch.setattr(audit, "gh_json", payload)
    monkeypatch.setattr(subprocess, "run", request)
    assert audit.main() == 3
    stdout, stderr = capsys.readouterr()
    assert "private" not in stdout and not stderr
    report = json.loads(stdout)
    assert report["repository_count"] == 1
    assert report["unavailable_count"] == 1
    assert [row["state"] for row in report["observations"]] == ["unavailable", "no_open_alerts"]
    assert {row["repository"] for row in report["observations"]} == {f"{audit.ORG}/Public"}
    assert [row["http_status"] for row in report["observations"]] == [403, 200]
    assert len(requests) == 2
    assert all("state=open&per_page=1" in path for path in requests)
    assert all(("ref=" in path) == ("code-scanning" in path) for path in requests)
    assert any("ref=refs%2Fheads%2Frelease%2Fmain" in path for path in requests)


def test_observed_means_readable_even_with_an_open_record(
    audit: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = audit.Repository(f"{audit.ORG}/Example", "main")
    monkeypatch.setattr(audit, "repositories", lambda: [repo])

    def request(args: list[str], **options: object) -> subprocess.CompletedProcess[bytes]:
        assert options["stderr"] == subprocess.DEVNULL
        return subprocess.CompletedProcess(args, 0, b"HTTP/2.0 200 OK\n\n1\n")

    monkeypatch.setattr(subprocess, "run", request)
    assert audit.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "observed" and report["unavailable_count"] == 0
    assert [row["state"] for row in report["observations"]] == ["has_open_alerts"] * 2


@pytest.mark.parametrize(
    ("output", "code", "status", "state"),
    [
        (b"HTTP/2.0 200 OK\n\n1\n", 0, 200, "has_open_alerts"),
        (b"HTTP/2.0 200 OK\n\n0\n", 0, 200, "no_open_alerts"),
        (b"HTTP/2.0 200 OK\n\n-1\n", 0, 200, "unavailable"),
        (b"HTTP/2.0 200 OK\n\n0\n", 1, 200, "unavailable"),
        (b"HTTP/2.0 200 OK\n", 0, 200, "unavailable"),
        (b"HTTP/2.0 200 OK\n\n1\n0\n", 0, 200, "unavailable"),
        (b"HTTP/2.0 200 OK\n\nprivate", 0, 200, "unavailable"),
        (b"HTTP/2.0 404 Not Found\n\n0\n", 0, 404, "unavailable"),
        (b"HTTP/2.0 999\n\n0\n", 0, 0, "unavailable"),
        (b"0\n", 0, 0, "unavailable"),
    ],
)
def test_status_and_presence_come_from_the_same_response(
    audit: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    output: bytes,
    code: int,
    status: int,
    state: str,
) -> None:
    requests = []

    def request(args: list[str], **options: object) -> subprocess.CompletedProcess[bytes]:
        requests.append(args)
        return subprocess.CompletedProcess(args, code, output)

    monkeypatch.setattr(subprocess, "run", request)
    repo = audit.Repository(f"{audit.ORG}/Example", "main")
    record = audit.observe(repo, "dependabot")
    assert len(requests) == 1
    assert record == audit.Observation(repo.name, repo.branch, "dependabot", status, state)


@pytest.mark.parametrize("error", [FileNotFoundError(), subprocess.TimeoutExpired("gh", 30)])
def test_no_http_response(
    audit: ModuleType, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def failed(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(subprocess, "run", failed)
    repo = audit.Repository(f"{audit.ORG}/Example", "main")
    record = audit.observe(repo, "dependabot")
    assert record.http_status == 0 and record.state == "unavailable"


@pytest.mark.parametrize(
    ("name", "branch"),
    [
        ("Example/other", "main"),
        ("Example?", "main"),
        ("..", "main"),
        ("", "main"),
        ("Example", "two words"),
    ],
)
def test_reject_unusable_identity_before_request(
    audit: ModuleType, monkeypatch: pytest.MonkeyPatch, name: str, branch: str
) -> None:
    row = {
        "full_name": f"{audit.ORG}/{name}",
        "default_branch": branch,
        "private": False,
        "archived": False,
    }
    monkeypatch.setattr(audit, "gh_json", lambda *a, **kw: [row])
    with pytest.raises(audit.AuditError):
        audit.repositories()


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

    monkeypatch.setattr(audit, "gh_json", payload)
    assert audit.main() == 3
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "unavailable" and not report["observations"]
