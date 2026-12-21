#!/usr/bin/env python3
"""Record read-only evidence for GitHub alerts in active public repositories."""

from __future__ import annotations

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from itertools import count
from urllib.parse import urlencode

from audit_required_contexts import ORG, AuditError, gh_json

SCANNERS = ("dependabot", "code-scanning")
# Reduce the single requested page inside gh. Never print or store finding details.
PRESENCE = (
    'if type == "array" and length <= 1 and all(.[]; type == "object" and .state == "open") '
    "then length else -1 end"
)


@dataclass(frozen=True)
class Repository:
    name: str
    branch: str


@dataclass(frozen=True)
class Observation:
    repository: str
    branch: str
    scanner: str
    http_status: int
    state: str


def repository_identity(name: object, branch: object) -> Repository | None:
    """Use the same repository and branch contract for discovery and offline readback."""
    if (
        not isinstance(name, str)
        or not re.fullmatch(re.escape(ORG) + r"/[a-zA-Z0-9_.-]+", name, re.ASCII | re.IGNORECASE)
        or name.split("/")[1] in (".", "..")
        or not isinstance(branch, str)
        or not branch
        or any(c.isspace() for c in branch)
    ):
        return None
    return Repository(name, branch)


def repositories() -> list[Repository]:
    active: dict[str, Repository] = {}
    for page in count(1):
        rows = gh_json(f"orgs/{ORG}/repos?type=public&per_page=100&page={page}", timeout=30)
        if not isinstance(rows, list):
            raise AuditError("invalid repository listing")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("private"), bool):
                raise AuditError("missing repository visibility")
            if row["private"]:
                continue
            if not isinstance(row.get("archived"), bool):
                raise AuditError("missing repository archive state")
            if row["archived"]:
                continue
            repo = repository_identity(row.get("full_name"), row.get("default_branch"))
            if repo is None:
                raise AuditError("missing repository or default branch identity")
            if repo.name.casefold() in active:
                raise AuditError("repository listing repeated an active repository")
            active[repo.name.casefold()] = repo
        if len(rows) < 100:
            break
    if not active:
        raise AuditError("no active public repositories observed")
    return [active[key] for key in sorted(active)]


def observe(repo: Repository, scanner: str) -> Observation:
    query = {"state": "open", "per_page": "1"}
    if scanner == "code-scanning":
        query["ref"] = f"refs/heads/{repo.branch}"
    endpoint = f"repos/{repo.name}/{scanner}/alerts?{urlencode(query)}"
    try:
        response = subprocess.run(
            ["gh", "api", "--include", endpoint, "--jq", PRESENCE],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=30,
        )
    except OSError, subprocess.SubprocessError:
        return Observation(repo.name, repo.branch, scanner, 0, "unavailable")
    headers, separator, body = response.stdout.replace(b"\r\n", b"\n").partition(b"\n\n")
    match = re.match(rb"HTTP/\S+ ([1-5]\d\d)(?:\s|$)", headers)
    status = int(match[1]) if match else 0
    state = "unavailable"
    if status == 200 and separator and response.returncode == 0:
        states = {b"0": "no_open_alerts", b"1": "has_open_alerts"}
        state = states.get(body.strip(), "unavailable")
    return Observation(repo.name, repo.branch, scanner, status, state)


def main() -> int:
    report: dict[str, object] = {
        "schema": "aii-native-alert-access/v1",
        "organization": ORG,
        "observed_on": datetime.now(UTC).date().isoformat(),
        "scope": "active-public",
    }
    try:
        scope = repositories()
    except AuditError:
        report.update(status="unavailable", observations=[])
        print(json.dumps(report, indent=2))
        return 3

    checks = [(repo, scanner) for repo in scope for scanner in SCANNERS]
    with ThreadPoolExecutor(max_workers=2) as pool:
        observations = list(pool.map(lambda item: observe(*item), checks))
    unavailable = sum(row.state == "unavailable" for row in observations)
    report.update(
        status="incomplete" if unavailable else "observed",
        repository_count=len(scope),
        unavailable_count=unavailable,
        observations=[asdict(row) for row in observations],
    )
    print(json.dumps(report, indent=2))
    return 3 if unavailable else 0


if __name__ == "__main__":
    raise SystemExit(main())
