#!/usr/bin/env python3
"""Compare two native alert-access receipts without disclosing repository results."""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from audit_alert_access import ORG, SCANNERS

SCHEMA = "aii-alert-access-comparison/v1"
OPEN, EMPTY, UNKNOWN = "has_open_alerts", "no_open_alerts", "unavailable"


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError
    return record


@dataclass(frozen=True)
class Receipt:
    observed: date
    branches: dict[str, str]
    states: dict[tuple[str, str], str]
    complete: bool


def read(path: Path) -> Receipt:
    data = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if (
        not isinstance(data, dict)
        or data["schema"] != "aii-native-alert-access/v1"
        or data["organization"] != ORG
        or data["scope"] != "active-public"
        or not isinstance(data["observations"], list)
    ):
        raise ValueError
    day = date.fromisoformat(data["observed_on"])
    if day.isoformat() != data["observed_on"]:
        raise ValueError
    fields = {"schema", "organization", "scope", "status", "observed_on", "observations"}
    if data["status"] == "unavailable" and not data["observations"] and set(data) == fields:
        return Receipt(day, {}, {}, False)
    if (
        set(data) != fields | {"repository_count", "unavailable_count"}
        or type(data["repository_count"]) is not int
        or type(data["unavailable_count"]) is not int
        or data["repository_count"] < 1
    ):
        raise ValueError
    branches: dict[str, str] = {}
    states: dict[tuple[str, str], str] = {}
    for row in data["observations"]:
        if not isinstance(row, dict) or set(row) != {
            "repository",
            "scanner",
            "branch",
            "state",
            "http_status",
        }:
            raise ValueError
        name, branch, scanner = row["repository"], row["branch"], row["scanner"]
        state, status = row["state"], row["http_status"]
        if (
            not isinstance(name, str)
            or not re.fullmatch(
                re.escape(ORG) + r"/[a-zA-Z0-9_.-]+", name, re.ASCII | re.IGNORECASE
            )
            or not isinstance(branch, str)
            or not branch.strip()
            or any(c.isspace() for c in branch)
            or scanner not in SCANNERS
            or state not in (OPEN, EMPTY, UNKNOWN)
            or type(status) is not int
            or (status != 0 and not 100 <= status <= 599)
            or (state != UNKNOWN and status != 200)
        ):
            raise ValueError
        repo = name.casefold()
        if branches.setdefault(repo, branch) != branch or (repo, scanner) in states:
            raise ValueError
        states[repo, scanner] = state
    unavailable = sum(state == UNKNOWN for state in states.values())
    if (
        len(branches) != data["repository_count"]
        or len(states) != len(branches) * len(SCANNERS)
        or unavailable != data["unavailable_count"]
        or data["status"] != ("incomplete" if unavailable else "observed")
    ):
        raise ValueError
    return Receipt(day, branches, states, unavailable == 0)


def compare(before: Receipt, after: Receipt) -> dict[str, Any]:
    if before.observed > after.observed:
        raise ValueError
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "before": before.observed.isoformat(),
        "after": after.observed.isoformat(),
        "status": "unavailable",
    }
    # A failed discovery is not an observation of an empty organization.
    if not before.branches or not after.branches:
        return result
    left, right = before.branches.keys(), after.branches.keys()
    unchanged = {key for key in left & right if before.branches[key] == after.branches[key]}
    counts = {}
    for scanner in SCANNERS:
        changes = Counter((before.states[k, scanner], after.states[k, scanner]) for k in unchanged)
        counts[scanner] = {
            "open_to_empty": changes[OPEN, EMPTY],
            "empty_to_open": changes[EMPTY, OPEN],
            "still_open": changes[OPEN, OPEN],
            "still_empty": changes[EMPTY, EMPTY],
            "visibility_lost": changes[OPEN, UNKNOWN] + changes[EMPTY, UNKNOWN],
            "visibility_restored": changes[UNKNOWN, OPEN] + changes[UNKNOWN, EMPTY],
            "still_unavailable": changes[UNKNOWN, UNKNOWN],
        }
    complete = before.complete and after.complete and before.branches == after.branches
    result.update(
        status="comparable" if complete else "incomplete",
        entered=len(right - left),
        departed=len(left - right),
        changed_branch=len(left & right) - len(unchanged),
        same_branch=len(unchanged),
        scanners=counts,
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        result = compare(read(args.before), read(args.after))
    except OSError, ValueError, TypeError, KeyError, RecursionError:
        # A path or exception may contain input data. Keep diagnostics aggregate.
        print(json.dumps({"schema": SCHEMA, "status": "invalid"}))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "comparable" else 3


if __name__ == "__main__":
    raise SystemExit(main())
