#!/usr/bin/env python3
"""Record read-only evidence for GitHub alerts in active public repositories."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from itertools import count
from urllib.parse import urlencode

from audit_required_contexts import ORG, AuditError, gh_json
from check_readiness import GhCliClient, GithubClient

SCANNERS = ("dependabot", "code-scanning")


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
            name, branch = row.get("full_name"), row.get("default_branch")
            if (
                not isinstance(name, str)
                or "/" not in name
                or name.split("/", 1)[0].casefold() != ORG.casefold()
                or not isinstance(branch, str)
                or not branch
            ):
                raise AuditError("missing repository or default branch identity")
            if name.casefold() in active:
                raise AuditError("repository listing repeated an active repository")
            active[name.casefold()] = Repository(name, branch)
        if len(rows) < 100:
            break
    if not active:
        raise AuditError("no active public repositories observed")
    return [active[key] for key in sorted(active)]


def observe(repo: Repository, scanner: str, client: GithubClient) -> Observation:
    query = {"state": "open", "per_page": "1"}
    if scanner == "code-scanning":
        query["ref"] = f"refs/heads/{repo.branch}"
    endpoint = f"repos/{repo.name}/{scanner}/alerts?{urlencode(query)}"
    status = client.get(endpoint)
    state = "unavailable"
    if status == 200:
        try:
            rows = gh_json(endpoint, timeout=30)
        except AuditError:
            pass
        else:
            if isinstance(rows, list) and len(rows) <= 1 and all(isinstance(r, dict) for r in rows):
                state = "has_open_alerts" if rows else "no_open_alerts"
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

    client = GhCliClient()
    checks = [(repo, scanner) for repo in scope for scanner in SCANNERS]
    with ThreadPoolExecutor(max_workers=8) as pool:
        observations = list(pool.map(lambda item: observe(item[0], item[1], client), checks))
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
